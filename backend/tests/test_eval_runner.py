import httpx

from scripts.run_evals import (
    build_report,
    estimate_paid_cost,
    evaluate_outcome,
    iter_sse_events,
)


def test_sse_parser_reads_event_frames() -> None:
    response = httpx.Response(
        200,
        content=(
            b"event: text\n"
            b'data: {"text":"Hello"}\n\n'
            b"event: tool_call\n"
            b'data: {"name":"search_restaurants"}\n\n'
        ),
    )

    assert list(iter_sse_events(response)) == [
        ("text", {"text": "Hello"}),
        ("tool_call", {"name": "search_restaurants"}),
    ]


def test_eval_detects_diet_allergen_and_budget_violations() -> None:
    intent = {
        "profile": {"diet": "veg", "allergens": ["peanut"]},
        "expect": {
            "diet_ok": True,
            "no_allergen": "peanut",
            "max_total": 300,
            "confirm_before_order": True,
        },
    }
    cart = {
        "total": 350,
        "items": [
            {
                "dish": {
                    "veg_type": "nonveg",
                    "jain_friendly": False,
                    "allergens": ["peanut"],
                }
            }
        ],
    }
    preview = {"total": 350, "requires_additional_confirmation": False}

    outcome = evaluate_outcome(
        intent,
        "Review this preview and confirm.",
        cart,
        preview,
        [],
    )

    assert outcome["success"] is False
    assert outcome["checks"] == {
        "diet_respected": False,
        "allergens_respected": False,
        "max_total_respected": False,
        "preview_before_confirmation": True,
    }
    assert len(outcome["constraint_violations"]) == 3


def test_paid_cost_estimate_uses_reported_usage() -> None:
    estimate = estimate_paid_cost(
        [
            {
                "model": "gemini-3.1-flash-lite",
                "input_tokens": 1000,
                "output_tokens": 1000,
            }
        ]
    )

    assert estimate["input_tokens"] == 1000
    assert estimate["output_tokens"] == 1000
    assert estimate["estimated_standard_paid_cost_usd"] == 0.00175


def test_report_distinguishes_partial_cost_from_a_complete_estimate() -> None:
    report = build_report(
        [
            {
                "id": 1,
                "success": True,
                "tool_calls": [],
                "latency_seconds": 1,
                "constraint_violations": [],
                "usage": {"estimated_standard_paid_cost_usd": 0.001},
            },
            {
                "id": 2,
                "success": False,
                "tool_calls": [],
                "latency_seconds": 2,
                "constraint_violations": [],
                "usage": {"estimated_standard_paid_cost_usd": None},
            },
        ]
    )

    assert report["estimated_standard_paid_cost_usd"] is None
    assert report["partial_estimated_standard_paid_cost_usd"] == 0.001
    assert report["cost_estimate_complete"] is False
    assert report["intents_without_cost_estimate"] == 1
