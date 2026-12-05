import pytest

from app.providers.base import JobProvider
from app.providers.remotive import RemotiveProvider
from app.providers.normalizer import JOB_FIELDS, deduplicate_jobs, normalize_job
from app.providers.registry import ProviderRegistry, ProviderUnavailableError


class StubProvider(JobProvider):
    def __init__(self, name, jobs=(), error=None):
        self._name = name
        self.jobs = list(jobs)
        self.error = error

    @property
    def source_name(self):
        return self._name

    def fetch_jobs(self, search=None):
        if self.error:
            raise self.error
        return self.jobs


def test_normalize_remotive_job_to_shared_schema():
    job = normalize_job(
        {
            "id": 42,
            "title": "AI Engineer",
            "company_name": "Example Co",
            "description": "Build useful systems",
            "tags": ["Python", "RAG"],
            "salary": "$100k",
            "candidate_required_location": "Worldwide",
            "url": "https://jobs.example/42",
            "job_type": "full_time",
            "publication_date": "2026-01-02",
            "provider_extra": "ignored",
        },
        "Remotive",
    )

    assert tuple(job) == JOB_FIELDS
    assert job == {
        "id": "remotive:42",
        "source": "remotive",
        "source_id": "42",
        "title": "AI Engineer",
        "company": "Example Co",
        "description": "Build useful systems",
        "skills": ["Python", "RAG"],
        "salary": "$100k",
        "location": "Worldwide",
        "job_url": "https://jobs.example/42",
        "employment_type": "full_time",
        "posted_at": "2026-01-02",
        "required_skills": None,
        "optional_skills": None,
    }


def test_registry_registers_and_retrieves_provider_case_insensitively():
    provider = StubProvider("Remotive")
    registry = ProviderRegistry()

    registry.register(provider)

    assert registry.get("remotive") is provider
    assert registry.all() == (provider,)


def test_provider_failure_does_not_hide_other_provider_results():
    working = StubProvider("working", [{"id": 1, "title": "Engineer"}])
    failing = StubProvider("offline", error=RuntimeError("network unavailable"))
    registry = ProviderRegistry([failing, working])

    jobs = registry.fetch_jobs(search="engineer")

    assert [job["id"] for job in jobs] == ["working:1"]


def test_deduplicate_jobs_uses_canonical_url_without_similarity_fallback():
    jobs = [
        normalize_job(
            {
                "id": "1",
                "title": "Data Engineer",
                "company": "Example",
                "location": "Remote",
                "url": "https://jobs.example/role/1?utm_source=a",
            },
            "source_a",
        ),
        normalize_job(
            {
                "id": "2",
                "title": "Data Engineer",
                "company": "Other",
                "location": "Remote",
                "url": "https://jobs.example/role/1?ref=b",
            },
            "source_b",
        ),
        normalize_job(
            {
                "id": "3",
                "title": "Backend Engineer",
                "company": " Example  Co ",
                "location": "REMOTE",
            },
            "source_a",
        ),
        normalize_job(
            {
                "id": "4",
                "title": "Backend Engineer",
                "company": "example co",
                "location": "remote",
            },
            "source_b",
        ),
    ]

    unique = deduplicate_jobs(jobs)

    assert [job["source_id"] for job in unique] == ["1", "3", "4"]


def test_deduplicate_jobs_prefers_provider_id_scoped_to_provider():
    jobs = [
        normalize_job(
            {
                "id": "shared-123",
                "title": "First title",
                "url": "https://jobs.example/first",
            },
            "arbeitnow",
        ),
        normalize_job(
            {
                "id": "shared-123",
                "title": "Regional title variant",
                "url": "https://jobs.example/second",
            },
            "arbeitnow",
        ),
        normalize_job(
            {
                "id": "shared-123",
                "title": "Other provider listing",
                "url": "https://other.example/third",
            },
            "remotive",
        ),
    ]

    unique = deduplicate_jobs(jobs)

    assert [job["source"] for job in unique] == ["arbeitnow", "remotive"]


def test_deduplicate_regional_variants_by_explicit_requisition_id():
    jobs = [
        normalize_job(
            {
                "id": "lead-solutions-architect-414618",
                "title": "Lead Solutions Architect - Generative AI (EMEA Emerging DNB)",
                "company_name": "Databricks",
                "description": "<p>REQ ID: FEQ227R147</p> Python and GenAI role.",
                "location": "Germany",
                "url": "https://www.arbeitnow.com/jobs/databricks/role-414618",
            },
            "arbeitnow",
        ),
        normalize_job(
            {
                "id": "lead-solutions-architect-64566",
                "title": "Lead Solutions Architect - Generative AI (EMEA Emerging DNB)",
                "company_name": "databricks",
                "description": "<p>REQ ID: FEQ227R147</p> Python and GenAI role.",
                "location": "France",
                "url": "https://www.arbeitnow.fr/jobs/databricks/role-64566",
            },
            "arbeitnow",
        ),
    ]

    unique = deduplicate_jobs(jobs)

    assert len(unique) == 1
    assert unique[0]["source_id"] == "lead-solutions-architect-414618"


