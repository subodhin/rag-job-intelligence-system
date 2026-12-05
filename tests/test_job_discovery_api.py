from fastapi import HTTPException
from pydantic import ValidationError
import pytest

from app import main
from app.context.session_router import get_session_from_header
from app.models.schemas import JobTrackingRequest, SavedJobRequest
from app.providers.registry import ProviderUnavailableError


def test_discovery_returns_normalized_provider_results_and_status(monkeypatch):
    class Result:
        jobs = [
            {
                "id": "remotive:1",
                "source": "remotive",
                "source_id": "1",
                "title": "AI Engineer",
                "company": "Example",
                "description": "Build AI tools",
                "skills": ["Python"],
                "salary": None,
                "location": "Remote",
                "job_url": "https://jobs.example/ai?source=provider",
                "employment_type": None,
                "posted_at": None,
            },
            {
                "id": "arbeitnow:2",
                "source": "arbeitnow",
                "source_id": "2",
                "title": "Office Assistant",
                "company": "Example",
                "description": "Coordinates hiring for AI Engineer roles.",
                "skills": [],
                "salary": None,
                "location": "Remote",
                "job_url": "https://jobs.example/office?ref=provider",
                "employment_type": None,
                "posted_at": None,
            },
        ]
        successful_providers = ["remotive"]
        failed_providers = {"arbeitnow": "timeout"}

    observed = {}

    class Registry:
        def fetch_jobs_with_status(self, search=None):
            observed["search"] = search
            return Result()

    monkeypatch.setattr(main, "provider_registry", Registry())
    response = main.discover_jobs(search="AI engineer", session={"user_id": "guest-a"})
    assert response == {
        "jobs": [Result.jobs[0]], "total": 1,
        "successful_providers": ["remotive"],
        "failed_providers": {"arbeitnow": "timeout"},
    }
    assert observed["search"] == "AI engineer"
    assert response["jobs"][0]["id"] == "remotive:1"
    assert response["jobs"][0]["job_url"] == "https://jobs.example/ai?source=provider"


def test_discovery_without_search_passes_none(monkeypatch):
    class Result:
        jobs = [
            {"id": "remotive:1", "title": "AI Engineer", "job_url": "https://jobs.example/1"},
            {"id": "arbeitnow:2", "title": "Office Assistant", "job_url": "https://jobs.example/2"},
        ]
        successful_providers = ["remotive", "arbeitnow"]
        failed_providers = {}

    seen = []

    class Registry:
        def fetch_jobs_with_status(self, search=None):
            seen.append(search)
            return Result()

    monkeypatch.setattr(main, "provider_registry", Registry())
    response = main.discover_jobs(session={"user_id": "guest-a"})
    assert response["total"] == 2
    assert response["jobs"] == Result.jobs
    assert seen == [None]


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("AI Engineer jobs", "AI Engineer"),
        ("Python Developer jobs", "Python Developer"),
        ("React Developer jobs", "React Developer"),
    ],
)
def test_discovery_cleans_generic_modifiers_before_provider_and_relevance(
    monkeypatch, query, title
):
    observed = []
    listing = {"id": "provider:1", "title": title, "job_url": "https://jobs.example/1?source=original"}

    class Result:
        jobs = [listing]
        successful_providers = ["remotive", "arbeitnow"]
        failed_providers = {}

    class Registry:
        def fetch_jobs_with_status(self, search=None):
            observed.append(search)
            return Result()

    monkeypatch.setattr(main, "provider_registry", Registry())
    response = main.discover_jobs(search=query, session={"user_id": "guest-a"})
    assert observed == [title]
    assert response["jobs"] == [listing]
    assert response["total"] == 1
    assert response["successful_providers"] == ["remotive", "arbeitnow"]
    assert response["failed_providers"] == {}


def test_discovery_treats_generic_only_query_as_no_filter(monkeypatch):
    observed = []
    listings = [
        {"id": "provider:1", "title": "AI Engineer"},
        {"id": "provider:2", "title": "Office Assistant"},
    ]

    class Result:
        jobs = listings
        successful_providers = ["remotive"]
        failed_providers = {}

    class Registry:
        def fetch_jobs_with_status(self, search=None):
            observed.append(search)
            return Result()

    monkeypatch.setattr(main, "provider_registry", Registry())
    response = main.discover_jobs(search="jobs vacancies", session={"user_id": "guest-a"})
    assert observed == [None]
    assert response["jobs"] == listings
    assert response["total"] == 2
    assert response["successful_providers"] == ["remotive"]


