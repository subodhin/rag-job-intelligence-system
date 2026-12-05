"""Convert provider-specific payloads into the shared job representation."""

import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


JOB_FIELDS = (
    "id",
    "source",
    "source_id",
    "title",
    "company",
    "description",
    "skills",
    "salary",
    "location",
    "job_url",
    "employment_type",
    "posted_at",
    "required_skills",
    "optional_skills",
)


_REQUISITION_ID_PATTERN = re.compile(
    r"\bREQ(?:UISITION)?\s*(?:ID|NO\.?|NUMBER)\s*[:#-]?\s*"
    r"([A-Z0-9][A-Z0-9_-]{2,})\b",
    re.IGNORECASE,
)


def _canonical_url(value: Any) -> str | None:
    """Normalize URLs for comparison without changing original job URLs."""
    if not isinstance(value, str) or not value.strip():
        return None

    parts = urlsplit(value.strip())

    if not parts.scheme or not parts.netloc:
        return value.strip().rstrip("/").lower()

    tracking_parameters = {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "ref",
        "source",
        "fbclid",
        "gclid",
    }

    query_parameters = [
        (key, val)
        for key, val in parse_qsl(parts.query, keep_blank_values=True)
        if key.casefold() not in tracking_parameters
    ]

    canonical_query = urlencode(sorted(query_parameters))

    return urlunsplit((
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path.rstrip("/"),
        canonical_query,
        "",
    ))


def _clean(value: Any) -> str:
    """Normalize text for duplicate comparison."""
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def _requisition_id(description: Any) -> str | None:
    """Return only an explicitly labeled requisition ID from description text."""
    if not isinstance(description, str):
        return None
    match = _REQUISITION_ID_PATTERN.search(description)
    return match.group(1).casefold() if match else None


def _normalize_employment_type(value: Any) -> str | None:
    """Return employment types as a comma-separated string when supported."""
    if isinstance(value, str):
        return value if value.strip() else None

    if isinstance(value, (list, tuple, set)):
        values = [item for item in value if isinstance(item, str) and item.strip()]
        if isinstance(value, set):
            values.sort()
        return ", ".join(values) or None

    return None


def _normalize_classified_skills(raw_job: dict[str, Any], field: str) -> list[str] | None:
    """Normalize explicitly classified skills without inferring a category."""
    if field not in raw_job:
        return None

    value = raw_job[field]
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return [item for item in value if isinstance(item, str) and item.strip()]
    return []


def normalize_job(raw_job: dict[str, Any], source: str) -> dict[str, Any]:
    """Convert a provider record into the shared job schema.

    IDs are source-qualified to prevent collisions across providers.
    Unknown provider fields are intentionally excluded.
    """
    if not isinstance(raw_job, dict):
        raise TypeError("Job record must be a dictionary")

    source = str(source).strip().lower()

    raw_id = raw_job.get("id", raw_job.get("job_id"))
    source_id = str(raw_id) if raw_id is not None else None

    skills = raw_job.get("skills", raw_job.get("tags", []))

    if isinstance(skills, str):
        skills = [skills]
    elif isinstance(skills, (list, tuple, set)):
        skills = [skill for skill in skills if isinstance(skill, str)]
    else:
        skills = []

    url = raw_job.get("job_url", raw_job.get("url"))

    if not isinstance(url, str):
        url = None

    normalized = {
        "id": f"{source}:{source_id}" if source_id is not None else None,
        "source": source,
        "source_id": source_id,
        "title": raw_job.get("title"),
        "company": raw_job.get("company", raw_job.get("company_name")),
        "description": raw_job.get("description"),
        "skills": skills,
        "salary": raw_job.get("salary"),
        "location": raw_job.get(
            "location",
            raw_job.get("candidate_required_location"),
        ),
        "job_url": url,
        "employment_type": _normalize_employment_type(
            raw_job.get("employment_type", raw_job.get("job_type"))
        ),
        "posted_at": raw_job.get(
            "posted_at",
            raw_job.get("publication_date"),
        ),
        # These fields stay unknown unless the provider explicitly supplies
        # the corresponding classification. Generic skills/tags are not
        # promoted to required or optional evidence.
        "required_skills": _normalize_classified_skills(raw_job, "required_skills"),
        "optional_skills": _normalize_classified_skills(raw_job, "optional_skills"),
    }

    return {field: normalized[field] for field in JOB_FIELDS}


def deduplicate_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicates by provider ID, explicit requisition ID, then URL.

    Similar titles, companies, or locations alone are not enough to merge jobs.
    Regional URLs remain distinct unless a stable identity key matches.
    """
    result = []
    seen = set()

    for job in jobs:
        identity_keys = []
        provider = _clean(job.get("source"))
        provider_id = _clean(job.get("source_id"))

        if provider and provider_id:
            identity_keys.append(("provider_id", provider, provider_id))

        requisition_id = _requisition_id(job.get("description"))
        company = _clean(job.get("company"))
        title = _clean(job.get("title"))
        if provider and requisition_id and company and title:
            identity_keys.append(
                ("requisition", provider, requisition_id, company, title)
            )

        url = _canonical_url(job.get("job_url"))
        if url:
            identity_keys.append(("url", url))

        duplicate = any(key in seen for key in identity_keys)
        # Retain aliases from duplicate records too, so a later copy can
        # match through another reliable identity key.
        seen.update(identity_keys)
        if not duplicate:
            result.append(job)

    return result
