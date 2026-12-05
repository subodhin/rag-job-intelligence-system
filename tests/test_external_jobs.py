import pytest

from app.providers.remotive import RemotiveProvider
from app.providers.arbeitnow import ArbeitnowProvider
from app.services import external_jobs


@pytest.fixture(autouse=True)
def disable_arbeitnow_for_wrapper_tests(monkeypatch):
    # These tests isolate the compatibility wrapper from the additional source.
    original_fetch_jobs = ArbeitnowProvider.fetch_jobs
    monkeypatch.setattr(ArbeitnowProvider, "fetch_jobs", lambda self, search=None: [])
    return original_fetch_jobs


def test_get_jobs_preserves_legacy_shape_values_and_search(monkeypatch):
    observed = {}
    original_url = "https://remotive.com/remote-jobs/42?source=listing"

    def fetch_jobs(self, search=None):
        observed["search"] = search
        return [
            {
                "id": 42,
                "title": "AI Engineer",
                "tags": ["Python", "RAG"],
                "salary": "$100k",
                "candidate_required_location": "Worldwide",
                "url": original_url,
            }
        ]

    monkeypatch.setattr(RemotiveProvider, "fetch_jobs", fetch_jobs)

    result = external_jobs.get_jobs(search="AI Engineer")

    assert observed == {"search": "AI Engineer"}
    assert result == [
        {
            "id": 42,
            "title": "AI Engineer",
            "skills": ["Python", "RAG"],
            "salary": "$100k",
            "location": "Worldwide",
            "job_url": original_url,
        }
    ]


def test_get_jobs_defaults_to_unfiltered_fetch(monkeypatch):
    observed = []
    monkeypatch.setattr(
        RemotiveProvider,
        "fetch_jobs",
        lambda self, search=None: observed.append(search) or [],
    )

    assert external_jobs.get_jobs() == []
    assert observed == [None]


def test_get_jobs_returns_duplicate_remotive_records(monkeypatch):
    duplicate = {
        "id": 42,
        "title": "AI Engineer",
        "tags": ["Python"],
        "salary": None,
        "candidate_required_location": "Worldwide",
        "url": "https://remotive.com/remote-jobs/42",
    }
    monkeypatch.setattr(
        RemotiveProvider,
        "fetch_jobs",
        lambda self, search=None: [duplicate, duplicate.copy()],
    )

    result = external_jobs.get_jobs()

    assert len(result) == 2
    assert result[0] == result[1]
    assert set(result[0]) == {"id", "title", "skills", "salary", "location", "job_url"}


def test_get_jobs_restores_numeric_string_id_as_integer(monkeypatch):
    monkeypatch.setattr(
        RemotiveProvider,
        "fetch_jobs",
        lambda self, search=None: [{"id": "42", "title": "AI Engineer"}],
    )

    result = external_jobs.get_jobs()

    assert result[0]["id"] == 42
    assert isinstance(result[0]["id"], int)


def test_get_jobs_returns_namespaced_arbeitnow_id_and_legacy_fields(
    monkeypatch, disable_arbeitnow_for_wrapper_tests
):
    monkeypatch.setattr(RemotiveProvider, "fetch_jobs", lambda self, search=None: [])
    monkeypatch.setattr(
        ArbeitnowProvider,
        "fetch_jobs",
        disable_arbeitnow_for_wrapper_tests,
    )

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "data": [
                    {
                        "slug": "123",
                        "company_name": "Example GmbH",
                        "title": "AI Engineer",
                        "description": "Build AI tools",
                        "remote": True,
                        "url": "https://www.arbeitnow.com/jobs/example/123?ref=feed",
                        "tags": ["Python"],
                        "job_types": ["Full Time"],
                        "location": "Berlin",
                        "created_at": 1760000000,
                    }
                ]
            }

    monkeypatch.setattr("app.providers.arbeitnow.requests.get", lambda *args, **kwargs: Response())

    result = external_jobs.get_jobs()

    assert result == [
        {
            "id": "arbeitnow:123",
            "title": "AI Engineer",
            "skills": ["Python"],
            "salary": None,
            "location": "Berlin",
            "job_url": "https://www.arbeitnow.com/jobs/example/123?ref=feed",
        }
    ]
    assert set(result[0]) == {"id", "title", "skills", "salary", "location", "job_url"}


def test_get_jobs_returns_empty_list_when_remotive_fails(monkeypatch):
    def fail_fetch(self, search=None):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(RemotiveProvider, "fetch_jobs", fail_fetch)

    assert external_jobs.get_jobs() == []


def test_integration_registry_contains_remotive_and_arbeitnow():
    providers = external_jobs.provider_registry.all()

    assert {provider.source_name for provider in providers} == {"remotive", "arbeitnow"}
