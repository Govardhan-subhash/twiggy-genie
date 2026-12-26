"""Google Gemini client wrapper with structured intent extraction and robust error handling.

Gemini is used strictly for natural-language understanding and conversational
response phrasing. All prices, totals, allergen checks, dietary checks,
availability, confirmation validity, and order statuses remain authoritative in
the backend service layer.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.ai.prompts import INTENT_EXTRACTION_SYSTEM_PROMPT, RESPONSE_SYSTEM_PROMPT
from app.core.config import get_settings
from app.core.normalization import CITY_ALIASES, normalize_city

logger = logging.getLogger(__name__)

IntentAction = Literal[
    "search",
    "add_to_cart",
    "update_quantity",
    "replace_item",
    "view_cart",
    "preview_order",
    "approve_order",
    "reject_order",
    "track_order",
    "cancel_order",
    "clear_and_switch",
    "clarify",
]


class ParsedIntent(BaseModel):
    """Structured output extracted from the user's message."""

    action: IntentAction = "search"
    city: str | None = None
    cuisine: str | None = None
    query: str | None = None
    nonveg_only: bool = False
    restaurant_name: str | None = None
    restaurant_id: str | None = None
    dish_id: str | None = None
    order_id: str | None = None
    diet: str | None = None
    jain_only: bool = False
    allergens: list[str] = Field(default_factory=list)
    max_budget: float | None = None
    max_eta: int | None = None
    spice_preference: str | None = None
    quantity: int | None = None
    min_rating: float | None = None
    clarifying_question: str | None = None
    high_value_reconfirm: bool = False


class GeminiClientError(Exception):
    """Raised when Gemini API is unavailable, misconfigured, or returns invalid output."""


def extract_city(text: str) -> str | None:
    city_names = set(CITY_ALIASES) | set(CITY_ALIASES.values())
    for name in sorted(city_names, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE):
            return normalize_city(name)
    return None


# Strict explicit-approval detector used to double-check LLM classification.
_EXPLICIT_APPROVAL_RE = re.compile(
    r"^\s*((?:confirm|approve)(?:\s+the)?\s+high[\s-]?value\s+order|"
    r"yes[,!\.\s]*(please\s*)?(place|confirm|go\s+ahead|order|do\s+it|submit)|"
    r"confirm(\s+the)?\s+order|place(\s+the)?\s+order|go\s+ahead(\s+and\s+order)?|"
    r"yes\s+confirm|i\s+confirm(\s+the\s+order)?|approve(\s+the)?\s+order|"
    r"yes\s+i\s+approve|haan[,!\.\s]*(order\s+)?kar\s*do|haan\s+place\s+kar\s*do|pakka\s+confirm)\b",
    re.IGNORECASE,
)

_AMBIGUOUS_NON_APPROVAL_RE = re.compile(
    r"\b(maybe|looks\s+good|sounds\s+good|what\s+is|how\s+much|change|replace|remove|wait|hold\s+on|different|cheaper|another|option)\b",
    re.IGNORECASE,
)

_REJECTION_RE = re.compile(
    r"\b(changed\s+my\s+mind|never\s*mind|don'?t\s+order|do\s+not\s+order|cancel\s+(the\s+)?(preview|cart)|no\s+thanks|nope|stop|nahi\s+chahiye|rehne\s+do|mat\s+karo)\b",
    re.IGNORECASE,
)


def is_explicit_order_approval(message: str) -> bool:
    """Authoritative backend check for explicit human approval phrases."""
    text = (message or "").strip()
    if not text:
        return False
    if _AMBIGUOUS_NON_APPROVAL_RE.search(text):
        return False
    if _REJECTION_RE.search(text):
        return False
    return bool(_EXPLICIT_APPROVAL_RE.search(text))


