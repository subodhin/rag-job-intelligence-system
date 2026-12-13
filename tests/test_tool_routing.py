import pytest

from app.services import router_service
from app.tools import tool_router


@pytest.mark.parametrize(
    ("intent", "query", "expected"),
    [
        ("job_search", "Find Python jobs", "search_jobs"),
        ("job_search", "Find similar Python jobs", "semantic_job_search"),
        ("market_insights", "What is trending?", "job_insights"),
        ("job_action", "Show my saved jobs", "get_saved_jobs"),
        ("job_action", "Save this job", "save_job"),
        ("job_action", "Mark as applied", "track_job"),
    ],
)
def test_select_tool_preserves_supported_workflows(intent, query, expected):
    assert tool_router.select_tool(intent, query) == expected


@pytest.mark.parametrize(
    ("intent", "query"),
    [
        ("unknown", "find jobs"),
        ("general_conversation", "hello"),
        ("unsupported", "find jobs"),
        ({"intent": "unknown"}, "find jobs"),
        (None, "find jobs"),
        ("job_search", None),
        ("job_search", "  "),
    ],
)
def test_select_tool_rejects_invalid_or_unsupported_intents(intent, query):
    assert tool_router.select_tool(intent, query) is None


def test_route_request_returns_safe_responses_for_non_agent_intents(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("unsupported intent must not call a workflow")

    monkeypatch.setattr(router_service, "handle_job_search", unexpected)

    assert router_service.route_request("unknown", "hello") == {
        "message": "Please ask a job-related question."
    }
    assert router_service.route_request("general_conversation", "hello")["intent"] == "general_conversation"
    assert router_service.route_request("unsupported", "find jobs") == {"error": "Unknown intent"}
    assert router_service.route_request("job_search", " ") == {"error": "Invalid routing input"}


@pytest.mark.parametrize(
    ("intent", "handler_name"),
    [
        ("job_search", "handle_job_search"),
        ("market_insights", "handle_insight_search"),
        ("job_action", "handle_job_action"),
        ("skill_gap_analysis", "handle_skill_gap_analysis"),
    ],
)
def test_route_request_dispatches_supported_workflows(monkeypatch, intent, handler_name):
    calls = []

    def handler(*args):
        calls.append(args)
        return {"ok": True}

    monkeypatch.setattr(router_service, handler_name, handler)

    assert router_service.route_request(intent, "query", {"user": {}}) == {"ok": True}
    assert calls


def test_route_request_returns_predictable_error_when_handler_fails(monkeypatch):
    def fail(*args):
        raise RuntimeError("internal detail")

    monkeypatch.setattr(router_service, "handle_job_search", fail)

    assert router_service.route_request("job_search", "query") == {
        "error": "Request could not be processed"
    }
