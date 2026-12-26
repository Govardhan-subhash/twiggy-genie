"""Small, explainable LangGraph workflow for Twiggy Genie conversational ordering.

Graph flow:
    understand_request -> route_action ->
        clarify_node
        search_node
        cart_node
        preview_node
        approval_node      (ONLY calls place_order after explicit human approval!)
        reject_node
        track_node
        cancel_node
    -> compose_reply -> END

Every commerce action invokes our real `/mcp` endpoint via `app.ai.mcp_client`
using the authenticated user's Bearer JWT token. State is persisted in
`chat_sessions.workflow_state` in PostgreSQL so multi-turn chats recover cleanly
across backend restarts.
"""

from __future__ import annotations

from contextvars import ContextVar
import re
from typing import Any, Awaitable, Callable, TypedDict

from langgraph.graph import END, StateGraph

from app.ai.gemini_client import (
    ParsedIntent,
    extract_city,
    generate_reply_with_gemini,
    is_explicit_order_approval,
    parse_intent_with_gemini,
)
from app.ai.mcp_client import call_mcp_tool
from app.core.normalization import normalize_diet
from app.core.database import SessionLocal
from app.models.restaurant import Dish, Restaurant


_MEAT_SPECIFIC_QUERY_RE = re.compile(
    r"\b(chicken|mutton|lamb|beef|pork|fish|seafood|prawn|shrimp|crab|turkey|duck)\b",
    re.IGNORECASE,
)
_DIET_LABELS = {
    "veg": "vegetarian",
    "jain": "Jain",
    "eggetarian": "eggetarian",
    "nonveg": "non-vegetarian",
}
_DIET_RESTRICTIVENESS = {"jain": 0, "veg": 1, "eggetarian": 2, "nonveg": 3}

# Request-scoped async callback used by /api/chat/stream (G1) to emit live tool
# events while the LangGraph workflow executes.
_stream_event_sink: ContextVar[Callable[[dict[str, Any]], Awaitable[None]] | None] = ContextVar(
    "_stream_event_sink", default=None
)


def set_stream_event_sink(sink: Callable[[dict[str, Any]], Awaitable[None]] | None):
    return _stream_event_sink.set(sink)


def reset_stream_event_sink(token) -> None:
    _stream_event_sink.reset(token)


class GenieState(TypedDict, total=False):
    # Inputs for this turn
    user_message: str
    bearer_token: str
    profile: dict[str, Any]
    mcp_url: str | None

    # Persisted conversation state (loaded from / saved to PostgreSQL)
    last_dishes: list[dict[str, Any]]
    last_restaurants: list[dict[str, Any]]
    pending_confirmation_id: str | None
    pending_preview: dict[str, Any] | None
    pending_high_value: bool
    awaiting_high_value_reconfirm: bool
    pending_restaurant_switch: dict[str, Any] | None
    order_preferences: dict[str, Any]
    pending_dietary_confirmation: dict[str, Any] | None
    pending_location_change: bool
    dietary_consent_id: str | None
    dietary_consent_diet: str | None
    dietary_consent_requested: str | None
    last_order_id: str | None
    last_search_filters: dict[str, Any]

    # Working turn outputs
    intent: dict[str, Any]
    ai_provider: str
    tool_calls: list[dict[str, Any]]
    cart: dict[str, Any] | None
    preview: dict[str, Any] | None
    order: dict[str, Any] | None
    restaurants: list[dict[str, Any]]
    awaiting_clarification: bool
    pending_approval: bool
    high_value_approval_required: bool
    dietary_confirmation: dict[str, str] | None
    dietary_confirmation_waiting: bool
    draft_reply: str
    structured_facts: dict[str, Any]
    reply: str


def _explicit_requested_diet(message: str) -> str | None:
    """Infer a diet only from explicit diet wording or an unambiguous dish protein."""
    text = (message or "").lower()
    nonveg_pattern = r"\bnon[\s-]?(?:veg|vegetarian)\b"
    nonveg_match = re.search(nonveg_pattern, text)
    if nonveg_match and not re.search(
        r"\b(?:no|without|avoid|exclude|not)\s+(?:any\s+)?$",
        text[max(0, nonveg_match.start() - 24) : nonveg_match.start()],
    ):
        return "nonveg"
    if re.search(r"\b(?:not|don't want|do not want)\s+(?:a\s+)?(?:veg|vegetarian)\b", text):
        return "nonveg"
    text_without_nonveg = re.sub(nonveg_pattern, " ", text)
    protein_pattern = r"\b(meat|chicken|mutton|lamb|beef|pork|fish|seafood|prawn|shrimp|crab|turkey|duck)\b"
    for protein in re.finditer(protein_pattern, text_without_nonveg):
        prefix = text_without_nonveg[max(0, protein.start() - 32) : protein.start()]
        if not re.search(
            r"\b(?:no|without|avoid|exclude|not|don't|do not)\s+(?:any\s+)?(?:want\s+)?$",
            prefix,
        ):
            return "nonveg"
    text = text_without_nonveg
    if re.search(r"\b(jain)\b", text):
        return "jain"
    if re.search(r"\b(eggetarian|egg-based)\b", text):
        return "eggetarian"
    if re.search(r"\b(vegetarian|veggie|veg)\b", text):
        return "veg"
    if re.search(r"\b(egg biryani|egg fried rice|egg curry|egg dosa)\b", text):
        return "eggetarian"
    return None


def _diet_choice(message: str) -> bool | None:
    """Return True/False only for a clear response to the dietary confirmation."""
    normalized = re.sub(r"[.!?]+$", "", (message or "").strip().lower())
    accepted = {"yes", "yes please", "yes continue", "yes, continue", "continue", "proceed", "go ahead"}
    declined = {
        "no",
        "no keep vegetarian",
        "no, keep vegetarian",
        "no keep my saved preference",
        "no, keep my saved preference",
        "keep vegetarian",
        "keep my saved preference",
    }
    if normalized in accepted:
        return True
    if normalized in declined:
        return False
    return None


def _diet_choice_for_pending(message: str, pending: dict[str, Any]) -> bool | None:
    choice = _diet_choice(message)
    if choice is not None:
        return choice

    requested_diet = pending.get("requested_diet")
    explicit_diet = _explicit_requested_diet(message)
    if explicit_diet == requested_diet and re.search(
        r"\b(need|want|looking for|order|get|find)\b",
        message,
        re.IGNORECASE,
    ):
        return True
    return None


def _asks_for_location_change(message: str) -> bool:
    return bool(
        re.search(
            r"\b(?:check|search|look|try|find)\b.{0,24}\b(?:other|another|different)\b.{0,16}\b(?:location|city|area)\b"
            r"|\b(?:other|another|different)\s+(?:location|city|area)\b",
            message,
            re.IGNORECASE,
        )
    )


