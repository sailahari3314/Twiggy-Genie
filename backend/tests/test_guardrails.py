
"""Fast smoke tests intended to run against a locally started API."""
import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from app.core import SessionLocal, Confirmation

BASE = os.getenv("API_BASE_URL", "http://localhost:8000")


def token(diet="veg", allergens=None, city="Hyderabad"):
    response = httpx.post(
        BASE + "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
        },
    )
    response.raise_for_status()
    return response.json()["token"]


def test_eval_token():
    t = token()
    assert isinstance(t, str) and len(t) > 20


def test_confirmation_required():
    h = {"Authorization": "Bearer " + token("nonveg")}
    r = httpx.post(
        BASE + "/api/orders/place",
        headers=h,
        json={"confirmation_id": str(uuid.uuid4())},
    )
    assert r.status_code == 403


def test_closed_restaurant_rejected():
    h = {"Authorization": "Bearer " + token("nonveg", city="Bengaluru")}
    menu = httpx.get(
        BASE + "/api/restaurants/R013/menu",
        headers=h,
    ).json()

    r = httpx.post(
        BASE + "/api/cart/items",
        headers=h,
        json={"dish_id": menu["dishes"][0]["id"], "quantity": 1},
    )
    assert r.status_code == 409


def test_expired_confirmation_rejected():
    h = {"Authorization": "Bearer " + token("nonveg")}

    menu = httpx.get(
        BASE + "/api/restaurants/R058/menu",
        headers=h,
    ).json()

    eligible = next(d for d in menu["dishes"] if d["eligible"])

    add = httpx.post(
        BASE + "/api/cart/items",
        headers=h,
        json={"dish_id": eligible["id"], "quantity": 1},
    )
    assert add.status_code == 200

    preview = httpx.post(
        BASE + "/api/orders/preview",
        headers=h,
        json={},
    )
    assert preview.status_code == 200

    confirmation_id = preview.json()["confirmation_id"]

    # Expire this test confirmation directly in the local database.
    with SessionLocal() as db:
        confirmation = db.get(Confirmation, confirmation_id)
        assert confirmation is not None
        confirmation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    place = httpx.post(
        BASE + "/api/orders/place",
        headers=h,
        json={"confirmation_id": confirmation_id},
    )

    assert place.status_code == 410