def test_discovery_returns_service_unavailable_when_all_providers_fail(monkeypatch):
    error = ProviderUnavailableError("All providers unavailable")
    error.failed_providers = {"remotive": "timeout", "arbeitnow": "timeout"}

    class Registry:
        def fetch_jobs_with_status(self, search=None):
            raise error

    monkeypatch.setattr(main, "provider_registry", Registry())
    with pytest.raises(HTTPException) as raised:
        main.discover_jobs(session={"user_id": "guest-a"})
    assert raised.value.status_code == 503
    assert raised.value.detail["failed_providers"] == error.failed_providers


def test_saved_job_uses_authenticated_user_and_duplicate_insert_protection(monkeypatch, tmp_path):
    from app.tools import job_tools
    from app.context import database
    from app.context import context_service

    db_path = str(tmp_path / "jobs.db")
    monkeypatch.setattr(database, "DATABASE_PATH", db_path)
    monkeypatch.setattr(database, "NEON_DATABASE_URL", None)
    monkeypatch.setattr(job_tools, "get_connection", database.get_connection)
    monkeypatch.setattr(job_tools, "NEON_DATABASE_URL", None)
    monkeypatch.setattr(context_service, "get_connection", database.get_connection)
    monkeypatch.setattr(context_service, "NEON_DATABASE_URL", None)
    database.initialize_database()
    payload = {"id": "arbeitnow:7", "title": "Engineer", "job_url": "https://jobs.example/7"}
    request = SavedJobRequest(**payload)
    one = main.create_saved_job(request, {"user_id": "guest-a"})
    two = main.create_saved_job(request, {"user_id": "guest-a"})
    assert one["success"] and two["success"]
    saved = job_tools.get_saved_jobs("guest-a")
    assert len(saved) == 1
    assert saved[0]["job_id"] == "arbeitnow:7"
    assert job_tools.get_saved_jobs("guest-b") == []

    job_tools.save_job("guest-b", request.model_dump())
    result = main.delete_saved_job("arbeitnow:7", {"user_id": "guest-a"})
    assert result["success"] is True
    assert job_tools.get_saved_jobs("guest-a") == []
    assert len(job_tools.get_saved_jobs("guest-b")) == 1


def test_saved_job_requires_fields_and_authentication():
    with pytest.raises(HTTPException) as raised:
        get_session_from_header(None)
    assert raised.value.status_code == 401
    with pytest.raises(ValidationError):
        SavedJobRequest(id=3)


def test_unsave_is_scoped_to_authenticated_owner_and_not_found_is_clear(monkeypatch):
    seen = []
    monkeypatch.setattr(
        main, "unsave_job",
        lambda user_id, job_id: seen.append((user_id, job_id)) or user_id == "guest-a",
    )
    response = main.delete_saved_job("123", {"user_id": "guest-a"})
    assert response["success"] is True
    assert seen == [("guest-a", 123)]

    monkeypatch.setattr(main, "unsave_job", lambda user_id, job_id: False)
    with pytest.raises(HTTPException) as raised:
        main.delete_saved_job("123", {"user_id": "guest-b"})
    assert raised.value.status_code == 404


def test_tracking_validates_status_and_requires_authentication(monkeypatch):
    calls = []
    monkeypatch.setattr(
        main, "track_job",
        lambda user_id, job_id, status: calls.append((user_id, job_id, status))
        or {"success": True},
    )
    with pytest.raises(HTTPException) as raised:
        get_session_from_header(None)
    assert raised.value.status_code == 401
    valid = main.update_job_tracking(
        "123", JobTrackingRequest(status="interview"), {"user_id": "guest-a"}
    )
    with pytest.raises(ValidationError):
        JobTrackingRequest(status="apply_clicked")
    assert valid["success"] is True
    assert calls == [("guest-a", 123, "interview")]


def test_external_apply_click_does_not_mark_application_status(monkeypatch):
    events, tracking = [], []
    monkeypatch.setattr(
        main, "get_external_jobs",
        lambda: [{"id": 123, "title": "Role", "job_url": "https://jobs.example/123"}],
    )
    monkeypatch.setattr(main, "record_job_event", lambda *args: events.append(args))
    monkeypatch.setattr(main, "track_job", lambda *args: tracking.append(args))
    session = {"user_id": "guest-a"}
    main.apply_to_job("123", session)
    assert events == [("guest-a", 123, "apply_clicked")]
    assert tracking == []
