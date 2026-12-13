import json

import requests

from app.agents import action_agent, insights_agent, search_agent, skill_gap_agent


def test_search_rejects_empty_query():
    result = search_agent.handle_job_search(" ")

    assert result["intent"] == "job_search"
    assert result["results"] == []
    assert result["error"]


def test_search_success_uses_validated_filters(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps({
                "title": "AI Engineer",
                "skills": ["Python", 2],
                "location": "remote",
            })}}]}

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(search_agent.requests, "post", lambda *args, **kwargs: Response())
    monkeypatch.setattr(search_agent, "search_jobs_by_filters", lambda filters: [{"id": 1}])

    result = search_agent.handle_job_search("find AI jobs", {"profile": None})

    assert result["filters"] == {
        "title": "AI Engineer",
        "skills": ["Python"],
        "location": "remote",
    }
    assert result["results"] == [{"id": 1}]


def test_search_api_failure_returns_empty_results(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    def fail(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr(search_agent.requests, "post", fail)

    result = search_agent.handle_job_search("find AI jobs")

    assert result["intent"] == "job_search"
    assert result["results"] == []
    assert result["error"]


def test_action_requires_user_id_before_saving(monkeypatch):
    monkeypatch.setattr(action_agent, "get_previous_jobs", lambda _: [{
        "id": "job-1", "title": "Engineer", "job_url": "https://example.test/job"
    }])
    monkeypatch.setattr(action_agent, "execute_tool", lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("must not execute without a user ID")
    ))

    result = action_agent.handle_job_action("save this job", {"user": {}})

    assert result["error"] == "User ID is required."


def test_action_handles_tool_failure(monkeypatch):
    monkeypatch.setattr(action_agent, "get_previous_jobs", lambda _: [{
        "id": "job-1", "title": "Engineer", "job_url": "https://example.test/job"
    }])

    def fail(*args, **kwargs):
        raise RuntimeError("database error")

    monkeypatch.setattr(action_agent, "execute_tool", fail)

    result = action_agent.handle_job_action(
        "save this job", {"user": {"user_id": "user-1"}}
    )

    assert result["error"] == "Could not complete the job action."
    assert result["tool"] == "save_job"


def test_insights_success_and_failure(monkeypatch):
    monkeypatch.setattr(insights_agent, "generate_insights", lambda category: {"category": category})
    assert insights_agent.handle_insight_search("AI jobs")["results"] == {"category": "ai"}

    def fail(_):
        raise RuntimeError("data source unavailable")

    monkeypatch.setattr(insights_agent, "generate_insights", fail)
    assert insights_agent.handle_insight_search("jobs")["error"]


def test_skill_gap_success_preserves_response_shape(monkeypatch):
    analysis = {
        "user_skills": ["python"],
        "matched_skills": [],
        "high_priority_gaps": [],
        "medium_priority_gaps": [],
        "low_priority_gaps": [],
        "total_jobs_analysed": 1,
        "relevant_skill_coverage": 0,
    }
    monkeypatch.setattr(skill_gap_agent, "get_jobs_for_skill_analysis", lambda role: [{"skills": ["Python"]}])
    monkeypatch.setattr(skill_gap_agent, "analyse_skill_gaps", lambda skills, jobs: analysis)
    monkeypatch.setattr(skill_gap_agent, "generate_skill_recommendations", lambda role, result: {"summary": "ok"})

    result = skill_gap_agent.handle_skill_gap_analysis(
        "analyse my skills", {"profile": {"skills": ["Python"], "target_role": "AI Engineer"}}
    )

    assert result["agent"] == "skill_gap_agent"
    assert result["recommendations"] == {"summary": "ok"}
    assert result["overview"]["jobs_analysed"] == 1


def test_skill_gap_recommendation_failure_keeps_analysis(monkeypatch):
    analysis = {
        "user_skills": [], "matched_skills": [], "high_priority_gaps": [],
        "medium_priority_gaps": [], "low_priority_gaps": [],
        "total_jobs_analysed": 1, "relevant_skill_coverage": 0,
    }
    monkeypatch.setattr(skill_gap_agent, "get_jobs_for_skill_analysis", lambda role: [{"skills": []}])
    monkeypatch.setattr(skill_gap_agent, "analyse_skill_gaps", lambda skills, jobs: analysis)

    def fail(*args):
        raise RuntimeError("recommendation service unavailable")

    monkeypatch.setattr(skill_gap_agent, "generate_skill_recommendations", fail)

    result = skill_gap_agent.handle_skill_gap_analysis(
        "analyse skills", {"profile": {"skills": [], "target_role": "AI Engineer"}}
    )

    assert result["overview"]["jobs_analysed"] == 1
    assert result["recommendations"]["error"]
