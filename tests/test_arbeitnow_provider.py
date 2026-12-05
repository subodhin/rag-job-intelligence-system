import requests

from app.providers.arbeitnow import ArbeitnowProvider
from app.providers.base import JobProvider
from app.providers.registry import ProviderRegistry


class HealthyProvider(JobProvider):
    @property
    def source_name(self):
        return "healthy"

    def fetch_jobs(self, search=None):
        return [{"id": "ok-1", "title": "Backend Engineer"}]


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_arbeitnow_fetch_maps_documented_response_and_preserves_url(monkeypatch):
    original_url = "https://www.arbeitnow.com/jobs/example?campaign=abc"
    observed = {}

    def get(url, *, params, timeout):
        observed.update(url=url, params=params, timeout=timeout)
        return FakeResponse(
            {
                "data": [
                    {
                        "slug": "ai-engineer-example-123",
                        "company_name": "Example GmbH",
                        "title": "AI Engineer",
                        "description": "Build AI products",
                        "remote": True,
                        "url": original_url,
                        "tags": ["Python", "LLM"],
                        "job_types": ["Full Time"],
                        "location": None,
                        "created_at": 1760000000,
                    }
                ],
                "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=2"},
            }
        )

    monkeypatch.setattr("app.providers.arbeitnow.requests.get", get)
    registry = ProviderRegistry([ArbeitnowProvider()])

    jobs = registry.fetch_jobs()

    assert observed == {
        "url": ArbeitnowProvider.API_URL,
        "params": {"page": 1},
        "timeout": 20,
    }
    assert jobs == [
        {
            "id": "arbeitnow:ai-engineer-example-123",
            "source": "arbeitnow",
            "source_id": "ai-engineer-example-123",
            "title": "AI Engineer",
            "company": "Example GmbH",
            "description": "Build AI products",
            "skills": ["Python", "LLM"],
            "salary": None,
            "location": "Remote",
            "job_url": original_url,
            "employment_type": "Full Time",
            "posted_at": 1760000000,
            "required_skills": None,
            "optional_skills": None,
        }
    ]


def test_arbeitnow_missing_optional_fields_are_safe_and_search_is_local(monkeypatch):
    monkeypatch.setattr(
        "app.providers.arbeitnow.requests.get",
        lambda *args, **kwargs: FakeResponse(
            {
                "data": [
                    {"slug": "match", "title": "Python Developer", "tags": ["Python"]},
                    {"slug": "skip", "title": "Designer"},
                ]
            }
        ),
    )

    jobs = ProviderRegistry([ArbeitnowProvider()]).fetch_jobs(search="Python")

    assert len(jobs) == 1
    assert jobs[0]["source_id"] == "match"
    assert jobs[0]["company"] is None
    assert jobs[0]["skills"] == ["Python"]
    assert jobs[0]["job_url"] is None
    assert jobs[0]["employment_type"] is None
    assert jobs[0]["posted_at"] is None


def test_arbeitnow_http_failure_is_isolated_from_other_providers(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("Arbeitnow unavailable")

    monkeypatch.setattr("app.providers.arbeitnow.requests.get", fail)
    registry = ProviderRegistry([ArbeitnowProvider(), HealthyProvider()])

    jobs = registry.fetch_jobs()

    assert [job["id"] for job in jobs] == ["healthy:ok-1"]


def test_external_registry_registers_arbeitnow_independently():
    from app.services.external_jobs import provider_registry

    assert provider_registry.get("arbeitnow").source_name == "arbeitnow"