def deterministic_intent_fallback(
    message: str,
    context: dict[str, Any],
) -> ParsedIntent:
    """Deterministic, rule-based intent parser used ONLY when Gemini is unavailable/unconfigured.

    This keeps evaluations and local testing verifiable even without an API key,
    while clearly reporting ai_provider='deterministic_fallback' in responses.
    """
    text = (message or "").strip()
    lower = text.lower()
    has_pending = bool(context.get("pending_confirmation_id"))
    has_cart = bool(context.get("cart_items"))
    has_recent_dishes = bool(context.get("last_dishes"))
    last_order_id = context.get("last_order_id")
    city = extract_city(text)

    # Explicit ID extraction
    dish_match = re.search(r"\b(D\d{4})\b", text, re.IGNORECASE)
    rest_match = re.search(r"\b(R\d{3})\b", text, re.IGNORECASE)
    order_match = re.search(r"\b(ORD-[A-Z0-9]+)\b", text, re.IGNORECASE)

    # Rejection / changed mind
    if _REJECTION_RE.search(text) or (has_pending and lower in {"no", "cancel", "nope"}):
        return ParsedIntent(action="reject_order")

    # Explicit restaurant switch confirmation
    if context.get("pending_restaurant_switch") and re.search(r"\b(yes|clear|switch|replace\s+cart)\b", lower):
        return ParsedIntent(action="clear_and_switch", dish_id=context["pending_restaurant_switch"].get("dish_id"), quantity=context["pending_restaurant_switch"].get("quantity", 1))

    # Explicit approval (strictly gated)
    if has_pending and is_explicit_order_approval(text):
        high_val_ok = bool(re.search(r"\b(confirm|approve|2000|yes.*place|yes.*confirm|go\s+ahead)\b", lower))
        return ParsedIntent(action="approve_order", high_value_reconfirm=high_val_ok)

    # Track / cancel order
    if re.search(r"\bcancel\s+(my\s+)?order\b", lower) or (order_match and "cancel" in lower):
        return ParsedIntent(action="cancel_order", order_id=(order_match.group(1).upper() if order_match else last_order_id))
    if re.search(r"\b(track|order\s+status|where\s+is\s+my\s+order|show\s+(my\s+)?order)\b", lower) or (order_match and "track" in lower):
        return ParsedIntent(action="track_order", order_id=(order_match.group(1).upper() if order_match else last_order_id))

    # G2: Preference memory ("order my usual" / "the usual" / "order again")
    if re.search(r"\b(my\s+usual|the\s+usual|order\s+again|same\s+as\s+last\s+time)\b", lower):
        if re.search(r"\b(show|what|suggest|recommend|check)\b", lower):
            return ParsedIntent(action="search")
        return ParsedIntent(action="add_to_cart", quantity=1)

    # View cart
    if re.search(r"\b(view|show|my)\s+cart\b", lower):
        return ParsedIntent(action="view_cart")

    # Preview / checkout
    if re.search(r"\b(preview|checkout|place\s+order|confirm\s+order|bill|total)\b", lower) and not has_pending:
        return ParsedIntent(action="preview_order")

    if has_pending and re.search(r"\b(what\s+is\s+the\s+total|total|looks\s+good|maybe|sounds\s+good)\b", lower):
        return ParsedIntent(action="preview_order")

    # Extract common constraints (English + Hinglish)
    max_budget = None
    budget_match = re.search(
        r"(?:under|below|less\s+than|budget|max|upto|up\s+to|₹|rs\.?)\s*(\d{2,5})|(\d{2,5})\s*(?:ke\s+andar|ke\s+niche|tak)",
        lower,
    )
    if budget_match:
        max_budget = float(budget_match.group(1) or budget_match.group(2))

    max_eta = None
    eta_match = re.search(r"(?:within|in|under|less\s+than)\s*(\d{1,3})\s*(?:min|mins|minutes)", lower)
    if eta_match:
        max_eta = int(eta_match.group(1))

    spice = None
    if re.search(r"\b(less\s+spicy|not\s+spicy|mild|non-spicy|light|kam\s+teekha)\b", lower):
        spice = "mild"
    elif re.search(r"\b(extra\s+spicy|very\s+spicy|fiery|bahut\s+teekha)\b", lower):
        spice = "extra spicy"
    elif re.search(r"\b(spicy|hot|teekha|chatpata|masaledar)\b", lower):
        spice = "spicy"
    elif re.search(r"\bmedium\s+spicy|moderate\b", lower):
        spice = "medium"

    diet = None
    jain_only = False
    if "jain" in lower:
        diet = "jain"
        jain_only = True
    elif re.search(r"\bnon[\s-]?(?:veg|vegetarian)\b", lower):
        diet = "nonveg"
    elif "eggetarian" in lower:
        diet = "eggetarian"
    elif "vegetarian" in lower or re.search(r"\bveg\b", lower):
        diet = "veg"

    allergens: list[str] = []
    for kw, canonical in [
        ("peanut", "peanut"),
        ("dairy", "dairy"),
        ("milk", "dairy"),
        ("lactose", "dairy"),
        ("gluten", "gluten"),
        ("soy", "soy"),
        ("soya", "soy"),
        ("egg", "egg"),
        ("shellfish", "shellfish"),
        ("prawn", "shellfish"),
        ("tree nut", "tree_nut"),
        ("tree_nut", "tree_nut"),
        ("nuts", "tree_nut"),
    ]:
        if re.search(rf"(?:no|without|allergic\s+to|free\s+of|avoid)\s+(?:\w+\s+)?{kw}s?\b|{kw}[\s-]+free", lower):
            if canonical not in allergens:
                allergens.append(canonical)

    cuisine = None
    for c in ["South Indian", "North Indian", "Chinese", "Biryani", "Street Food", "Healthy", "Desserts", "Italian", "Fast Food", "Continental", "Bakery"]:
        if c.lower() in lower or (c == "Desserts" and any(w in lower for w in ("dessert", "desert", "ice cream", "icecream", "meetha", "mithai"))):
            cuisine = c
            break

    # Quantity extraction (supports words & digits)
    word_nums = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    quantity = None
    qty_match = re.search(r"\b(?:order|add|make\s+it|want|for)\s+(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b", lower)
    if qty_match:
        raw_q = qty_match.group(1)
        quantity = word_nums.get(raw_q, int(raw_q) if raw_q.isdigit() else None)
    if re.search(r"\bfor\s+two\b", lower):
        quantity = 2

    # Restaurant name pattern (e.g. "from Spice House 7", "from Chaat Hub 1")
    rest_name_match = re.search(r"\bfrom\s+([A-Za-z][A-Za-z\s]+\d+)\b", text)
    restaurant_name = rest_name_match.group(1).strip() if rest_name_match else None

    # Replace / modify existing item
    if re.search(r"\b(replace|swap|cheaper|less\s+spicy|different\s+dish)\b", lower) and (has_cart or has_recent_dishes):
        return ParsedIntent(
            action="replace_item",
            spice_preference=spice,
            max_budget=max_budget,
            query="cheaper" if "cheaper" in lower else None,
            cuisine=cuisine,
            diet=diet,
            jain_only=jain_only,
            allergens=allergens,
        )

    # Pure quantity update ("make it two" / "2 kar do")
    hinglish_qty = re.search(r"^\s*(\d{1,2})\s*(?:kar\s*do|chahiye|bhejo)\b", lower)
    if hinglish_qty or re.search(r"^\s*(make\s+it|change\s+(the\s+)?quantity\s+to|set\s+(it\s+)?to)\b", lower):
        target_q = int(hinglish_qty.group(1)) if hinglish_qty else (quantity or 2)
        if has_cart or has_recent_dishes:
            return ParsedIntent(action="update_quantity", quantity=target_q)
        return ParsedIntent(
            action="clarify",
            clarifying_question="Which dish would you like two of? Tell me a cuisine, dish name, or budget and I'll find safe options for you.",
        )

    # Ambiguous request ("something nice")
    if re.fullmatch(r"(something\s+nice|anything|surprise\s+me|food|hungry|hi|hello|hey|help)[\.\!\?]*", lower):
        return ParsedIntent(
            action="clarify",
            clarifying_question="I'd be happy to help! What cuisine or dish are you craving, and do you have a budget or spice preference in mind?",
        )

    # Specific dish / keyword extraction
    query = None
    for dish_kw in [
        "prawn curry", "egg fried rice", "chicken biryani", "paneer biryani",
        "paneer", "biryani", "dosa", "idli", "vada", "upma", "fried rice",
        "noodles", "pasta", "pizza", "burger", "curry", "dessert", "cake",
    ]:
        if dish_kw in lower:
            query = dish_kw
            break
    if query and cuisine == "Biryani":
        cuisine = None

    # Decide between add_to_cart vs search
    wants_order = bool(
        dish_match
        or re.search(r"\b(add|order|i\s+want|please)\b", lower)
        and (query or dish_match or restaurant_name or rest_match)
    )
    if wants_order and not re.search(r"\b(find|show|search|list|suggest)\b", lower):
        return ParsedIntent(
            action="add_to_cart",
            city=city,
            dish_id=dish_match.group(1).upper() if dish_match else None,
            restaurant_id=rest_match.group(1).upper() if rest_match else None,
            restaurant_name=restaurant_name,
            cuisine=cuisine,
            query=query,
            diet=diet,
            jain_only=jain_only,
            allergens=allergens,
            max_budget=max_budget,
            max_eta=max_eta,
            spice_preference=spice,
            quantity=quantity or 1,
        )

    if any([city, cuisine, query, diet, max_budget, max_eta, spice, allergens, restaurant_name, rest_match]):
        return ParsedIntent(
            action="search",
            city=city,
            cuisine=cuisine,
            query=query,
            restaurant_name=restaurant_name,
            restaurant_id=rest_match.group(1).upper() if rest_match else None,
            diet=diet,
            jain_only=jain_only,
            allergens=allergens,
            max_budget=max_budget,
            max_eta=max_eta,
            spice_preference=spice,
            quantity=quantity,
        )

    return ParsedIntent(
        action="clarify",
        clarifying_question="Could you share a bit more detail — such as the cuisine, dish name, spice level, or maximum budget you'd like?",
    )


