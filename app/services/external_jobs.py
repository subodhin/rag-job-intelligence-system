"""Backward-compatible job retrieval entry point backed by providers."""

from app.providers.registry import ProviderRegistry
from app.providers.remotive import RemotiveProvider
from app.providers.arbeitnow import ArbeitnowProvider


REMOTIVE_URL = RemotiveProvider.API_URL

# Register each source independently so registry failure handling is per provider.
provider_registry = ProviderRegistry([RemotiveProvider(), ArbeitnowProvider()])


def _legacy_id(source_id):
    """Restore Remotive's numeric IDs where possible for existing consumers."""
    if isinstance(source_id, str) and source_id.isdecimal():
        return int(source_id)
    return source_id


def get_jobs(search: str | None = None):
    """Return jobs in the legacy shape while retrieving through the registry."""
    provider_jobs = provider_registry.fetch_jobs(search=search, deduplicate=False)
    return [
        {
            # Keep Remotive's historical numeric ID; namespace other providers
            # so their IDs cannot collide with Remotive IDs in tracking storage.
            "id": (
                _legacy_id(job["source_id"])
                if job["source"] == "remotive"
                else job["id"]
            ),
            "title": job["title"],
            "skills": job["skills"],
            "salary": job["salary"],
            "location": job["location"],
            # Keep the provider's original URL; URL canonicalization is only
            # used internally by deduplication and never changes this value.
            "job_url": job["job_url"],
        }
        for job in provider_jobs
    ]
