import asyncio

from app.ai.gemini_client import (
    ParsedIntent,
    deterministic_intent_fallback,
    is_explicit_order_approval,
)
from app.workflows import ordering_graph as ordering_workflow


def test_non_vegetarian_request_is_not_parsed_as_vegetarian():
    parsed = deterministic_intent_fallback(
        "Show non vegetarian food under 250",
        {"diet": "veg"},
    )

    assert parsed.diet == "nonveg"


def test_high_value_confirmation_phrases_are_explicit_approvals():
    assert is_explicit_order_approval("Confirm high-value order")
    assert is_explicit_order_approval(
        "Confirm high-value order — yes, place the order"
    )
    parsed = deterministic_intent_fallback(
        "Confirm high-value order",
        {"pending_confirmation_id": "CNF-TEST", "pending_high_value": True},
    )
    assert parsed.action == "approve_order"
    assert parsed.high_value_reconfirm is True


def test_city_and_dish_are_not_misclassified_as_cuisine():
    city_intent = deterministic_intent_fallback("Hyderabad", {})
    dish_intent = deterministic_intent_fallback(
        "Suggest chicken biryani under 250",
        {},
    )

    assert city_intent.city == "Hyderabad"
    assert dish_intent.query == "chicken biryani"
    assert dish_intent.cuisine is None


def test_vegetarian_request_with_meat_exclusion_does_not_trigger_conflict():
    assert ordering_workflow._explicit_requested_diet(
        "Suggest vegetarian food without chicken"
    ) == "veg"


def test_saved_vegetarian_preference_requires_explicit_nonveg_consent(monkeypatch):
    monkeypatch.setattr(
        ordering_workflow,
        "parse_intent_with_gemini",
        lambda *_: (
            ParsedIntent(action="add_to_cart", query="chicken biryani", max_budget=250),
            "deterministic_fallback",
        ),
    )
    state = {
        "user_message": "Order chicken biryani under 250",
        "profile": {"diet": "veg", "allergens": []},
    }

    result = ordering_workflow.understand_request(state)

    assert result["dietary_confirmation_waiting"] is True
    assert result["pending_dietary_confirmation"]["requested_diet"] == "nonveg"
    assert result["intent"]["action"] == "clarify"


def test_dietary_confirmation_yes_and_no_keep_original_budget():
    pending = {
        "intent": ParsedIntent(
            action="add_to_cart",
            query="chicken biryani",
            diet="nonveg",
            max_budget=250,
        ).model_dump(),
        "saved_diet": "veg",
        "requested_diet": "nonveg",
        "remove_query_on_decline": True,
    }

    accepted = ordering_workflow.understand_request(
        {
            "user_message": "Yes, continue",
            "profile": {"diet": "veg", "allergens": []},
            "pending_dietary_confirmation": pending,
        }
    )
    declined = ordering_workflow.understand_request(
        {
            "user_message": "No, keep vegetarian",
            "profile": {"diet": "veg", "allergens": []},
            "pending_dietary_confirmation": pending,
        }
    )

    assert accepted["intent"]["action"] == "search"
    assert accepted["intent"]["diet"] == "nonveg"
    assert accepted["intent"]["max_budget"] == 250
    assert accepted.get("pending_dietary_confirmation") is None

    assert declined["intent"]["action"] == "search"
    assert declined["intent"]["diet"] == "veg"
    assert declined["intent"]["query"] is None
    assert declined["intent"]["max_budget"] == 250
    assert declined.get("pending_dietary_confirmation") is None
    assert declined["profile"]["diet"] == "veg"


def test_generic_search_returns_to_profile_diet_after_one_time_consent(monkeypatch):
    calls = []

    async def fake_search(_state, _tool_name, arguments):
        calls.append(arguments)
        return {
            "ok": True,
            "data": {"restaurants": [], "applied_filters": arguments},
        }

    monkeypatch.setattr(
        ordering_workflow,
        "parse_intent_with_gemini",
        lambda *_: (
            ParsedIntent(
                action="search",
                diet="nonveg",
                nonveg_only=True,
                max_budget=200,
                spice_preference="spicy",
            ),
            "gemini",
        ),
    )
    monkeypatch.setattr(ordering_workflow, "_invoke_and_trace", fake_search)

    result = asyncio.run(
        ordering_workflow.ordering_graph.ainvoke(
            {
                "user_message": "Suggest spicy lunch under ₹200",
                "profile": {"city": "Bengaluru", "diet": "veg", "allergens": []},
                "dietary_consent_id": "previous-one-time-consent",
                "dietary_consent_diet": "nonveg",
                "last_search_filters": {
                    "city": "Bengaluru",
                    "query": "chicken biryani",
                    "diet": "nonveg",
                    "max_budget": 250,
                },
                "tool_calls": [],
            }
        )
    )

    assert result["dietary_confirmation_waiting"] is False
    assert calls[0]["diet"] == "veg"
    assert "nonveg_only" not in calls[0]
    assert calls[0]["max_budget"] == 200
    assert calls[0]["spice_preference"] == "spicy"