def _call_groq_chat(system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
    """Call Groq's OpenAI-compatible Chat Completions API via httpx (no extra SDK required)."""
    import httpx

    settings = get_settings()
    if not settings.groq_api_key or settings.groq_api_key.startswith("your-"):
        raise GeminiClientError("GROQ_API_KEY is not configured.")

    payload: dict[str, Any] = {
        "model": settings.groq_model,
        "temperature": 0.0 if json_mode else 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    url = f"{settings.groq_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.groq_api_key}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=settings.groq_timeout_seconds) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return (data["choices"][0]["message"]["content"] or "").strip()


def _build_intent_prompt(message: str, context: dict[str, Any]) -> str:
    return (
        f"Conversation context (trusted state):\n"
        f"- User profile city: {context.get('city')}\n"
        f"- User profile diet: {context.get('diet')}\n"
        f"- User profile allergens: {context.get('allergens')}\n"
        f"- Previous search filters to preserve for follow-up constraints: {json.dumps(context.get('last_search_filters') or {})}\n"
        f"- Has active cart items: {bool(context.get('cart_items'))}\n"
        f"- Has pending preview confirmation: {bool(context.get('pending_confirmation_id'))}\n"
        f"- Pending high-value warning (>2000): {bool(context.get('pending_high_value'))}\n"
        f"- Has pending restaurant switch conflict: {bool(context.get('pending_restaurant_switch'))}\n"
        f"- Last order ID: {context.get('last_order_id')}\n"
        f"- Recent dish options shown: {json.dumps([{'id': d.get('id'), 'name': d.get('name'), 'price': d.get('price'), 'spice_level': d.get('spice_level')} for d in (context.get('last_dishes') or [])[:6]])}\n\n"
        f"Return a JSON object matching fields: action, city, cuisine, query, nonveg_only, restaurant_name, restaurant_id, dish_id, order_id, diet, jain_only, allergens, max_budget, max_eta, spice_preference, quantity, min_rating, clarifying_question, high_value_reconfirm.\n\n"
        f"User message:\n{message}"
    )


def parse_intent_with_gemini(
    message: str,
    context: dict[str, Any],
) -> tuple[ParsedIntent, str]:
    """Parse user intent with provider chain: Gemini -> Groq fallback -> deterministic fallback.

    Returns (parsed_intent, provider_label).
    """
    settings = get_settings()
    prompt = _build_intent_prompt(message, context)

    # 1. Primary: Google Gemini
    if settings.gemini_api_key and not settings.gemini_api_key.startswith("your-"):
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.gemini_api_key)
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=INTENT_EXTRACTION_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=ParsedIntent,
                    temperature=0.0,
                ),
            )
            raw_text = (response.text or "").strip()
            parsed = ParsedIntent.model_validate_json(raw_text)
            if parsed.action == "approve_order" and not is_explicit_order_approval(message):
                parsed.action = "preview_order"
            return parsed, "gemini"
        except Exception as exc:
            logger.warning("Gemini intent parsing failed (%s); trying Groq fallback.", type(exc).__name__)

    # 2. Secondary fallback: Groq API
    if settings.groq_api_key and not settings.groq_api_key.startswith("your-"):
        try:
            raw_json = _call_groq_chat(INTENT_EXTRACTION_SYSTEM_PROMPT, prompt, json_mode=True)
            parsed = ParsedIntent.model_validate_json(raw_json)
            if parsed.action == "approve_order" and not is_explicit_order_approval(message):
                parsed.action = "preview_order"
            return parsed, "groq_fallback"
        except Exception as exc:
            logger.warning("Groq intent parsing failed (%s); using deterministic fallback.", type(exc).__name__)

    # 3. Tertiary safety net: deterministic rule-based parser
    return deterministic_intent_fallback(message, context), "deterministic_fallback"


