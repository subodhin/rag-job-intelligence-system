import json

import pytest
import requests

from app.ai import groq_intent_detector as detector


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setattr(detector, "GROQ_API_KEY", "test-key")


def groq_response(intent):
    return {"choices": [{"message": {"content": json.dumps({"intent": intent})}}]}


@pytest.mark.parametrize(
    "intent",
    ["job_search", "market_insights", "skill_gap_analysis", "job_action", "general_conversation"],
)
def test_valid_intents_are_returned(monkeypatch, intent):
    monkeypatch.setattr(detector.requests, "post", lambda *args, **kwargs: _Response(groq_response(intent)))

    assert detector.detect_intent_groq("Find me something") == {"intent": intent}


@pytest.mark.parametrize("query", ["Hi!", "hey there", "Good morning!", "Hello, how are you?"])
def test_natural_greetings_are_detected_without_api_call(monkeypatch, query):
    def fail_if_called(*args, **kwargs):
        pytest.fail("greeting should not call Groq")

    monkeypatch.setattr(detector.requests, "post", fail_if_called)

    assert detector.is_greeting(query)
    assert detector.detect_intent_groq(query) == {"intent": "general_conversation"}


def test_unknown_model_intent_is_normalized(monkeypatch):
    monkeypatch.setattr(detector.requests, "post", lambda *args, **kwargs: _Response(groq_response("other")))

    assert detector.detect_intent_groq("query") == {"intent": "unknown"}


def test_invalid_model_json_returns_unknown(monkeypatch):
    monkeypatch.setattr(detector.requests, "post", lambda *args, **kwargs: _Response({
        "choices": [{"message": {"content": "not json"}}]
    }))

    assert detector.detect_intent_groq("query") == {"intent": "unknown"}


def test_transient_api_failure_retries_with_bounded_attempts(monkeypatch):
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise requests.Timeout()
        return _Response(groq_response("job_search"))

    monkeypatch.setattr(detector.requests, "post", post)
    monkeypatch.setattr(detector.time, "sleep", lambda *_: None)

    assert detector.detect_intent_groq("find a job") == {"intent": "job_search"}
    assert len(calls) == 2


def test_api_failure_after_retry_limit_returns_unknown(monkeypatch):
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        raise requests.ConnectionError()

    monkeypatch.setattr(detector.requests, "post", post)
    monkeypatch.setattr(detector.time, "sleep", lambda *_: None)

    assert detector.detect_intent_groq("find a job") == {"intent": "unknown"}
    assert len(calls) == detector.MAX_ATTEMPTS


class _Response:
    def __init__(self, data, status_code=200):
        self.data = data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError()

    def json(self):
        return self.data