def _city_only_followup(message: str, city: str | None) -> bool:
    if not city:
        return False
    remainder = re.sub(re.escape(city), " ", message, flags=re.IGNORECASE)
    remainder = re.sub(r"\b(check|search|look|try|find|in|at|around|please|now|the|city|location|area|for)\b", " ", remainder, flags=re.IGNORECASE)
    return not re.sub(r"[\s,.;!?]", "", remainder)


def _budget_only_followup(message: str) -> float | None:
    match = re.fullmatch(
        r"\s*(?:(?:and\s+)?(?:under|below|less\s+than|up\s+to|upto|at\s+most|max(?:imum)?(?:\s+budget)?|budget\s+(?:under|of|to)))"
        r"\s*(?:₹|rs\.?\s*)?\s*([\d,]+(?:\.\d+)?)\s*(?:rupees|inr)?[.!]?\s*",
        message,
        re.IGNORECASE,
    )
    if not match:
        return None
    return float(match.group(1).replace(",", ""))


def _intent_from_filters(filters: dict[str, Any], city: str | None = None) -> ParsedIntent:
    allowed = set(ParsedIntent.model_fields)
    values = {key: value for key, value in filters.items() if key in allowed}
    values["action"] = "search"
    if city:
        values["city"] = city
    return ParsedIntent.model_validate(values)


def _diet_confirmation_prompt(saved_diet: str, requested_diet: str) -> str:
    saved_label = _DIET_LABELS.get(saved_diet, saved_diet)
    requested_label = _DIET_LABELS.get(requested_diet, requested_diet)
    return (
        f"Your saved preference is {saved_label}, but this request asks for {requested_label} food. "
        f"Would you like me to continue with {requested_label} options for this request? "
        "If you add an option, this choice applies to this cart only. Your saved preference will not change."
    )


def _diet_request_is_less_restrictive(saved_diet: str, requested_diet: str) -> bool:
    saved_rank = _DIET_RESTRICTIVENESS.get(saved_diet)
    requested_rank = _DIET_RESTRICTIVENESS.get(requested_diet)
    return saved_rank is not None and requested_rank is not None and requested_rank > saved_rank


def _summarize_tool_result(tool_name: str, result: dict[str, Any]) -> tuple[str, str]:
    if not result.get("ok"):
        err = str(result.get("error", "Tool error"))
        status = "blocked" if any(w in err.lower() for w in ["guardrail", "closed", "allergen", "diet", "expired", "reused", "modified", "unauthorized", "not authorized"]) else "error"
        return err[:220], status
    data = result.get("data", {})
    if tool_name == "search_restaurants":
        count = data.get("total_restaurants", len(data.get("restaurants", [])))
        return f"Found {count} matching open restaurant(s) passing safety filters.", "success"
    if tool_name == "get_menu":
        r = data.get("restaurant", {})
        return f"Loaded {data.get('total_dishes', 0)} dishes for {r.get('name', 'restaurant')}.", "success"
    if tool_name == "add_to_cart":
        if data.get("restaurant_conflict"):
            return "Single-restaurant cart conflict detected; asking user before clearing cart.", "blocked"
        return str(data.get("message") or f"Cart updated (total ₹{data.get('total_amount', 0):.2f})."), "success"
    if tool_name == "view_cart":
        return f"Cart has {data.get('item_count', 0)} item(s), total ₹{data.get('total_amount', 0):.2f}.", "success"
    if tool_name == "preview_order":
        return f"Preview created (Confirmation {data.get('confirmation_id')}, Total ₹{data.get('total_amount', 0):.2f}).", "success"
    if tool_name == "place_order":
        return f"Order {data.get('order_id')} placed (status: {data.get('status')}).", "success"
    if tool_name == "track_order":
        return f"Order {data.get('order_id')} is currently {data.get('status')}.", "success"
    if tool_name == "cancel_order":
        return str(data.get("message") or f"Order {data.get('order_id')} cancelled."), "success"
    return "Completed.", "success"