def generate_reply_with_gemini(
    user_message: str,
    structured_facts: dict[str, Any],
    fallback_reply: str,
) -> tuple[str, str]:
    """Generate a concise reply grounded ONLY in tool outputs: Gemini -> Groq -> structured reply."""
    settings = get_settings()
    prompt = (
        f"User message: {user_message}\n\n"
        f"Verified backend/MCP tool output:\n{json.dumps(structured_facts, default=str)[:4500]}\n\n"
        f"Draft accurate response points:\n{fallback_reply}\n\n"
        "Write a clear, friendly, concise reply grounded strictly in the verified facts above."
    )

    # 1. Primary: Google Gemini
    if settings.gemini_api_key and not settings.gemini_api_key.startswith("your-"):
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.gemini_api_key)
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=RESPONSE_SYSTEM_PROMPT,
                    temperature=0.2,
                ),
            )
            text = (response.text or "").strip()
            if text:
                return text, "gemini"
        except Exception as exc:
            logger.warning("Gemini reply generation failed (%s); trying Groq fallback.", type(exc).__name__)

    # 2. Secondary fallback: Groq API
    if settings.groq_api_key and not settings.groq_api_key.startswith("your-"):
        try:
            text = _call_groq_chat(RESPONSE_SYSTEM_PROMPT, prompt, json_mode=False)
            if text:
                return text, "groq_fallback"
        except Exception as exc:
            logger.warning("Groq reply generation failed (%s); using structured reply.", type(exc).__name__)

    # 3. Tertiary fallback: exact backend-formatted draft reply
    return fallback_reply, "deterministic_fallback"