def test_budget_followup_updates_only_budget_and_preserves_previous_filters():
    assert ordering_workflow._budget_only_followup("under ₹ 300") == 300
    assert ordering_workflow._budget_only_followup("up to Rs. 1,200") == 1200

    previous_filters = {
        "city": "Bengaluru",
        "diet": "veg",
        "nonveg_only": False,
        "max_budget": 200,
        "spice_preference": "spicy",
        "allergens": ["peanut"],
    }

    result = ordering_workflow.understand_request(
        {
            "user_message": "under 300",
            "profile": {"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"]},
            "last_search_filters": previous_filters,
        }
    )

    intent = ParsedIntent.model_validate(result["intent"])
    assert intent.action == "search"
    assert intent.city == "Bengaluru"
    assert intent.diet == "veg"
    assert intent.max_budget == 300
    assert intent.spice_preference == "spicy"
    assert intent.allergens == ["peanut"]
    assert intent.nonveg_only is False


def test_location_clarification_preserves_previous_search_filters():
    filters = {
        "city": "Bengaluru",
        "query": "chicken biryani",
        "diet": "nonveg",
        "max_budget": 300,
        "spice_preference": "spicy",
        "allergens": ["peanut"],
    }
    pending = ordering_workflow.understand_request(
        {
            "user_message": "Check in another location",
            "profile": {"city": "Bengaluru", "diet": "veg", "allergens": []},
            "last_search_filters": filters,
        }
    )

    assert pending["pending_location_change"] is True
    assert pending["last_search_filters"] == filters

    resumed = ordering_workflow.understand_request(
        {
            "user_message": "Hyderabad",
            "profile": {"city": "Bengaluru", "diet": "veg", "allergens": []},
            "last_search_filters": filters,
            "pending_location_change": True,
        }
    )

    assert resumed["pending_location_change"] is False
    assert resumed["intent"]["city"] == "Hyderabad"
    assert resumed["intent"]["query"] == "chicken biryani"
    assert resumed["intent"]["diet"] == "nonveg"
    assert resumed["intent"]["max_budget"] == 300
    assert resumed["intent"]["spice_preference"] == "spicy"
    assert resumed["intent"]["allergens"] == ["peanut"]


def test_ambiguous_dietary_confirmation_does_not_run_search():
    pending = {
        "intent": ParsedIntent(action="search", query="chicken biryani").model_dump(),
        "saved_diet": "veg",
        "requested_diet": "nonveg",
    }

    result = ordering_workflow.understand_request(
        {
            "user_message": "Maybe",
            "profile": {"diet": "veg", "allergens": []},
            "pending_dietary_confirmation": pending,
        }
    )

    assert result["dietary_confirmation_waiting"] is True
    assert result["pending_dietary_confirmation"] == pending
    assert result["intent"]["action"] == "clarify"


def test_search_relaxes_cuisine_only_when_exact_search_has_no_results(monkeypatch):
    calls = []

    async def fake_invoke(_state, _tool_name, arguments):
        calls.append(arguments)
        if "cuisine" in arguments:
            return {"ok": True, "data": {"restaurants": [], "applied_filters": arguments}}
        return {
            "ok": True,
            "data": {
                "restaurants": [
                    {
                        "id": "R001",
                        "name": "Alternative Kitchen",
                        "cuisine": "North Indian",
                        "rating": 4.5,
                        "matching_dishes": [
                            {
                                "id": "D0001",
                                "name": "Spicy Veg Dish",
                                "price": 180,
                                "spice_level": 4,
                                "prep_minutes": 15,
                                "estimated_eta_minutes": None,
                            }
                        ],
                    }
                ],
                "applied_filters": arguments,
            },
        }

    monkeypatch.setattr(ordering_workflow, "_invoke_and_trace", fake_invoke)
    state = {
        "intent": ParsedIntent(
            action="search",
            cuisine="South Indian",
            diet="veg",
            max_budget=200,
            max_eta=35,
            min_rating=4.0,
            spice_preference="spicy",
            allergens=["peanut"],
            query="pani puri",
        ).model_dump(),
        "profile": {"diet": "veg", "allergens": []},
        "tool_calls": [],
    }

    result = asyncio.run(ordering_workflow.search_node(state))

    assert calls[0]["cuisine"] == "South Indian"
    assert "cuisine" not in calls[1]
    assert calls[1]["diet"] == "veg"
    assert calls[1]["max_budget"] == 200
    assert calls[1]["max_eta"] == 35
    assert calls[1]["min_rating"] == 4.0
    assert calls[1]["spice_preference"] == "spicy"
    assert calls[1]["allergens"] == ["peanut"]
    assert calls[1]["query"] == "pani puri"
    assert "broadened the cuisine search" in result["draft_reply"]