@pytest.mark.parametrize(
    ("company", "title"),
    [
        ("Another Company", "Lead Solutions Architect"),
        ("Databricks", "Senior Solutions Architect"),
    ],
)
def test_requisition_id_dedup_requires_matching_company_and_title(company, title):
    first = normalize_job(
        {
            "id": "region-1",
            "title": "Lead Solutions Architect",
            "company_name": "Databricks",
            "description": "REQ ID: FEQ227R147",
            "url": "https://www.arbeitnow.com/jobs/role-1",
        },
        "arbeitnow",
    )
    second = normalize_job(
        {
            "id": "region-2",
            "title": title,
            "company_name": company,
            "description": "REQ ID: FEQ227R147",
            "url": "https://www.arbeitnow.fr/jobs/role-2",
        },
        "arbeitnow",
    )

    assert len(deduplicate_jobs([first, second])) == 2


def test_requisition_id_dedup_is_scoped_to_same_provider():
    jobs = [
        normalize_job(
            {
                "id": "role-1",
                "title": "Lead Solutions Architect",
                "company_name": "Databricks",
                "description": "REQ ID: FEQ227R147",
                "url": "https://www.arbeitnow.com/jobs/role-1",
            },
            "arbeitnow",
        ),
        normalize_job(
            {
                "id": "role-2",
                "title": "Lead Solutions Architect",
                "company_name": "Databricks",
                "description": "REQ ID: FEQ227R147",
                "url": "https://jobs.example/role-2",
            },
            "remotive",
        ),
    ]

    assert len(deduplicate_jobs(jobs)) == 2


def test_regional_urls_and_similar_titles_without_requisition_id_remain_distinct():
    jobs = [
        normalize_job(
            {
                "id": "role-1",
                "title": "Lead Solutions Architect",
                "company_name": "Databricks",
                "location": "Germany",
                "url": "https://www.arbeitnow.com/jobs/databricks/role-1",
            },
            "arbeitnow",
        ),
        normalize_job(
            {
                "id": "role-2",
                "title": "Lead Solutions Architect",
                "company_name": "Databricks",
                "location": "France",
                "url": "https://www.arbeitnow.fr/jobs/databricks/role-2",
            },
            "arbeitnow",
        ),
    ]

    assert len(deduplicate_jobs(jobs)) == 2


def test_successful_empty_provider_returns_empty_result():
    registry = ProviderRegistry(
        [
            StubProvider("remotive", jobs=[]),
            StubProvider("arbeitnow", jobs=[]),
        ]
    )

    result = registry.fetch_jobs_with_status()

    assert result.jobs == []
    assert result.successful_providers == ["remotive", "arbeitnow"]
    assert result.failed_providers == {}


def test_partial_provider_failure_returns_jobs_and_failure_status():
    working = StubProvider(
        "remotive",
        jobs=[{"id": 1, "title": "AI Engineer"}],
    )
    empty = StubProvider("arbeitnow", jobs=[])
    failing = StubProvider(
        "offline",
        error=RuntimeError("network unavailable"),
    )

    registry = ProviderRegistry([working, empty, failing])

    result = registry.fetch_jobs_with_status()

    assert len(result.jobs) == 1
    assert result.successful_providers == ["remotive", "arbeitnow"]
    assert result.failed_providers == {
        "offline": "network unavailable"
    }


def test_all_provider_failures_raise_unavailable_error():
    registry = ProviderRegistry(
        [
            StubProvider("remotive", error=RuntimeError("timeout")),
            StubProvider(
                "arbeitnow",
                error=RuntimeError("server unavailable"),
            ),
        ]
    )

    with pytest.raises(ProviderUnavailableError):
        registry.fetch_jobs()


def test_partial_failure_preserves_legacy_list_response():
    working = StubProvider(
        "remotive",
        jobs=[{"id": 1, "title": "AI Engineer"}],
    )
    failing = StubProvider(
        "arbeitnow",
        error=RuntimeError("network unavailable"),
    )

    registry = ProviderRegistry([working, failing])

    jobs = registry.fetch_jobs()

    assert isinstance(jobs, list)
    assert len(jobs) == 1
    assert jobs[0]["id"] == "remotive:1"


def test_deduplicate_urls_ignores_tracking_parameters():
    jobs = [
        normalize_job(
            {
                "id": 1,
                "url": "https://jobs.example/apply/123?utm_source=linkedin",
            },
            "source_a",
        ),
        normalize_job(
            {
                "id": 2,
                "url": "https://jobs.example/apply/123?utm_source=google",
            },
            "source_b",
        ),
    ]

    assert len(deduplicate_jobs(jobs)) == 1


