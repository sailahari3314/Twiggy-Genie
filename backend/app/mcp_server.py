
"""
Twiggy Genie MCP server.

Run:
    python -m app.mcp_server

The official MCP SDK exposes tools over Streamable HTTP.
Bearer authentication is forwarded to the Commerce API.
"""

import os
import httpx

from mcp.server.mcpserver import MCPServer, Context


mcp = MCPServer(
    "Twiggy Genie",
    instructions=(
        "Authenticated food commerce tools. "
        "Always preview the order before placing it. "
        "Obtain the user's explicit confirmation before placing any order. "
        "For orders above ₹2,000, ask for a SECOND explicit confirmation. "
        "Only then call place_order with "
        "high_value_second_confirmation=True. "
        "Never infer confirmation from a recommendation or previous conversation."
    )
)

API = os.getenv(
    "TWIGGY_API_URL",
    "http://localhost:8000"
)


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

def headers(ctx: Context):
    try:
        hdrs = ctx.headers or {}

        auth = (
            hdrs.get("authorization")
            or hdrs.get("Authorization")
        )

        if auth and auth.lower().startswith("bearer "):
            return {"Authorization": auth}

    except Exception:
        pass

    token = os.getenv("TWIGGY_DEV_TOKEN")

    if token:
        return {
            "Authorization": f"Bearer {token}"
        }

    raise ValueError(
        "Send an Authorization: Bearer <user-token> header."
    )


# --------------------------------------------------
# COMMERCE API HELPER
# --------------------------------------------------

async def call(ctx, method, path, **kwargs):

    async with httpx.AsyncClient(
        base_url=API,
        timeout=20
    ) as client:

        response = await client.request(
            method,
            path,
            headers=headers(ctx),
            **kwargs
        )

        if response.is_error:
            raise ValueError(
                f"Commerce API {response.status_code}: "
                f"{response.text}"
            )

        return response.json()


# --------------------------------------------------
# TOOL 1: SEARCH RESTAURANTS
# --------------------------------------------------

@mcp.tool()
async def search_restaurants(
    ctx: Context,
    city: str = "",
    cuisine: str = "",
    vegetarian: bool = False,
    max_price_band: int | None = None,
    min_rating: float = 0
):
    """
    Find restaurants in the authenticated user's city.

    Closed restaurants are excluded.
    """

    params = {
        "city": city or None,
        "cuisine": cuisine or None,
        "vegetarian": vegetarian,
        "max_price_band": max_price_band,
        "min_rating": min_rating
    }

    return await call(
        ctx,
        "GET",
        "/api/restaurants",
        params={
            k: v
            for k, v in params.items()
            if v is not None
        }
    )


# --------------------------------------------------
# TOOL 2: GET MENU
# --------------------------------------------------

@mcp.tool()
async def get_menu(
    ctx: Context,
    restaurant_id: str
):
    """
    Get restaurant menu with user-specific
    diet and allergen eligibility flags.
    """

    return await call(
        ctx,
        "GET",
        f"/api/restaurants/{restaurant_id}/menu"
    )


# --------------------------------------------------
# TOOL 3: ADD TO CART
# --------------------------------------------------

@mcp.tool()
async def add_to_cart(
    ctx: Context,
    dish_id: str,
    quantity: int = 1
):
    """
    Add an eligible dish to the authenticated
    user's cart.

    The backend validates diet, allergens,
    restaurant hours and quantity.
    """

    return await call(
        ctx,
        "POST",
        "/api/cart/items",
        json={
            "dish_id": dish_id,
            "quantity": quantity
        }
    )


# --------------------------------------------------
# TOOL 4: VIEW CART
# --------------------------------------------------

@mcp.tool()
async def view_cart(ctx: Context):
    """
    View the authenticated user's cart and total.
    """

    return await call(
        ctx,
        "GET",
        "/api/cart"
    )


# --------------------------------------------------
# TOOL 5: PREVIEW ORDER
# --------------------------------------------------

@mcp.tool()
async def preview_order(ctx: Context):
    """
    Preview and lock the exact cart for 10 minutes.

    This does NOT place an order.

    Show the complete preview and ask the user
    for explicit confirmation.
    """

    return await call(
        ctx,
        "POST",
        "/api/orders/preview",
        json={}
    )


# --------------------------------------------------
# TOOL 6: PLACE ORDER
# --------------------------------------------------

@mcp.tool()
async def place_order(
    ctx: Context,
    confirmation_id: str,
    high_value_second_confirmation: bool = False
):
    """
    Place the exact previewed order.

    First obtain explicit user confirmation.

    For orders above ₹2,000:
    1. Ask the user for a SECOND explicit confirmation.
    2. Only after the user says yes, call this tool
       with high_value_second_confirmation=True.
    3. The server creates a separate one-time approval.
    4. The server submits the order using that approval.

    Never set high_value_second_confirmation=True
    without the user's explicit second approval.

    Orders at or below ₹2,000 do not require
    the additional approval.
    """

    approval_id = None

    # Separate approval for orders above ₹2,000.
    if high_value_second_confirmation:

        approval = await call(
            ctx,
            "POST",
            "/api/orders/high-value-approval",
            json={
                "confirmation_id": confirmation_id
            }
        )

        approval_id = approval.get(
            "high_value_approval_id"
        )

        if not approval_id:
            raise ValueError(
                "High-value approval ID was not returned."
            )

    # Submit the exact previewed order.
    return await call(
        ctx,
        "POST",
        "/api/orders/place",
        json={
            "confirmation_id": confirmation_id,
            "high_value_approval_id": approval_id
        }
    )


# --------------------------------------------------
# TOOL 7: TRACK ORDER
# --------------------------------------------------

@mcp.tool()
async def track_order(
    ctx: Context,
    order_id: str
):
    """
    Track an order belonging to the authenticated user.
    """

    return await call(
        ctx,
        "GET",
        f"/api/orders/{order_id}"
    )


# --------------------------------------------------
# TOOL 8: CANCEL ORDER
# --------------------------------------------------

@mcp.tool()
async def cancel_order(
    ctx: Context,
    order_id: str
):
    """
    Cancel an order if its current lifecycle
    status permits cancellation.
    """

    return await call(
        ctx,
        "POST",
        f"/api/orders/{order_id}/cancel"
    )


# --------------------------------------------------
# START MCP SERVER
# --------------------------------------------------

if __name__ == "__main__":

    mcp.run(
        transport="streamable-http",
        host=os.getenv("MCP_HOST", "0.0.0.0"),
        port=int(os.getenv("MCP_PORT", "8001")),
        json_response=True,
        stateless_http=True
    )