def test_search_args_include_requested_city(monkeypatch):
    calls = []

    async def fake_invoke(_state, _tool_name, arguments):
        calls.append(arguments)
        return {"ok": True, "data": {"restaurants": [], "applied_filters": arguments}}

    monkeypatch.setattr(ordering_workflow, "_invoke_and_trace", fake_invoke)
    state = {
        "intent": ParsedIntent(
            action="search",
            city="Hyderabad",
            query="chicken biryani",
            diet="nonveg",
            max_budget=300,
        ).model_dump(),
        "profile": {"city": "Bengaluru", "diet": "veg", "allergens": []},
        "tool_calls": [],
    }

    asyncio.run(ordering_workflow.search_node(state))

    assert calls[0]["city"] == "Hyderabad"
    assert calls[0]["diet"] == "nonveg"
    assert calls[0]["max_budget"] == 300


def test_customer_flow_confirms_diet_then_changes_city_without_losing_filters(monkeypatch, db_session):
    from app.models.user import User, UserProfile
    from app.services.restaurant_service import search_restaurants_service

    user = User(id=998, email="journey@test.local", password_hash="x", is_eval=True)
    user.profile = UserProfile(
        user_id=998,
        name="Journey Test",
        city="Bengaluru",
        diet="veg",
        allergens=[],
    )
    tool_arguments = []

    async def search_tool(_state, tool_name, arguments):
        assert tool_name == "search_restaurants"
        tool_arguments.append(arguments)
        result = search_restaurants_service(db_session, user, **arguments)
        return {"ok": True, "data": result.model_dump(mode="json")}

    monkeypatch.setattr(ordering_workflow, "_invoke_and_trace", search_tool)
    first = asyncio.run(
        ordering_workflow.ordering_graph.ainvoke(
            {
                "user_message": "I'm vegetarian. Suggest chicken biryani under ₹250.",
                "profile": {
                    "user_id": user.id,
                    "city": "Bengaluru",
                    "diet": "veg",
                    "allergens": [],
                },
                "last_search_filters": {},
                "tool_calls": [],
            }
        )
    )

    assert first["dietary_confirmation_waiting"] is True
    assert first["tool_calls"] == []
    assert "saved preference is vegetarian" in first["reply"]

    accepted = asyncio.run(
        ordering_workflow.ordering_graph.ainvoke(
            {**first, "user_message": "yes"}
        )
    )

    assert accepted["dietary_consent_requested"] == "nonveg"
    assert tool_arguments[0]["city"] == "Bengaluru"
    assert tool_arguments[0]["diet"] == "nonveg"
    assert tool_arguments[0]["query"] == "chicken biryani"
    assert tool_arguments[0]["nonveg_only"] is True
    assert tool_arguments[0]["max_budget"] == 250
    assert all(
        dish["price"] <= 250 and dish["veg_type"] == "nonveg"
        for restaurant in accepted["restaurants"]
        for dish in restaurant["matching_dishes"]
    )

    location_question = asyncio.run(
        ordering_workflow.ordering_graph.ainvoke(
            {**accepted, "user_message": "Check in another location"}
        )
    )
    assert location_question["pending_location_change"] is True

    in_hyderabad = asyncio.run(
        ordering_workflow.ordering_graph.ainvoke(
            {**location_question, "user_message": "Hyderabad"}
        )
    )

    assert tool_arguments[-1]["city"] == "Hyderabad"
    assert tool_arguments[-1]["diet"] == "nonveg"
    assert tool_arguments[-1]["query"] == "chicken biryani"
    assert tool_arguments[-1]["nonveg_only"] is True
    assert tool_arguments[-1]["max_budget"] == 250
    assert any(
        restaurant["city"] == "Hyderabad"
        and dish["name"].lower().find("chicken biryani") >= 0
        and dish["price"] <= 250
        for restaurant in in_hyderabad["restaurants"]
        for dish in restaurant["matching_dishes"]
    )


def test_bengaluru_example_has_no_exact_match_but_safe_other_cuisine_results(db_session):
    from app.models.user import User, UserProfile
    from app.services.restaurant_service import search_restaurants_service

    user = User(id=999, email="fallback@test.local", password_hash="x", is_eval=True)
    user.profile = UserProfile(
        user_id=999,
        name="Fallback Test",
        city="Bengaluru",
        diet="veg",
        allergens=[],
    )
    filters = {
        "db": db_session,
        "user": user,
        "city": "Bengaluru",
        "diet": "veg",
        "max_budget": 200,
        "spice_preference": "spicy",
    }

    exact = search_restaurants_service(cuisine="South Indian", **filters)
    alternatives = search_restaurants_service(**filters)

    assert exact.total_restaurants == 0
    assert alternatives.total_restaurants > 0
    assert all(
        restaurant.cuisine != "South Indian"
        and all(
            dish.veg_type == "veg" and dish.price <= 200 and dish.spice_level >= 3
            for dish in restaurant.matching_dishes
        )
        for restaurant in alternatives.restaurants
    )