def test_deduplicate_urls_preserves_meaningful_parameters():
    jobs = [
        normalize_job(
            {"id": 1, "url": "https://jobs.example/apply?id=123"},
            "source_a",
        ),
        normalize_job(
            {"id": 2, "url": "https://jobs.example/apply?id=456"},
            "source_b",
        ),
    ]

    assert len(deduplicate_jobs(jobs)) == 2


def test_deduplicate_urls_ignores_trailing_slash_and_hostname_case():
    jobs = [
        normalize_job(
            {"id": 1, "url": "https://JOBS.example/apply/123"},
            "source_a",
        ),
        normalize_job(
            {"id": 2, "url": "https://jobs.example/apply/123/"},
            "source_b",
        ),
    ]

    assert len(deduplicate_jobs(jobs)) == 1


def test_deduplicate_jobs_preserves_sparse_records_without_ids():
    jobs = [
        normalize_job({}, "source_a"),
        normalize_job({}, "source_a"),
        normalize_job({}, "source_b"),
    ]

    unique = deduplicate_jobs(jobs)

    assert len(unique) == 3


def test_normalize_handles_invalid_skills_types():
    job = normalize_job(
        {
            "id": 10,
            "title": "AI Engineer",
            "skills": 123,
        },
        "remotive",
    )

    assert job["skills"] == []
    assert job["required_skills"] is None
    assert job["optional_skills"] is None


def test_normalize_preserves_explicit_required_and_optional_skills_only():
    job = normalize_job(
        {
            "id": 13,
            "title": "Full-Stack Developer",
            "tags": ["React", "Rails"],
            "required_skills": ["Rails", "TypeScript"],
            "optional_skills": "React",
            "url": "https://jobs.example/13?source=original",
        },
        "remotive",
    )

    assert job["id"] == "remotive:13"
    assert job["skills"] == ["React", "Rails"]
    assert job["required_skills"] == ["Rails", "TypeScript"]
    assert job["optional_skills"] == ["React"]
    assert job["job_url"] == "https://jobs.example/13?source=original"


def test_normalize_does_not_infer_required_or_optional_skills_from_tags():
    job = normalize_job(
        {"id": 14, "title": "Data Engineer", "tags": ["React", "Spark"]},
        "arbeitnow",
    )

    assert job["skills"] == ["React", "Spark"]
    assert job["required_skills"] is None
    assert job["optional_skills"] is None


def test_normalize_preserves_job_with_missing_optional_fields():
    job = normalize_job(
        {
            "id": 11,
            "title": "Backend Engineer",
        },
        "remotive",
    )

    assert job["title"] == "Backend Engineer"
    assert job["skills"] == []
    assert job["company"] is None
    assert job["salary"] is None


def test_normalize_handles_invalid_url_type():
    job = normalize_job(
        {
            "id": 12,
            "title": "Python Engineer",
            "url": 12345,
        },
        "remotive",
    )

    assert job["job_url"] is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Full Time", "Full Time"),
        (["Full Time", None, "", "Part Time"], "Full Time, Part Time"),
        (("Contract", "Remote"), "Contract, Remote"),
        ({"Full Time", "Contract"}, "Contract, Full Time"),
        ([], None),
        ([None, "", "  "], None),
        (None, None),
        (123, None),
    ],
)
def test_normalize_employment_type_to_optional_string(value, expected):
    job = normalize_job({"employment_type": value}, "example")

    assert job["employment_type"] == expected


def test_normalize_employment_type_does_not_change_application_url():
    original_url = "https://jobs.example/role?utm_source=feed&ref=board"

    job = normalize_job(
        {"url": original_url, "job_type": ["Full Time", "Remote"]},
        "example",
    )

    assert job["employment_type"] == "Full Time, Remote"
    assert job["job_url"] == original_url


def test_normalize_rejects_non_dictionary_record():
    with pytest.raises(TypeError):
        normalize_job(None, "remotive")


def test_registry_preserves_valid_records_when_provider_returns_malformed_record():
    provider = StubProvider(
        "remotive",
        jobs=[
            {"id": 1, "title": "AI Engineer"},
            None,
            {"id": 2, "title": "Python Engineer"},
        ],
    )

    registry = ProviderRegistry([provider])

    result = registry.fetch_jobs_with_status()

    assert len(result.jobs) == 2
    assert result.successful_providers == ["remotive"]
    assert result.failed_providers == {}


@pytest.mark.parametrize("payload", [None, [], "invalid", {"jobs": {}}])
def test_remotive_rejects_malformed_api_response(monkeypatch, payload):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return payload

    monkeypatch.setattr(
        "app.providers.remotive.requests.get",
        lambda *args, **kwargs: Response(),
    )

    with pytest.raises(ValueError, match="Unexpected Remotive API response"):
        RemotiveProvider().fetch_jobs()


def test_remotive_accepts_response_without_jobs_as_empty(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {}

    monkeypatch.setattr(
        "app.providers.remotive.requests.get",
        lambda *args, **kwargs: Response(),
    )

    assert RemotiveProvider().fetch_jobs() == []
