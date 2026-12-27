
'use client';

import { useEffect, useState } from 'react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

type Item = {
  dish_id: string;
  name: string;
  restaurant: string;
  quantity: number;
  unit_price: number;
  line_total: number;
};

type Cart = {
  items: Item[];
  total: number;
  cart_id?: string;
};

type Trace = {
  tool: string;
  detail: string;
  at: string;
};

type Dish = {
  id: string;
  name: string;
  price: number;
  rating: number;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[] | null;
  eligible: boolean;
};

type Restaurant = {
  id: string;
  name: string;
};

type Recommendation = {
  dish: Dish;
  restaurant: Restaurant;
};

export default function Home() {
  // Start with identical values on the server and client.
  // Browser sessionStorage is restored after hydration in useEffect.
  const [token, setToken] = useState('');
  const [city, setCity] = useState('Hyderabad');
  const [diet, setDiet] = useState('veg');
  const [allergens, setAllergens] = useState('');
  const [sessionLoaded, setSessionLoaded] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'signup'>('signup');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [address, setAddress] = useState('');
  const [defaultBudget, setDefaultBudget] = useState('500');

  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<
    { role: string; text: string }[]
  >([
    {
      role: 'assistant',
      text: 'Hi! I’m Twiggy Genie. Tell me what you would like to eat. I will check your food preferences before adding anything.'
    }
  ]);

 const [cart , setCart] = useState<Cart>({
    items: [],
    total: 0
  });

  const [trace, setTrace] = useState<Trace[]>([]);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<any>(null);
  const [highValueArmed, setHighValueArmed] = useState(false);
  const [highValueApprovalId, setHighValueApprovalId] = useState('');
  const [order, setOrder] = useState<any>(null);
  const [pendingCancellation, setPendingCancellation] =
  useState<any>(null);

  // Remember exactly which five dishes were shown to the user.
  const [lastRecommendations, setLastRecommendations] =
    useState<Recommendation[]>([]);

  const headers = () => ({
    'Content-Type': 'application/json',
    Authorization: `Bearer ${token}`
  });

  async function api(path: string, method = 'GET', body?: any) {
    const response = await fetch(API + path, {
      method,
      headers: headers(),
      body: body !== undefined ? JSON.stringify(body) : undefined
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(
        data.detail?.message ||
        data.detail ||
        data.message ||
        `Request failed (${response.status})`
      );
    }

    return data;
  }

  function log(tool: string, detail: string) {
    setTrace(previous => [
      {
        tool,
        detail,
        at: new Date().toLocaleTimeString()
      },
      ...previous
    ]);
  }

  function addAssistantMessage(text: string) {
    setMessages(previous => [
      ...previous,
      { role: 'assistant', text }
    ]);
  }
  async function askAgent(userText: string) {
  const response = await fetch(`${API}/api/agent/chat`, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({
      messages: [
        ...messages.slice(-18).map(message => ({
          role: message.role,
          content: message.text
        })),
        {
          role: 'user',
          content: userText
        }
      ]
    })
  });

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(
      data.detail || `LLM request failed (${response.status})`
    );
  }

  const result = await response.text();
  const events = result.split('\n\n');

  let answer = '';

  for (const event of events) {
    const lines = event.split('\n');
    const eventName = lines.find(line =>
      line.startsWith('event:')
    )?.replace('event:', '').trim();

    const dataLine = lines.find(line =>
      line.startsWith('data:')
    );

    if (!dataLine) continue;

    const payload = JSON.parse(
      dataLine.replace('data:', '').trim()
    );

    if (eventName === 'token') {
      answer += payload.text || '';
    }

    if (eventName === 'trace') {
      log(
        payload.tool,
        'LLM executed a backend operation'
      );
    }

    if (eventName === 'error') {
      throw new Error(payload.message || 'Agent request failed');
    }
  }

  if (answer.trim()) {
    addAssistantMessage(answer.trim());
  } else {
    addAssistantMessage('I could not generate a response. Please try again.');
  }
}

  async function start() {
    setBusy(true);

    try {
      const response = await fetch(API + '/api/eval/token', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          diet,
          allergens: allergens
            .split(',')
            .map(value => value.trim().toLowerCase())
            .filter(Boolean),
          city,
          budget: 500
        })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || 'Could not create session');
      }

      if (!data.token) {
        throw new Error('The server did not return an authentication token');
      }

      setToken(data.token);
      setLastRecommendations([]);

      setMessages(previous => [
        ...previous,
        {
          role: 'assistant',
          text: `Session ready for ${city}. Diet: ${diet}. Allergens: ${allergens || 'none listed'}. You can now order.`
        }
      ]);
    } catch (error: any) {
      alert(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function authenticate() {
    setBusy(true);
    try {
      const endpoint = authMode === 'signup' ? '/api/auth/signup' : '/api/auth/login';
      const body = authMode === 'signup'
        ? {
            email: email.trim().toLowerCase(),
            password,
            city,
            diet,
            allergens: allergens.split(',').map(value => value.trim().toLowerCase()).filter(Boolean),
            address: address.trim() || null,
            default_budget: Number(defaultBudget) || 500
          }
        : { email: email.trim().toLowerCase(), password };

      const response = await fetch(API + endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = typeof data.detail === 'string' ? data.detail : data.detail?.message;
        throw new Error(detail || `Authentication failed (${response.status})`);
      }
      if (!data.token) throw new Error('The server did not return an authentication token.');

      const profile = data.user || {};
      setToken(data.token);
      if (profile.city) setCity(profile.city);
      if (profile.diet) setDiet(profile.diet);
      if (Array.isArray(profile.allergens)) setAllergens(profile.allergens.join(', '));
      if (profile.address) setAddress(profile.address);
      setLastRecommendations([]);
      setMessages([{ role: 'assistant', text: `Welcome${profile.email ? `, ${profile.email}` : ''}! Your saved food preferences are active. Tell me what you would like to eat.` }]);
    } catch (error: any) {
      alert(error.message || 'Could not authenticate.');
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    setToken('');
    setCart({ items: [], total: 0 });
    setPreview(null);
    setOrder(null);
    setTrace([]);
    setInput('');
    setPassword('');
    setAuthMode('login');
    sessionStorage.removeItem('twiggy_token');
  }

  async function refreshCart() {
    const result = await api('/api/cart');
    setCart(result);
    return result;
  }




  // Restore browser session only after the first client render.
  // This avoids server/client HTML mismatches during Next.js hydration.
  useEffect(() => {
    try {
      const savedToken = sessionStorage.getItem('twiggy_token') || '';
      const savedCity = sessionStorage.getItem('twiggy_city') || 'Hyderabad';
      const savedDiet = sessionStorage.getItem('twiggy_diet') || 'veg';
      const savedAllergens = sessionStorage.getItem('twiggy_allergens') || '';
      const savedMessages = sessionStorage.getItem('twiggy_messages');

      setToken(savedToken);
      setCity(savedCity);
      setDiet(savedDiet);
      setAllergens(savedAllergens);

      if (savedMessages) {
        try {
          const parsed = JSON.parse(savedMessages);
          if (Array.isArray(parsed)) {
            setMessages(parsed);
          }
        } catch {
          sessionStorage.removeItem('twiggy_messages');
        }
      }
    } finally {
      setSessionLoaded(true);
    }
  }, []);

  // Save state only after the browser session has been restored.
  useEffect(() => {
    if (!sessionLoaded) return;

    sessionStorage.setItem('twiggy_token', token);
    sessionStorage.setItem('twiggy_city', city);
    sessionStorage.setItem('twiggy_diet', diet);
    sessionStorage.setItem('twiggy_allergens', allergens);
    sessionStorage.setItem('twiggy_messages', JSON.stringify(messages));
  }, [sessionLoaded, token, city, diet, allergens, messages]);

  // Re-load the same user's cart after restoring the saved token.
  useEffect(() => {
    if (!sessionLoaded || !token) return;

    refreshCart().catch((error: any) => {
      addAssistantMessage(
        `Could not restore your cart: ${error.message}`
      );
    });
  }, [sessionLoaded, token]);

  function isAddRequest(text: string) {
    return /\b(add|put|include)\b/i.test(text);
  }

  function isCartRequest(text: string) {
    return (
      /\b(show|view|check|display|see)\b.*\b(cart|basket)\b/i.test(text) ||
      /\b(cart|basket)\b.*\b(show|view|check|display)\b/i.test(text) ||
      /\bwhat(?:'s| is) in my cart\b/i.test(text) ||
      /\bmy cart\b/i.test(text)
    ) && !isAddRequest(text);
  }
  function isTrackRequest(text: string) {
    return (
      /\b(track|tracking)\b/i.test(text) ||
      /\b(where is|status of)\b.*\border\b/i.test(text)
    );
  }

  function getPriceLimit(text: string) {
    const match = text.match(
      /(?:under|below|less than|maximum|max|within|up to)\s*[₹]?\s*(\d+)/i
    );

    return match ? Number(match[1]) : Infinity;
  }

  function getRequestedAllergens(text: string) {
    const knownAllergens = [
      'peanut',
      'dairy',
      'gluten',
      'soy',
      'tree_nut',
      'egg',
      'shellfish'
    ];

    return knownAllergens.filter(allergen => {
      const readable = allergen.replace('_', ' ');
      const escaped = readable.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

      return new RegExp(
        `\\b(?:no|without|exclude|excluding|free from|allergic to|allergy to)\\s+(?:any\\s+)?${escaped}s?\\b`,
        'i'
      ).test(text);
    });
  }

  function normaliseName(value: string) {
    return value
      .toLowerCase()
      .replace(/[^\w\s]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  async function showCart() {
    const result = await refreshCart();

    log(
      'view_cart',
      `${result.items.length} items · ₹${result.total}`
    );

    addAssistantMessage(
      result.items.length
        ? `Your cart contains ${result.items.length} items. Your current total is ₹${result.total}.`
        : 'Your cart is empty.'
    );
  }

  function getProfileAllergens() {
    return allergens
      .split(',')
      .map(value => value.trim().toLowerCase())
      .filter(Boolean);
  }

  function dishPassesAllergenCheck(
    dish: Dish,
    blockedAllergens: string[]
  ) {
    if (!blockedAllergens.length) return true;

    // Unknown allergen data must not be treated as safe.
    if (!Array.isArray(dish.allergens) || dish.allergens.length === 0) {
      return false;
    }

    const dishAllergens = dish.allergens.map(value =>
      value.trim().toLowerCase()
    );

    return !blockedAllergens.some(allergen =>
      dishAllergens.includes(allergen)
    );
  }

  async function searchFood(text: string) {
    const supportedCities = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune"
];

const requestedCity = supportedCities.find(
  value => text.toLowerCase().includes(value.toLowerCase())
);

const searchCity = requestedCity || city;

if (requestedCity) {
  setCity(requestedCity);
}
    const wantsJain =
      diet === 'jain' || /\bjain\b/i.test(text);

    const wantsVeg =
      diet === 'veg' ||
      wantsJain ||
      /\bvegetarian\b|\bveg\b/i.test(text);

    const wantsEgg =
      diet === 'eggetarian' ||
      /\begg(?:etarian)?\b/i.test(text);

    const cuisineMatch = text.match(
      /(south indian|north indian|chinese|biryani|seafood|street food|healthy)/i
    );

    const cuisine = cuisineMatch?.[0] || '';
    const priceLimit = getPriceLimit(text);

    const blockedAllergens = Array.from(
      new Set([
        ...getProfileAllergens(),
        ...getRequestedAllergens(text)
      ])
    );

    const query = new URLSearchParams({
  city: searchCity,
  vegetarian: String(wantsVeg),
  cuisine,
  open_only: 'true'
});
    const restaurantResult = await api(
      `/api/restaurants?${query.toString()}`
    );

    log(
      'search_restaurants',
      `${restaurantResult.count} matching open restaurants found`
    );

    if (!restaurantResult.restaurants?.length) {
      setLastRecommendations([]);

      addAssistantMessage(
        'I could not find an open matching restaurant. Please try another cuisine or city.'
      );
      return;
    }

    const candidates: Recommendation[] = [];
    const normalisedRequest = normaliseName(text);

    const requestedRestaurant = restaurantResult.restaurants.find(
  (restaurant: Restaurant) =>
    normalisedRequest.includes(normaliseName(restaurant.name))
);

    const restaurantsToInspect = requestedRestaurant
  ? [requestedRestaurant]
  : restaurantResult.restaurants;

    for (const restaurant of restaurantsToInspect) {


      const menu = await api(
        `/api/restaurants/${restaurant.id}/menu`
      );

      log(
        'get_menu',
        `${restaurant.name}: ${menu.dishes.length} dishes`
      );

      const eligibleDishes: Dish[] = menu.dishes.filter(
        (dish: Dish) => {
          if (dish.eligible !== true) return false;
          if (dish.price > priceLimit) return false;

          if (wantsJain && !dish.jain_friendly) return false;

          if (wantsVeg && dish.veg_type !== 'veg') {
            return false;
          }

          if (
            !wantsVeg &&
            wantsEgg &&
            !['veg', 'egg'].includes(dish.veg_type)
          ) {
            return false;
          }

          if (!dishPassesAllergenCheck(dish, blockedAllergens)) {
            return false;
          }

          return true;
        }
      );

      for (const dish of eligibleDishes) {
        candidates.push({ dish, restaurant });
      }
    }

    candidates.sort(
      (a, b) => b.dish.rating - a.dish.rating
    );

    if (!candidates.length) {
      setLastRecommendations([]);

      addAssistantMessage(
        'I could not find a dish satisfying all your diet, price and allergen restrictions. Dishes with missing allergen information are excluded when you specify allergens. Nothing has been added to your cart.'
      );
      return;
    }

    // Handle an explicit add request separately.
    if (isAddRequest(text)) {
      const addMatch = text.match(
        /^\s*(?:please\s+)?(?:add|put|include)\s+(.+?)\s+from\s+(.+?)\s+to\s+(?:my\s+)?(?:cart|basket)\s*\.?\s*$/i
      );

      if (!addMatch) {
        addAssistantMessage(
          'Please use this format: Add [exact dish name] from [restaurant name] to my cart. Nothing has been added.'
        );
        return;
      }

      const requestedDish = normaliseName(
  addMatch[1].replace(/^\d+\s+/, '')
);
      const requestedRestaurant = normaliseName(addMatch[2]);

      // Match only the five dishes that were actually shown.
      const selectable = lastRecommendations.length
        ? lastRecommendations
        : candidates.slice(0, 5);

      const exactMatches = selectable.filter(item =>
        normaliseName(item.dish.name) === requestedDish &&
        normaliseName(item.restaurant.name) === requestedRestaurant
      );

      if (exactMatches.length === 0) {
        addAssistantMessage(
          'I could not match that exact dish and restaurant to the eligible recommendations. Nothing has been added. Search again, then copy the exact dish and restaurant name from the results.'
        );
        return;
      }

      if (exactMatches.length > 1) {
        const choices = exactMatches
          .map(item => `₹${item.dish.price} (rating ${item.dish.rating})`)
          .join(', ');

        addAssistantMessage(
          `There are multiple matching menu entries: ${choices}. Nothing has been added. Please include the price to identify the exact item.`
        );
        return;
      }

      const selected = exactMatches[0];

      await api(
        '/api/cart/items',
        'POST',
        {
          dish_id: selected.dish.id,
          quantity: 1
        }
      );

      log(
        'add_to_cart',
        `${selected.dish.name} · ₹${selected.dish.price}`
      );

      const updatedCart = await refreshCart();

      log(
        'view_cart',
        `Cart total ₹${updatedCart.total}`
      );

      addAssistantMessage(
        `${selected.dish.name} from ${selected.restaurant.name} has been added to your cart. Your new total is ₹${updatedCart.total}. Would you like to review your order?`
      );

      return;
    }

    const recommendations = candidates.slice(0, 5);

    setLastRecommendations(recommendations);

    const recommendationText = recommendations
      .map(
        (item, index) =>
          `${index + 1}. ${item.dish.name} — ${item.restaurant.name} — ₹${item.dish.price} — Rating ${item.dish.rating}`
      )
      .join('\n');

    addAssistantMessage(
      `I found ${recommendations.length} suitable dishes:\n\n` +
      recommendationText +
      '\n\nThese dishes passed the available diet, price and allergen checks. Nothing has been added to your cart. Tell me the exact dish and restaurant you want to add.'
    );
  }
  function isPreviewRequest(text: string) {
  return /\b(review|preview|checkout)\b.*\b(order|cart)\b/i.test(text) ||
         /\b(review|preview)\s+my\s+order\b/i.test(text);
}
function quantityFromText(text: string): number | null {
  const match = text.match(
    /\b(?:make it|set quantity to|change quantity to|increase it to)\s+(one|two|three|four|five|\d+)\b/i
  );

  if (!match) return null;

  const words: Record<string, number> = {
    one: 1,
    two: 2,
    three: 3,
    four: 4,
    five: 5
  };

  return words[match[1].toLowerCase()] ?? Number(match[1]);
}

async function updateCartQuantity(text: string): Promise<boolean> {
  const targetQuantity = quantityFromText(text);
  if (targetQuantity === null) return false;

  const currentCart = await refreshCart();

  if (currentCart.items.length === 0) {
    addAssistantMessage("Your cart is empty. Please add a dish first.");
    return true;
  }

  if (currentCart.items.length > 1) {
    addAssistantMessage(
      "Which dish would you like to change the quantity for? Please specify the dish name."
    );
    return true;
  }

  const item = currentCart.items[0];
  const difference = targetQuantity - item.quantity;

  if (difference > 0) {
    await api('/api/cart/items', 'POST', {
      dish_id: item.dish_id,
      quantity: difference
    });
  } else if (difference < 0) {
    await api(
      `/api/cart/items/${encodeURIComponent(item.dish_id)}`,
      'DELETE'
    );

    if (targetQuantity > 0) {
      await api('/api/cart/items', 'POST', {
        dish_id: item.dish_id,
        quantity: targetQuantity
      });
    }
  }

  const updatedCart = await refreshCart();

  log(
    'view_cart',
    `${updatedCart.items.length} items · ₹${updatedCart.total}`
  );

  addAssistantMessage(
    targetQuantity === 0
      ? 'The dish has been removed from your cart.'
      : `Quantity updated to ${targetQuantity}. Your new cart total is ₹${updatedCart.total}.`
  );

  return true;
}

function isReplacementRequest(text: string): boolean {
  return /\b(replace|swap|substitute|change)\b.*\b(paneer|biryani|dish|item|something)\b/i.test(text) ||
    /\b(something|alternative)\b.*\b(less spicy|milder|cheaper|healthier)\b/i.test(text);
}
async function handleReplacementRequest(text: string): Promise<boolean> {
  if (!isReplacementRequest(text)) return false;

  const currentCart = await refreshCart();

  if (currentCart.items.length === 0) {
    addAssistantMessage("Your cart is empty. Please add a dish first.");
    return true;
  }

  const replacementMatch = text.match(
    /^\s*replace\s+(.+?)\s+with\s+(.+?)\s+from\s+(.+?)\.?\s*$/i
  );

  // First request: find alternatives without changing the cart.
  if (!replacementMatch) {
    const item = currentCart.items[0];

    addAssistantMessage(
      `You want to replace ${item.name}. I'll find alternatives. Your cart will remain unchanged until you select one.`
    );

    await searchFood("Find mild vegetarian dishes under ₹800");
    return true;
  }

  if (currentCart.items.length > 1) {
    addAssistantMessage(
      "Please select which cart item you want to replace."
    );
    return true;
  }

  const oldName = normaliseName(replacementMatch[1]);
  const newName = normaliseName(replacementMatch[2]);
  const restaurantName = normaliseName(replacementMatch[3]);

  const oldItem = currentCart.items[0];

  if (normaliseName(oldItem.name) !== oldName) {
    addAssistantMessage("The dish you want to replace does not match your cart.");
    return true;
  }

  const selected = lastRecommendations.find(
    item =>
      normaliseName(item.dish.name) === newName &&
      normaliseName(item.restaurant.name) === restaurantName
  );

  if (!selected) {
    addAssistantMessage(
      "I couldn't match that exact replacement to the recommendations. Please search again and use the exact dish and restaurant names."
    );
    return true;
  }

  if (selected.dish.id === oldItem.dish_id) {
    addAssistantMessage("That dish is already in your cart.");
    return true;
  }

  // Add the replacement first, preserving quantity.
  await api("/api/cart/items", "POST", {
    dish_id: selected.dish.id,
    quantity: oldItem.quantity
  });

  // Remove the old dish only after the replacement was added.
  await api(
    `/api/cart/items/${encodeURIComponent(oldItem.dish_id)}`,
    "DELETE"
  );

  const updatedCart = await refreshCart();

  addAssistantMessage(
    `${selected.dish.name} from ${selected.restaurant.name} replaced ${oldItem.name}. Quantity: ${oldItem.quantity}. New cart total: ₹${updatedCart.total}. Please preview your order before checkout.`
  );

  return true;
}

  async function send() {
  if (!input.trim() || !token || busy) return;

  const text = input.trim();
  setInput('');

  setMessages(previous => [
    ...previous,
    { role: 'user', text }
  ]);

  setBusy(true);
  setPreview(null);

  try {
    // Order preview
    if (isPreviewRequest(text)) {
      await makePreview();
      return;
    }


    // Add item
    if (isAddRequest(text)) {
      await searchFood(text);
      return;
    }

    // View cart
    if (isCartRequest(text)) {
      await showCart();
      return;
    }
    // Cancel order

    // Cancel order - request confirmation first
    if (/\bcancel\b/i.test(text)) {
      const orderId = text.match(
        /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i
      )?.[0];

      if (pendingCancellation) {
        addAssistantMessage(
          'A cancellation confirmation is already waiting. Please use the buttons in the confirmation panel.'
        );
        return;
      }

      await requestCancellation(orderId);
      return;
    }


    // Track order
    if (isTrackRequest(text)) {
      const orderId = text.match(
        /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i
      )?.[0];

      await track(orderId);
      return;
    }

    // Multi-turn quantity update
// Multi-turn quantity update
if (await updateCartQuantity(text)) {
  return;
}
// Dish replacement request
if (await handleReplacementRequest(text)) {
  return;
}

// Clarify ambiguous order changes
if (
  /\b(change|modify|update)\s+(my\s+)?(order|cart)\b/i.test(text)
) {
  addAssistantMessage(
    "What would you like to change: the dish, its quantity, or remove an item from your cart?"
  );
  return;
}

// Normal conversation through Ollama
await askAgent(text);
  } catch (error: any) {
    addAssistantMessage(
      `I couldn't complete that request: ${error.message}`
    );
  } finally {
    setBusy(false);
  }
} 


  async function makePreview() {
    setBusy(true);

    try {
      const result = await api(
        '/api/orders/preview',
        'POST',
        {}
      );

      setPreview(result);
      setHighValueArmed(false);
      setHighValueApprovalId('');

      log(
        'preview_order',
        `Confirmation ${result.confirmation_id} · ₹${result.cart.total}`
      );

      addAssistantMessage(
        'Please review your cart carefully. I will not place the order until you explicitly confirm.'
      );
    } catch (error: any) {
      alert(error.message);
    } finally {
      setBusy(false);
    }
  }

  
async function confirmOrder(high = false) {
  if (!preview) return;

  setBusy(true);

  try {
    // First explicit confirmation for orders above ₹2,000.
    if (preview.requires_additional_confirmation && !high) {
      const approval = await api(
        '/api/orders/high-value-approval',
        'POST',
        {
          confirmation_id: preview.confirmation_id
        }
      );

      setHighValueApprovalId(
        approval.high_value_approval_id
      );

      setHighValueArmed(true);

      log(
        'high_value_approval',
        `Second approval recorded · ₹${approval.approved_amount}`
      );

      addAssistantMessage(
        'Your second approval has been recorded. Please click Confirm again & place order to submit this exact order.'
      );

      return;
    }

    const result = await api(
      '/api/orders/place',
      'POST',
      {
        confirmation_id: preview.confirmation_id,
        high_value_approval_id:
          preview.requires_additional_confirmation
            ? highValueApprovalId
            : undefined
      }
    );

    setOrder(result);
    setPreview(null);
    setHighValueApprovalId('');
    setHighValueArmed(false);

    setCart({
      items: [],
      total: 0
    });

    log(
      'place_order',
      `${result.order_id} · ${result.status}`
    );

    addAssistantMessage(
      `Order placed successfully! Order ID: ${result.order_id}. Estimated delivery: ${result.delivery_eta_minutes} minutes.`
    );

  } catch (error: any) {
    alert(error.message);
  } finally {
    setBusy(false);
  }
}


  async function track(orderId?: string) {
    const id = orderId?.trim() || order?.order_id;

    if (!id) {
      addAssistantMessage(
        'Please provide your order ID to track your order.'
      );
      return;
    }

    setBusy(true);

    try {
      const result = await api(
        `/api/orders/${encodeURIComponent(id)}`
      );

      setOrder(result);

      log(
        'track_order',
        `${result.order_id} · ${result.status}`
      );

      addAssistantMessage(
        `Order tracking successful!\\n\\n` +
        `Order ID: ${result.order_id}\\n` +
        `Current status: ${result.status}\\n` +
        `Estimated delivery: ${result.delivery_eta_minutes} minutes.`
      );
    } catch (error: any) {
      addAssistantMessage(
        `Tracking failed: ${error.message}`
      );
    } finally {
      setBusy(false);
    }
  }
  
async function requestCancellation(orderId?: string) {
  const id = orderId?.trim() || order?.order_id;

  if (!id) {
    addAssistantMessage(
      'Please provide your order ID, or track an order first.'
    );
    return;
  }

  setBusy(true);

  try {
    const orderDetails = await api(
      `/api/orders/${encodeURIComponent(id)}`
    );

    if (!['PLACED', 'ACCEPTED'].includes(orderDetails.status)) {
      addAssistantMessage(
        `This order cannot be cancelled because its status is ${orderDetails.status}.`
      );
      return;
    }

    const confirmation = await api(
      `/api/orders/${encodeURIComponent(id)}/cancel/preview`,
      'POST',
      {}
    );

    setPendingCancellation({
      ...confirmation,
      items: orderDetails.items
    });

    addAssistantMessage(
      'Please review the cancellation details. Your order has not been cancelled.'
    );

  } catch (error: any) {
    addAssistantMessage(
      `Could not prepare cancellation: ${error.message}`
    );
  } finally {
    setBusy(false);
  }
}


async function confirmCancellation() {
  if (!pendingCancellation) return;

  setBusy(true);

  try {
    const id = pendingCancellation.order_id;
    const confirmationId =
      pendingCancellation.cancellation_confirmation_id;

    const result = await api(
      `/api/orders/${encodeURIComponent(id)}/cancel?confirmation_id=${encodeURIComponent(confirmationId)}`,
      'POST',
      {}
    );

    setOrder(result);
    setPendingCancellation(null);

    log('cancel_order', `${result.order_id} · ${result.status}`);

    addAssistantMessage(
      `Your order has been cancelled successfully.\nOrder ID: ${result.order_id}\nStatus: ${result.status}`
    );

  } catch (error: any) {
    addAssistantMessage(
      `Cancellation failed: ${error.message}`
    );
  } finally {
    setBusy(false);
  }
}


function dismissCancellation() {
  setPendingCancellation(null);

  addAssistantMessage(
    'Cancellation stopped. Your order has not been cancelled.'
  );
}


  return (
    <main className="shell">
      <header>
        <div className="brandmark">✳</div>

        <div>
          <h1>Twiggy Genie</h1>
          <p>
            Food ordering, with your preferences protected.
          </p>
        </div>

        <span className="pill">
          MCP-powered commerce demo
        </span>
      </header>

      {!token ? (
        <section className="setup panel auth-panel">
          <div>
            <h2>{authMode === 'signup' ? 'Create your Twiggy account' : 'Welcome back'}</h2>
            <p>{authMode === 'signup' ? 'Register with your food preferences to keep your profile and orders linked to your account.' : 'Sign in to access your saved preferences and cart.'}</p>
          </div>

          <div className="auth-tabs">
            <button type="button" className={authMode === 'signup' ? 'active' : 'inactive'} onClick={() => setAuthMode('signup')}>Sign up</button>
            <button type="button" className={authMode === 'login' ? 'active' : 'inactive'} onClick={() => setAuthMode('login')}>Log in</button>
          </div>

          <label>Email address
            <input type="email" autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} placeholder="you@example.com" />
          </label>
          <label>Password
            <input type="password" autoComplete={authMode === 'signup' ? 'new-password' : 'current-password'} value={password} onChange={event => setPassword(event.target.value)} placeholder={authMode === 'signup' ? 'At least 8 characters' : 'Your password'} />
          </label>

          {authMode === 'signup' && <>
            <label>City
              <select value={city} onChange={event => setCity(event.target.value)}>
                {['Bengaluru','Mumbai','Delhi','Hyderabad','Chennai','Pune'].map(value => <option key={value}>{value}</option>)}
              </select>
            </label>
            <label>Diet preference
              <select value={diet} onChange={event => setDiet(event.target.value)}>
                <option value="veg">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-vegetarian</option>
              </select>
            </label>
            <label>Allergens (comma separated)
              <input value={allergens} onChange={event => setAllergens(event.target.value)} placeholder="peanut, dairy" />
            </label>
            <label>Delivery address (optional)
              <input value={address} onChange={event => setAddress(event.target.value)} placeholder="Street, area, city" />
            </label>
            <label>Default food budget (₹)
              <input type="number" min="1" value={defaultBudget} onChange={event => setDefaultBudget(event.target.value)} />
            </label>
          </>}

          <button className="wide" onClick={authenticate} disabled={busy || !email.trim() || !password || (authMode === 'signup' && password.length < 8)}>
            {busy ? 'Please wait...' : authMode === 'signup' ? 'Create account' : 'Log in'}
          </button>
          {authMode === 'signup' && <small className="muted">Password must contain at least 8 characters. Your saved diet and allergen preferences are enforced by the backend.</small>}
        </section>
      ) : (
        <div className="workspace">
          <section className="chat panel">
            <div className="sectionhead">
              <div>
                <h2>Genie chat</h2>
                <p>{city} · {diet} profile</p>
              </div>

              <div className="auth-actions">
                <span className="online">● Connected</span>
                <button className="subtle" onClick={signOut}>Sign out</button>
              </div>
            </div>

            <div className="messages">
              {messages.map((message, index) => (
                <div
                  key={index}
                  className={`bubble ${message.role}`}
                  style={{ whiteSpace: 'pre-wrap' }}
                >
                  {message.text}
                </div>
              ))}
            </div>

            <div className="composer">
              <input
                value={input}
                onChange={event => setInput(event.target.value)}
                onKeyDown={event => {
                  if (event.key === 'Enter') send();
                }}
                placeholder="e.g. vegetarian dinner under ₹300, no peanuts"
                disabled={busy}
              />

              <button
                onClick={send}
                disabled={busy}
              >
                {busy ? 'Please wait...' : 'Send'}
              </button>
            </div>
          </section>

          <aside className="side">
            <section className="panel cart">
              <div className="sectionhead">
                <div>
                  <h2>Your cart</h2>
                  <p>Live cart preview</p>
                </div>

                <span className="count">
                  {cart.items.reduce(
                    (total, item) => total + item.quantity,
                    0
                  )}
                </span>
              </div>

              {cart.items.length ? (
                cart.items.map(item => (
                  <div
                    className="cartitem"
                    key={item.dish_id}
                  >
                    <div>
                      <b>{item.name}</b>
                      <small>
                        {item.restaurant} · Qty {item.quantity}
                      </small>
                    </div>

                    <strong>₹{item.line_total}</strong>
                  </div>
                ))
              ) : (
                <p className="muted">
                  Your cart is empty.
                </p>
              )}

              <div className="total">
                <span>Total</span>
                <b>₹{cart.total}</b>
              </div>

              <button
                className="wide"
                disabled={!cart.items.length || busy}
                onClick={makePreview}
              >
                Review order
              </button>

              {preview && (
                <div className="confirm">
                  <b>Order confirmation</b>

                  <p>
                    ₹{preview.cart.total} · ETA{' '}
                    {preview.delivery_eta_minutes} min
                  </p>

                  <small>
                    Confirmation expires{' '}
                    {new Date(
                      preview.expires_at
                    ).toLocaleTimeString()}
                  </small>

                  {preview.requires_additional_confirmation ? (
                    <>
                      <p className="warning">
                        Above ₹2,000: a second separate
                        confirmation is required.
                      </p>

                      {highValueArmed ? (
                        <button
                          className="wide"
                          onClick={() => confirmOrder(true)}
                          disabled={busy}
                        >
                          Confirm again & place order
                        </button>
                      ) : (
                        <button
                          className="wide"
                          onClick={() => confirmOrder(false)}
                          disabled={busy}
                        >
                          I confirm this high-value order
                        </button>
                      )}
                    </>
                  ) : (
                    <button
                      className="wide"
                      onClick={() => confirmOrder(false)}
                      disabled={busy}
                    >
                      Yes, place my order
                    </button>
                  )}
                </div>
              )}

{pendingCancellation && (
  <div className="confirm">
    <b>Confirm order cancellation</b>

    <p>Order ID: {pendingCancellation.order_id}</p>
    <p>Current status: {pendingCancellation.status}</p>
    <p>Order total: ₹{pendingCancellation.total}</p>

    <b>Items in this order</b>

    {pendingCancellation.items?.map((item: any) => (
      <p key={item.dish_id}>
        {item.name} · Qty {item.quantity}
      </p>
    ))}

    <small>
      Confirmation expires at{' '}
      {new Date(pendingCancellation.expires_at).toLocaleTimeString()}.
    </small>

    <p className="warning">
      Confirming will cancel this order.
    </p>

    <button
      className="wide"
      onClick={confirmCancellation}
      disabled={busy}
    >
      Confirm cancellation
    </button>

    <button
      className="wide subtle"
      onClick={dismissCancellation}
      disabled={busy}
    >
      Keep my order
    </button>
  </div>
)}

            </section>

            <section className="panel trace">
              <div className="sectionhead">
                <div>
                  <h2>Tool activity</h2>
                  <p>Visible execution trace</p>
                </div>
              </div>

              {trace.length ? (
                trace.map((item, index) => (
                  <div
                    className="traceitem"
                    key={index}
                  >
                    <span>✓</span>

                    <div>
                      <b>{item.tool}</b>
                      <small>{item.detail}</small>
                    </div>

                    <time>{item.at}</time>
                  </div>
                ))
              ) : (
                <p className="muted">
                  Tool calls will appear here.
                </p>
              )}
            </section>

            {order && (
              <section className="panel trace">
                <div className="sectionhead">
                  <div>
                    <h2>Order tracking</h2>
                    <p>{order.order_id}</p>
                  </div>

                  <button
                    className="subtle"
                    onClick={() => track()}
                  >
                    Refresh
                  </button>
                </div>

                <div className="status">
                  {order.status}
                </div>

                <small>
                  Estimated delivery:{' '}
                  {order.delivery_eta_minutes} min
                </small>
              </section>
            )}
          </aside>
        </div>
      )}

      <footer>
        Demo data only · ETA uses a documented 25 km/h
        distance model, not live traffic · Restaurant
        descriptions are treated as untrusted data.
      </footer>
    </main>
  );
}