async def _invoke_and_trace(
    state: GenieState,
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Call an actual MCP tool over Streamable HTTP and append its trace entry."""
    traced_arguments = dict(arguments)
    if "dietary_consent_id" in traced_arguments:
        traced_arguments["dietary_consent_id"] = "[redacted]"

    sink = _stream_event_sink.get()
    if sink:
        await sink({"event": "tool_start", "tool_name": tool_name, "arguments": traced_arguments})

    result = await call_mcp_tool(
        tool_name=tool_name,
        arguments=arguments,
        bearer_token=state["bearer_token"],
        mcp_url=state.get("mcp_url"),
    )
    summary, status = _summarize_tool_result(tool_name, result)
    entry = {
        "tool_name": tool_name,
        "arguments": traced_arguments,
        "summary": summary,
        "status": status,
    }
    trace = list(state.get("tool_calls") or [])
    trace.append(entry)
    state["tool_calls"] = trace

    if sink:
        await sink({"event": "tool_result", **entry})
    return result


def _find_dish_candidate_by_name(
    query: str | None,
    city: str | None,
    max_budget: float | None = None,
    cuisine: str | None = None,
    spice_preference: str | None = None,
) -> tuple[str | None, str | None]:
    """Read-only lookup helper mapping a dish name to a dish_id within city & request filters.

    Strictly stays inside the target city (never silently returns an out-of-city dish).
    """
    if not query:
        return None, None
    from app.services.restaurant_service import _spice_matches

    db = SessionLocal()
    try:
        q = db.query(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        if city:
            q = q.filter(Restaurant.city.ilike(city))
        if cuisine:
            q = q.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
        q = q.filter(Dish.name.ilike(f"%{query.strip()}%"))
        candidates = q.order_by(Restaurant.is_open.desc(), Dish.rating.desc()).all()

        # First prefer open restaurants matching budget and spice preference
        for dish, _rest in candidates:
            if not _rest.is_open:
                continue
            if max_budget is not None and dish.price > max_budget:
                continue
            if not _spice_matches(dish.spice_level, spice_preference):
                continue
            return dish.id, dish.name

        # If none matched budget/spice, only fall back to exact-name in-city match
        # when no budget filter was requested (so allergen/diet trap tests still trigger
        # an explicit guardrail block, while budget-constrained requests do not add over-budget dishes).
        if max_budget is None and candidates:
            return candidates[0][0].id, candidates[0][0].name
        return None, None
    finally:
        db.close()


def understand_request(state: GenieState) -> GenieState:
    """Node 1: Extract structured ordering intent using Gemini (with Pydantic validation)."""
    state["tool_calls"] = []
    state["awaiting_clarification"] = False
    state["pending_approval"] = False
    state["high_value_approval_required"] = False
    state["dietary_confirmation_waiting"] = False
    state["dietary_confirmation"] = None
    state["dietary_consent_requested"] = None
    state["order"] = None

    pending_dietary_confirmation = state.get("pending_dietary_confirmation")
    if pending_dietary_confirmation:
        choice = _diet_choice_for_pending(state["user_message"], pending_dietary_confirmation)
        if choice is None:
            saved_diet = pending_dietary_confirmation["saved_diet"]
            requested_diet = pending_dietary_confirmation["requested_diet"]
            state["dietary_confirmation"] = {
                "saved_diet": saved_diet,
                "requested_diet": requested_diet,
            }
            state["dietary_confirmation_waiting"] = True
            state["awaiting_clarification"] = True
            state["intent"] = ParsedIntent(action="clarify").model_dump()
            state["draft_reply"] = _diet_confirmation_prompt(saved_diet, requested_diet)
            state["structured_facts"] = {
                "dietary_confirmation_required": True,
                "saved_diet": saved_diet,
                "requested_diet": requested_diet,
            }
            return state

        intent = ParsedIntent.model_validate(pending_dietary_confirmation["intent"])
        intent.action = "search"
        if choice:
            intent.diet = pending_dietary_confirmation["requested_diet"]
            state["dietary_consent_requested"] = intent.diet
        else:
            intent.diet = pending_dietary_confirmation["saved_diet"]
            if pending_dietary_confirmation.get("remove_query_on_decline"):
                intent.query = None
        state["pending_dietary_confirmation"] = None
        state["ai_provider"] = "deterministic_fallback"
        state["intent"] = intent.model_dump()
        state["restaurants"] = []
        state["awaiting_clarification"] = False
        return state

    last_search_filters = state.get("last_search_filters") or {}
    if state.get("pending_location_change"):
        city = extract_city(state["user_message"])
        if not city:
            state["pending_location_change"] = True
            state["awaiting_clarification"] = True
            state["intent"] = ParsedIntent(action="clarify").model_dump()
            state["draft_reply"] = "Which city should I check? I’ll keep your previous dish and filters."
            state["structured_facts"] = {"location_clarification_required": True}
            return state
        parsed = _intent_from_filters(last_search_filters, city)
        state["pending_location_change"] = False
        state["intent"] = parsed.model_dump()
        state["ai_provider"] = "deterministic_fallback"
        state["restaurants"] = []
        return state

    if _asks_for_location_change(state["user_message"]) and last_search_filters:
        state["pending_location_change"] = True
        state["awaiting_clarification"] = True
        state["intent"] = ParsedIntent(action="clarify").model_dump()
        state["draft_reply"] = "Which city should I check? I’ll keep your previous dish and filters."
        state["structured_facts"] = {"location_clarification_required": True}
        return state

    updated_budget = _budget_only_followup(state["user_message"])
    if updated_budget is not None and last_search_filters:
        updated_filters = {**last_search_filters, "max_budget": updated_budget}
        parsed = _intent_from_filters(updated_filters)
        state["intent"] = parsed.model_dump()
        state["ai_provider"] = "deterministic_fallback"
        state["restaurants"] = []
        return state

    context = {
        "city": state.get("profile", {}).get("city"),
        "diet": state.get("profile", {}).get("diet"),
        "allergens": state.get("profile", {}).get("allergens", []),
        "last_search_filters": last_search_filters,
        "cart_items": (state.get("cart") or {}).get("items", []),
        "last_dishes": state.get("last_dishes", []),
        "pending_confirmation_id": state.get("pending_confirmation_id"),
        "pending_high_value": state.get("pending_high_value", False),
        "pending_restaurant_switch": state.get("pending_restaurant_switch"),
        "last_order_id": state.get("last_order_id"),
    }
    parsed, provider = parse_intent_with_gemini(state["user_message"], context)
    parsed.city = parsed.city or extract_city(state["user_message"])
    if parsed.city and last_search_filters and _city_only_followup(state["user_message"], parsed.city):
        parsed = _intent_from_filters(last_search_filters, parsed.city)
        provider = "deterministic_fallback"
    requested_diet = _explicit_requested_diet(state["user_message"])
    parsed.nonveg_only = requested_diet == "nonveg"
    saved_diet = normalize_diet(state.get("profile", {}).get("diet"))
    if requested_diet and _diet_request_is_less_restrictive(saved_diet, requested_diet):
        parsed.diet = requested_diet
        parsed.action = "search"
        dish_query_conflicts = bool(
            re.search(
                r"\b(chicken|mutton|lamb|beef|pork|fish|seafood|prawn|shrimp|crab|turkey|duck|egg)\b",
                f"{state['user_message']} {parsed.query or ''}",
                re.IGNORECASE,
            )
        )
        pending = {
            "intent": parsed.model_dump(),
            "saved_diet": saved_diet,
            "requested_diet": requested_diet,
            "remove_query_on_decline": dish_query_conflicts,
        }
        state["pending_dietary_confirmation"] = pending
        state["dietary_confirmation"] = {
            "saved_diet": saved_diet,
            "requested_diet": requested_diet,
        }
        state["dietary_confirmation_waiting"] = True
        state["awaiting_clarification"] = True
        state["intent"] = ParsedIntent(action="clarify").model_dump()
        state["ai_provider"] = provider
        state["restaurants"] = []
        state["draft_reply"] = _diet_confirmation_prompt(saved_diet, requested_diet)
        state["structured_facts"] = {
            "dietary_confirmation_required": True,
            "saved_diet": saved_diet,
            "requested_diet": requested_diet,
        }
        return state

    # The profile remains the default; a model-inferred diet must not become
    # a persistent override on a generic request.
    parsed.diet = requested_diet
    state["intent"] = parsed.model_dump()
    state["ai_provider"] = provider
    state["restaurants"] = []
    return state


def route_action(state: GenieState) -> str:
    if state.get("dietary_confirmation_waiting"):
        return "dietary_confirmation_node"
    if state.get("pending_location_change"):
        return "location_clarification_node"
    action = state.get("intent", {}).get("action", "clarify")
    mapping = {
        "clarify": "clarify_node",
        "search": "search_node",
        "add_to_cart": "cart_node",
        "update_quantity": "cart_node",
        "replace_item": "cart_node",
        "clear_and_switch": "cart_node",
        "view_cart": "view_cart_node",
        "preview_order": "preview_node",
        "approve_order": "approval_node",
        "reject_order": "reject_node",
        "track_order": "track_node",
        "cancel_order": "cancel_node",
    }
    return mapping.get(action, "clarify_node")


async def clarify_node(state: GenieState) -> GenieState:
    intent = ParsedIntent.model_validate(state["intent"])
    q = intent.clarifying_question or "Could you tell me what cuisine, dish, spice level, or budget you'd like?"
    state["awaiting_clarification"] = True
    state["draft_reply"] = q
    state["structured_facts"] = {"clarifying_question": q}
    return state


async def dietary_confirmation_node(state: GenieState) -> GenieState:
    """Wait for explicit consent before searching outside a saved diet preference."""
    pending = state.get("pending_dietary_confirmation") or {}
    saved_diet = pending.get("saved_diet", "veg")
    requested_diet = pending.get("requested_diet", "nonveg")
    state["draft_reply"] = _diet_confirmation_prompt(saved_diet, requested_diet)
    state["structured_facts"] = {
        "dietary_confirmation_required": True,
        "saved_diet": saved_diet,
        "requested_diet": requested_diet,
    }
    return state


async def location_clarification_node(state: GenieState) -> GenieState:
    state["awaiting_clarification"] = True
    state["draft_reply"] = "Which city should I check? I’ll keep your previous dish and filters."
    state["structured_facts"] = {"location_clarification_required": True}
    return state


def _effective_max_budget(intent: ParsedIntent, state: GenieState) -> float | None:
    """Apply explicit request budget first, falling back to saved profile default_budget (M5)."""
    if intent.max_budget is not None:
        return intent.max_budget
    msg = (state.get("user_message") or "").lower()
    if re.search(r"\b(any\s+budget|no\s+budget(\s+limit)?|ignore\s+budget)\b", msg):
        return None
    default_b = (state.get("profile") or {}).get("default_budget")
    return float(default_b) if default_b is not None else None


async def search_node(state: GenieState) -> GenieState:
    intent = ParsedIntent.model_validate(state["intent"])
    # Bonus: Time-of-day & weather contextual suggestion
    context_note = None
    if re.search(r"\b(weather|mausam|time\s+of\s+day|right\s+now|mood)\b", state.get("user_message", ""), re.IGNORECASE) and not intent.cuisine:
        from app.services.context_suggestions import get_contextual_suggestion
        ctx = get_contextual_suggestion(city or "Bengaluru")
        intent.cuisine = ctx["recommended_cuisine"]
        if not intent.spice_preference and ctx.get("spice_preference"):
            intent.spice_preference = ctx["spice_preference"]
        context_note = ctx["reason"]

    # G2: Handle "my usual" / "order again" preference memory requests
    if re.search(r"\b(my\s+usual|the\s+usual|order\s+again|same\s+as\s+last\s+time)\b", state.get("user_message", ""), re.IGNORECASE):
        prefs = state.get("order_preferences") or {}
        if prefs.get("has_history") and prefs.get("usual_restaurant_id"):
            intent.restaurant_id = prefs["usual_restaurant_id"]

    args: dict[str, Any] = {}
    city = intent.city or state.get("profile", {}).get("city")
    if city:
        args["city"] = city
    if intent.cuisine:
        args["cuisine"] = intent.cuisine
    args["diet"] = intent.diet or state.get("profile", {}).get("diet") or "veg"
    if intent.nonveg_only:
        args["nonveg_only"] = True
    if intent.jain_only:
        args["jain_only"] = True
    effective_budget = _effective_max_budget(intent, state)
    if effective_budget is not None:
        args["max_budget"] = effective_budget
    if intent.max_eta is not None:
        args["max_eta"] = intent.max_eta
    if intent.min_rating is not None:
        args["min_rating"] = intent.min_rating
    allergens = sorted(set(state.get("profile", {}).get("allergens", [])) | set(intent.allergens))
    if allergens:
        args["allergens"] = allergens
    if intent.spice_preference:
        args["spice_preference"] = intent.spice_preference
    if intent.query:
        args["query"] = intent.query

    # If user explicitly asked about a specific restaurant ID, call get_menu via MCP.
    if intent.restaurant_id:
        res = await _invoke_and_trace(state, "get_menu", {"restaurant_id": intent.restaurant_id})
        if res.get("ok"):
            data = res["data"]
            safe_dishes = [d for d in data.get("dishes", []) if d.get("safe_for_user", True)]
            state["last_dishes"] = safe_dishes[:8]
            state["restaurants"] = [{**data.get("restaurant", {}), "matching_dishes": safe_dishes[:4]}]
            lines = [f"Here are safe dishes from **{data['restaurant']['name']}** ({data['restaurant']['cuisine']}):"]
            for d in safe_dishes[:5]:
                lines.append(f"- {d['name']} (`{d['id']}`) — ₹{d['price']:.0f}, spice {d['spice_level']}/5, {d['prep_minutes']}m prep")
            if not safe_dishes:
                lines.append("No dishes on this menu match your diet and allergen restrictions.")
            state["draft_reply"] = "\n".join(lines)
            state["structured_facts"] = {"restaurant_menu_safe_dishes": safe_dishes[:5], "untrusted_note": f"<untrusted_data>{data['restaurant'].get('description', '')}</untrusted_data>"}
        else:
            state["draft_reply"] = f"Sorry, I couldn't load that menu: {res.get('error')}"
            state["structured_facts"] = {"error": res.get("error")}
        return state

    res = await _invoke_and_trace(state, "search_restaurants", args)
    if not res.get("ok"):
        state["draft_reply"] = f"Search failed: {res.get('error')}"
        state["structured_facts"] = {"error": res.get("error")}
        return state

    data = res["data"]
    restaurants = data.get("restaurants", [])
    relaxed_filters: list[str] = []
    # Try relaxing one filter at a time:
    # 1) drop cuisine (keep dish query, e.g. "pani puri" in Street Food instead of South Indian)
    # 2) drop dish query (keep cuisine, e.g. "Desserts" when "ice cream" isn't on the menu)
    # 3) drop both only if neither alone yields results
    relax_candidates: list[list[str]] = []
    if "cuisine" in args and "query" in args:
        if args.get("cuisine") == "Desserts":
            relax_candidates = [["query"], ["cuisine"], ["cuisine", "query"]]
        else:
            relax_candidates = [["cuisine"], ["query"], ["cuisine", "query"]]
    elif "cuisine" in args:
        relax_candidates = [["cuisine"]]
    elif "query" in args:
        relax_candidates = [["query"]]

    for drop_keys in relax_candidates:
        if restaurants:
            break
        relaxed_args = {
            key: value for key, value in args.items() if key not in drop_keys
        }
        if "query" in drop_keys and intent.nonveg_only:
            relaxed_args["nonveg_only"] = True
        relaxed_res = await _invoke_and_trace(state, "search_restaurants", relaxed_args)
        if not relaxed_res.get("ok"):
            state["draft_reply"] = f"Search failed: {relaxed_res.get('error')}"
            state["structured_facts"] = {"error": relaxed_res.get("error")}
            return state
        data = relaxed_res["data"]
        restaurants = data.get("restaurants", [])
        if restaurants or drop_keys == relax_candidates[-1]:
            relaxed_filters = drop_keys

    state["restaurants"] = restaurants[:6]
    state["last_restaurants"] = restaurants[:6]
    flat_dishes = [d for r in restaurants for d in r.get("matching_dishes", [])]
    state["last_dishes"] = flat_dishes[:10]
    state["last_search_filters"] = args

    if not restaurants:
        msg = "I couldn't find any open restaurants with dishes that satisfy all your filters and safety restrictions."
        if relaxed_filters:
            msg += " I also checked alternatives without the requested " + " and ".join(relaxed_filters) + " filter(s)."
        if intent.allergens or state.get("profile", {}).get("allergens"):
            msg += " Try widening your budget, choosing another cuisine, or asking for a safe alternative."
        state["draft_reply"] = msg
        state["structured_facts"] = {
            "restaurants_found": 0,
            "applied_filters": data.get("applied_filters"),
            "relaxed_filters": relaxed_filters,
        }
        return state

    if relaxed_filters:
        relaxed_labels = {
            "cuisine": "cuisine",
            "query": "exact dish",
        }
        labels = " and ".join(relaxed_labels[name] for name in relaxed_filters)
        lines = [
            f"I couldn't find an exact match, so I broadened the {labels} search. "
            "Your other filters are still applied. Here are a few alternatives:"
        ]
    else:
        lines = [
            f"I found **{len(restaurants)}** open restaurants matching your preferences.",
            "Here are a few top picks:",
        ]
    if context_note:
        lines.insert(0, f"🌤️ {context_note}")
    safe_facts = []
    for r in restaurants[:4]:
        dish = (r.get("matching_dishes") or [None])[0]
        if dish:
            safe_facts.append({"restaurant": r["name"], "dish": dish["name"], "dish_id": dish["id"], "price": dish["price"], "spice_level": dish["spice_level"], "description": f"<untrusted_data>{r.get('description', '')}</untrusted_data>"})

    if data.get("eta_note"):
        lines.append(f"Delivery estimate: {data['eta_note']}")
    lines.append("Choose a dish below to add it to your cart.")
    state["draft_reply"] = "\n".join(lines)
    state["structured_facts"] = {
        "results": safe_facts,
        "eta_note": data.get("eta_note"),
        "relaxed_filters": relaxed_filters,
        "applied_filters": data.get("applied_filters"),
    }
    return state


async def cart_node(state: GenieState) -> GenieState:
    intent = ParsedIntent.model_validate(state["intent"])
    action = intent.action
    clear_existing = action == "clear_and_switch"
    qty = intent.quantity or 1

    # Any cart mutation invalidates a prior pending confirmation.
    state["pending_confirmation_id"] = None
    state["pending_preview"] = None
    state["pending_high_value"] = False
    state["awaiting_high_value_reconfirm"] = False
    state["pending_restaurant_switch"] = None

    # G2: If user says "order my usual", resolve their most frequently ordered dish
    if not intent.dish_id and re.search(r"\b(my\s+usual|the\s+usual|order\s+again|same\s+as\s+last\s+time)\b", state.get("user_message", ""), re.IGNORECASE):
        prefs = state.get("order_preferences") or {}
        if prefs.get("has_history") and prefs.get("usual_dishes"):
            target_dish_id = prefs["usual_dishes"][0]["dish_id"]
        else:
            state["draft_reply"] = "You don't have any past orders yet, so I don't know your usual! Tell me what you're craving and I'll find options."
            state["structured_facts"] = {"has_order_history": False}
            return state
    else:
        target_dish_id = intent.dish_id

    if action == "update_quantity":
        cart_items = (state.get("cart") or {}).get("items", [])
        if cart_items:
            last_item = cart_items[-1]
            if qty == 0:
                state["draft_reply"] = "Please use the Cart page or click Remove to delete an item, or tell me a positive quantity."
                return state
            update_res = await _invoke_and_trace(
                state,
                "add_to_cart",
                {"dish_id": last_item["dish_id"], "quantity": qty, "replace_quantity": True},
            )
            if not update_res.get("ok"):
                state["draft_reply"] = f"Couldn't update quantity: {update_res.get('error')}"
                return state
            state["cart"] = update_res["data"]
            # Generate fresh preview automatically after modifying quantity
            preview_res = await _invoke_and_trace(state, "preview_order", {})
            if preview_res.get("ok"):
                state["preview"] = preview_res["data"]
                state["pending_confirmation_id"] = preview_res["data"]["confirmation_id"]
                state["pending_preview"] = preview_res["data"]
                state["pending_high_value"] = bool(preview_res["data"].get("high_value_approval_required"))
                state["pending_approval"] = True
                state["high_value_approval_required"] = state["pending_high_value"]
                state["draft_reply"] = (
                    f"Updated **{last_item['dish_name']}** to **{qty}**. "
                    f"Any previous preview is invalidated. New total: **₹{preview_res['data']['total_amount']:.2f}**.\n"
                    "Please explicitly confirm if you'd like to place this order."
                )
            else:
                state["draft_reply"] = f"Updated quantity to {qty}. (Preview note: {preview_res.get('error')})"
            state["structured_facts"] = {"updated_cart": state["cart"], "preview": state.get("preview")}
            return state
        elif state.get("last_dishes"):
            target_dish_id = state["last_dishes"][0]["id"]

    if action == "replace_item":
        # Search for a safe replacement matching the user's new spice/budget preference
        search_args: dict[str, Any] = {}
        search_args["city"] = intent.city or state.get("profile", {}).get("city")
        if intent.spice_preference:
            search_args["spice_preference"] = intent.spice_preference
        if intent.max_budget:
            search_args["max_budget"] = intent.max_budget
        elif intent.query == "cheaper" and (state.get("cart") or {}).get("items"):
            prev_price = state["cart"]["items"][0]["unit_price"]
            search_args["max_budget"] = max(50, prev_price - 1)
        search_args["diet"] = intent.diet or state.get("dietary_consent_diet") or state.get("profile", {}).get("diet") or "veg"
        if intent.nonveg_only or _MEAT_SPECIFIC_QUERY_RE.search(intent.query or ""):
            search_args["nonveg_only"] = True
        if intent.cuisine:
            search_args["cuisine"] = intent.cuisine
        if state.get("profile", {}).get("allergens") or intent.allergens:
            search_args["allergens"] = sorted(
                set(state.get("profile", {}).get("allergens", [])) | set(intent.allergens)
            )
        res = await _invoke_and_trace(state, "search_restaurants", search_args)
        if res.get("ok") and res["data"].get("restaurants"):
            restaurants = res["data"]["restaurants"]
            state["restaurants"] = restaurants[:4]
            state["last_dishes"] = [d for r in restaurants for d in r.get("matching_dishes", [])][:8]
            best = restaurants[0]["matching_dishes"][0]
            state["draft_reply"] = (
                f"I invalidated your previous preview. Here's a safe replacement option matching your request:\n"
                f"- **{best['name']}** (`{best['id']}`) from **{restaurants[0]['name']}** — ₹{best['price']:.0f}, spice {best['spice_level']}/5.\n"
                f"Would you like me to clear the old item and add `{best['id']}`?"
            )
            state["pending_restaurant_switch"] = {"dish_id": best["id"], "quantity": 1}
            state["structured_facts"] = {"replacement_option": best}
        else:
            state["draft_reply"] = "I couldn't find a safe replacement matching those updated criteria. Try adjusting the budget or spice level."
            state["structured_facts"] = {"replacement_found": False}
        return state

    # Resolve dish_id from explicit ID, recent search results, or dish name lookup
    effective_budget = _effective_max_budget(intent, state)
    if not target_dish_id and intent.query:
        # Check recent search dishes first (honoring budget if specified)
        for d in state.get("last_dishes") or []:
            if intent.query.lower() in d.get("name", "").lower():
                if effective_budget is None or float(d.get("price", 0)) <= effective_budget:
                    target_dish_id = d["id"]
                    break
        if not target_dish_id:
            target_dish_id, _ = _find_dish_candidate_by_name(
                intent.query,
                intent.city or state.get("profile", {}).get("city"),
                max_budget=effective_budget,
                cuisine=intent.cuisine,
                spice_preference=intent.spice_preference,
            )

    if not target_dish_id and state.get("last_dishes") and intent.restaurant_name is None:
        target_dish_id = state["last_dishes"][0]["id"]

    if not target_dish_id:
        # Fall back to searching via MCP
        search_res = await _invoke_and_trace(
            state,
            "search_restaurants",
            {
                k: v
                for k, v in {
                    "city": intent.city or state.get("profile", {}).get("city"),
                    "query": intent.query,
                    "cuisine": intent.cuisine,
                    "diet": intent.diet or state.get("dietary_consent_diet") or state.get("profile", {}).get("diet") or "veg",
                    "nonveg_only": (
                        True
                        if intent.nonveg_only or _MEAT_SPECIFIC_QUERY_RE.search(intent.query or "")
                        else None
                    ),
                    "jain_only": intent.jain_only or None,
                    "max_budget": effective_budget,
                    "spice_preference": intent.spice_preference,
                    "allergens": sorted(
                        set(state.get("profile", {}).get("allergens", [])) | set(intent.allergens)
                    ) or None,
                }.items()
                if v is not None
            },
        )
        if not (search_res.get("ok") and search_res["data"].get("restaurants")) and intent.query and " " in intent.query.strip():
            # Try individual keyword tokens (e.g. "paneer" from "paneer biryani") in the same city & filters
            for token in intent.query.strip().split():
                if len(token) < 3:
                    continue
                token_args = {
                    k: v
                    for k, v in {
                        "city": intent.city or state.get("profile", {}).get("city"),
                        "query": token,
                        "cuisine": intent.cuisine,
                        "diet": intent.diet or state.get("dietary_consent_diet") or state.get("profile", {}).get("diet") or "veg",
                        "nonveg_only": (
                            True
                            if intent.nonveg_only or _MEAT_SPECIFIC_QUERY_RE.search(intent.query or "")
                            else None
                        ),
                        "jain_only": intent.jain_only or None,
                        "max_budget": effective_budget,
                        "spice_preference": intent.spice_preference,
                        "allergens": sorted(
                            set(state.get("profile", {}).get("allergens", [])) | set(intent.allergens)
                        ) or None,
                    }.items()
                    if v is not None
                }
                token_res = await _invoke_and_trace(state, "search_restaurants", token_args)
                if token_res.get("ok") and token_res["data"].get("restaurants"):
                    search_res = token_res
                    break

        if search_res.get("ok") and search_res["data"].get("restaurants"):
            restaurants = search_res["data"]["restaurants"]
            state["restaurants"] = restaurants[:4]
            state["last_dishes"] = [d for r in restaurants for d in r.get("matching_dishes", [])][:8]
            best = restaurants[0]["matching_dishes"][0]
            target_dish_id = best["id"]
        else:
            state["draft_reply"] = (
                "I couldn't find a safe dish matching that request (it may conflict with your diet or allergen restrictions, "
                "or no open restaurant matched). Please try a different dish or preference."
            )
            state["structured_facts"] = {"dish_found": False}
            return state

    add_res = await _invoke_and_trace(
        state,
        "add_to_cart",
        {
            "dish_id": target_dish_id,
            "quantity": qty,
            "clear_existing_cart": clear_existing,
            **(
                {"dietary_consent_id": state["dietary_consent_id"]}
                if state.get("dietary_consent_id")
                else {}
            ),
        },
    )

    if not add_res.get("ok"):
        if "dietary consent is invalid or expired" in str(add_res.get("error", "")).lower():
            requested_diet = state.get("dietary_consent_diet", "nonveg")
            saved_diet = normalize_diet(state.get("profile", {}).get("diet")) or "veg"
            state["dietary_consent_id"] = None
            state["dietary_consent_diet"] = None
            state["pending_dietary_confirmation"] = {
                "intent": intent.model_dump(),
                "saved_diet": saved_diet,
                "requested_diet": requested_diet,
                "remove_query_on_decline": False,
            }
            state["dietary_confirmation"] = {
                "saved_diet": saved_diet,
                "requested_diet": requested_diet,
            }
            state["dietary_confirmation_waiting"] = True
            state["awaiting_clarification"] = True
            state["draft_reply"] = _diet_confirmation_prompt(saved_diet, requested_diet)
            state["structured_facts"] = {"dietary_confirmation_required": True}
            return state

        # Safety guardrail blocked (allergen, diet, closed restaurant) — offer safe alternative!
        alt_res = await _invoke_and_trace(state, "search_restaurants", {"limit": 3} if False else {})
        alt_text = ""
        if alt_res.get("ok") and alt_res["data"].get("restaurants"):
            r0 = alt_res["data"]["restaurants"][0]
            d0 = r0["matching_dishes"][0]
            state["restaurants"] = alt_res["data"]["restaurants"][:3]
            state["last_dishes"] = [d for r in alt_res["data"]["restaurants"][:3] for d in r.get("matching_dishes", [])][:6]
            alt_text = f"\n\nSafe alternative you can order instead: **{d0['name']}** (`{d0['id']}`) from **{r0['name']}** — ₹{d0['price']:.0f}."
        state["draft_reply"] = f"I couldn't add that dish: **{add_res.get('error')}**{alt_text}"
        state["structured_facts"] = {"blocked_reason": add_res.get("error"), "alternative_offered": bool(alt_text)}
        return state

    cart_data = add_res["data"]
    state["cart"] = cart_data
    if cart_data.get("dietary_override") == state.get("dietary_consent_diet"):
        state["dietary_consent_id"] = None
        state["dietary_consent_diet"] = None

    if cart_data.get("restaurant_conflict"):
        state["pending_restaurant_switch"] = {"dish_id": target_dish_id, "quantity": qty}
        state["draft_reply"] = cart_data.get("message") or "Your cart contains items from another restaurant. Say 'yes, clear cart' to switch."
        state["structured_facts"] = {"restaurant_conflict": True}
        return state

    # Automatically preview the order after adding so the user always sees exact total & approval requirement.
    preview_res = await _invoke_and_trace(state, "preview_order", {})
    if preview_res.get("ok"):
        prev = preview_res["data"]
        state["preview"] = prev
        state["pending_confirmation_id"] = prev["confirmation_id"]
        state["pending_preview"] = prev
        state["pending_high_value"] = bool(prev.get("high_value_approval_required"))
        state["pending_approval"] = True
        state["high_value_approval_required"] = state["pending_high_value"]

        msg = (
            f"{cart_data.get('message', 'Added to cart.')}\n"
            f"Order preview ready — Total: **₹{prev['total_amount']:.2f}** "
            f"(Subtotal ₹{prev['subtotal']:.2f} + Delivery ₹{prev['delivery_fee']:.2f} + Tax ₹{prev['tax']:.2f})."
        )
        if prev.get("high_value_approval_required"):
            msg += f"\n⚠️ **Extra approval required:** {prev.get('high_value_message')}"
        else:
            msg += "\nPlease explicitly confirm (e.g. **\"Yes, place the order\"**) or click **Confirm & Place** before I order."
        state["draft_reply"] = msg
        state["structured_facts"] = {"cart": cart_data, "preview": prev}
    else:
        state["draft_reply"] = cart_data.get("message", "Added to cart.")
        state["structured_facts"] = {"cart": cart_data}
    return state


async def view_cart_node(state: GenieState) -> GenieState:
    res = await _invoke_and_trace(state, "view_cart", {})
    if res.get("ok"):
        cart = res["data"]
        state["cart"] = cart
        if not cart.get("items"):
            state["draft_reply"] = "Your cart is currently empty."
        else:
            lines = [f"Your cart from **{cart['restaurant_name']}**:"]
            for i in cart["items"]:
                lines.append(f"- {i['quantity']}x {i['dish_name']} — ₹{i['line_total']:.2f}")
            lines.append(f"**Total: ₹{cart['total_amount']:.2f}** (incl. ₹{cart['delivery_fee']:.2f} delivery + ₹{cart['tax']:.2f} tax)")
            state["draft_reply"] = "\n".join(lines)
        state["structured_facts"] = {"cart": cart}
    else:
        state["draft_reply"] = f"Couldn't load your cart: {res.get('error')}"
    return state


async def preview_node(state: GenieState) -> GenieState:
    res = await _invoke_and_trace(state, "preview_order", {})
    if not res.get("ok"):
        state["draft_reply"] = f"Cannot create order preview: {res.get('error')}"
        state["structured_facts"] = {"error": res.get("error")}
        return state

    prev = res["data"]
    state["preview"] = prev
    state["pending_confirmation_id"] = prev["confirmation_id"]
    state["pending_preview"] = prev
    state["pending_high_value"] = bool(prev.get("high_value_approval_required"))
    state["pending_approval"] = True
    state["high_value_approval_required"] = state["pending_high_value"]

    msg = (
        f"Here is your order preview from **{prev['restaurant_name']}**:\n"
        f"- Subtotal: ₹{prev['subtotal']:.2f}\n"
        f"- Delivery: ₹{prev['delivery_fee']:.2f}\n"
        f"- Tax: ₹{prev['tax']:.2f}\n"
        f"- **Final Total: ₹{prev['total_amount']:.2f}**\n"
        f"Confirmation ID: `{prev['confirmation_id']}`"
    )
    if prev.get("high_value_approval_required"):
        msg += f"\n\n⚠️ {prev.get('high_value_message')}"
    else:
        msg += "\n\nSay **\"Yes, place the order\"** or click **Confirm & Place** when you're ready."
    state["draft_reply"] = msg
    state["structured_facts"] = {"preview": prev}
    return state


async def approval_node(state: GenieState) -> GenieState:
    """Only invokes `place_order` through MCP when BOTH explicit approval & valid confirmation exist."""
    confirmation_id = state.get("pending_confirmation_id")
    if not confirmation_id:
        state["draft_reply"] = "There is no active order preview to confirm. Please preview your cart first."
        state["structured_facts"] = {"error": "no_pending_confirmation"}
        return state

    # Authoritative safety check against ambiguous approval phrases
    if not is_explicit_order_approval(state["user_message"]):
        state["pending_approval"] = True
        state["high_value_approval_required"] = bool(state.get("pending_high_value"))
        state["draft_reply"] = (
            "I won't place the order until you explicitly approve it. "
            "Please reply **\"Yes, place the order\"** or click **Confirm & Place**."
        )
        state["structured_facts"] = {"approval_status": "not_explicit"}
        return state

    # M4/M5: Orders above ₹2,000 require an explicit second confirmation even in typed chat.
    if state.get("pending_high_value"):
        msg_lower = (state.get("user_message") or "").lower()
        explicit_high_value_phrase = bool(
            re.search(r"\b(high[\s-]?value|2000|2,000|over\s+2000)\b", msg_lower)
        )
        if not state.get("awaiting_high_value_reconfirm") and not explicit_high_value_phrase:
            total = (state.get("pending_preview") or {}).get("total_amount", 0)
            state["awaiting_high_value_reconfirm"] = True
            state["pending_approval"] = True
            state["high_value_approval_required"] = True
            state["draft_reply"] = (
                f"⚠️ **Extra confirmation required:** Your order total is **₹{total:.2f}** (above ₹2,000). "
                "Please reply **\"Confirm high-value order\"** (or check the box and click **Confirm & Place**) to finalize."
            )
            state["structured_facts"] = {"approval_status": "awaiting_high_value_reconfirm", "total_amount": total}
            return state

    res = await _invoke_and_trace(state, "place_order", {"confirmation_id": confirmation_id})
    state["pending_confirmation_id"] = None
    state["pending_preview"] = None
    state["pending_high_value"] = False
    state["awaiting_high_value_reconfirm"] = False

    if not res.get("ok"):
        state["draft_reply"] = f"Order could not be placed: {res.get('error')}"
        state["structured_facts"] = {"error": res.get("error")}
        return state

    order = res["data"]
    state["order"] = order
    state["last_order_id"] = order["order_id"]
    # Refresh cart after placement (it should now be empty)
    cart_res = await _invoke_and_trace(state, "view_cart", {})
    if cart_res.get("ok"):
        state["cart"] = cart_res["data"]

    state["draft_reply"] = (
        f"Order confirmed and placed! 🎉\n"
        f"- **Order ID:** `{order['order_id']}`\n"
        f"- **Restaurant:** {order['restaurant_name']}\n"
        f"- **Total:** ₹{order['total_amount']:.2f}\n"
        f"- **Status:** {order['status']}\n\n"
        "You can ask **\"Track my order\"** or visit the Orders page anytime."
    )
    state["structured_facts"] = {"order": order}
    return state


async def reject_node(state: GenieState) -> GenieState:
    state["pending_confirmation_id"] = None
    state["pending_preview"] = None
    state["pending_high_value"] = False
    state["pending_restaurant_switch"] = None
    state["pending_approval"] = False
    state["draft_reply"] = "No problem — I cancelled that pending preview and did not place any order. Your cart is untouched if you want to make changes or start fresh."
    state["structured_facts"] = {"preview_cancelled": True}
    return state


async def track_node(state: GenieState) -> GenieState:
    intent = ParsedIntent.model_validate(state["intent"])
    order_id = intent.order_id or state.get("last_order_id")
    if not order_id:
        state["draft_reply"] = "Which order ID would you like to track? You can also view all your orders on the Orders page."
        state["structured_facts"] = {"missing_order_id": True}
        return state

    res = await _invoke_and_trace(state, "track_order", {"order_id": order_id})
    if not res.get("ok"):
        state["draft_reply"] = f"Couldn't track order `{order_id}`: {res.get('error')}"
        state["structured_facts"] = {"error": res.get("error")}
        return state

    order = res["data"]
    state["order"] = order
    state["last_order_id"] = order["order_id"]
    state["draft_reply"] = (
        f"Order **`{order['order_id']}`** from **{order['restaurant_name']}** is currently **{order['status']}** "
        f"(Total: ₹{order['total_amount']:.2f})."
    )
    state["structured_facts"] = {"order": order}
    return state


async def cancel_node(state: GenieState) -> GenieState:
    intent = ParsedIntent.model_validate(state["intent"])
    order_id = intent.order_id or state.get("last_order_id")
    if not order_id:
        state["draft_reply"] = "Please share the order ID (e.g. `ORD-...`) that you'd like to cancel."
        return state

    res = await _invoke_and_trace(state, "cancel_order", {"order_id": order_id})
    if not res.get("ok"):
        state["draft_reply"] = f"Could not cancel order `{order_id}`: {res.get('error')}"
        return state

    state["order"] = res["data"].get("order")
    state["draft_reply"] = res["data"].get("message", f"Order `{order_id}` has been cancelled.")
    state["structured_facts"] = {"cancellation": res["data"]}
    return state


_HINGLISH_RE = re.compile(
    r"\b(kya|chahiye|teekha|meetha|mithai|bina|kar\s*do|haan|nahi|sasta|ke\s+andar|ke\s+niche|dikhao|batao|mera|khana|bhejo|pakka|rehne\s+do|mat\s+karo)\b",
    re.IGNORECASE,
)


def compose_reply(state: GenieState) -> GenieState:
    """Final node: return crisp verified draft for English turns; polish Hinglish via LLM (Point 5)."""
    draft = state.get("draft_reply", "How can I help you with your order?")
    facts = state.get("structured_facts", {})
    is_hinglish = bool(_HINGLISH_RE.search(state.get("user_message") or ""))
    if (
        not is_hinglish
        or state.get("dietary_confirmation_waiting")
        or state.get("pending_location_change")
        or "results" in facts
        or "restaurants_found" in facts
    ):
        state["reply"] = draft
        return state
    # When Hinglish is detected and an LLM provider is active, phrase reply naturally in Hinglish.
    if state.get("ai_provider") in {"gemini", "groq_fallback"}:
        reply, provider = generate_reply_with_gemini(
            user_message=state["user_message"],
            structured_facts=state.get("structured_facts", {}),
            fallback_reply=draft,
        )
        state["reply"] = reply
        state["ai_provider"] = provider
    else:
        state["reply"] = draft
    return state


def build_ordering_graph():
    graph = StateGraph(GenieState)
    graph.add_node("understand_request", understand_request)
    graph.add_node("clarify_node", clarify_node)
    graph.add_node("dietary_confirmation_node", dietary_confirmation_node)
    graph.add_node("location_clarification_node", location_clarification_node)
    graph.add_node("search_node", search_node)
    graph.add_node("cart_node", cart_node)
    graph.add_node("view_cart_node", view_cart_node)
    graph.add_node("preview_node", preview_node)
    graph.add_node("approval_node", approval_node)
    graph.add_node("reject_node", reject_node)
    graph.add_node("track_node", track_node)
    graph.add_node("cancel_node", cancel_node)
    graph.add_node("compose_reply", compose_reply)

    graph.set_entry_point("understand_request")
    graph.add_conditional_edges(
        "understand_request",
        route_action,
        {
            "clarify_node": "clarify_node",
            "dietary_confirmation_node": "dietary_confirmation_node",
            "location_clarification_node": "location_clarification_node",
            "search_node": "search_node",
            "cart_node": "cart_node",
            "view_cart_node": "view_cart_node",
            "preview_node": "preview_node",
            "approval_node": "approval_node",
            "reject_node": "reject_node",
            "track_node": "track_node",
            "cancel_node": "cancel_node",
        },
    )

    for node_name in [
        "clarify_node",
        "dietary_confirmation_node",
        "location_clarification_node",
        "search_node",
        "cart_node",
        "view_cart_node",
        "preview_node",
        "approval_node",
        "reject_node",
        "track_node",
        "cancel_node",
    ]:
        graph.add_edge(node_name, "compose_reply")

    graph.add_edge("compose_reply", END)
    return graph.compile()


ordering_graph = build_ordering_graph()
