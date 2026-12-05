"""Adapter for Arbeitnow's public job board API.

API: https://www.arbeitnow.com/api/job-board-api
Documentation: https://www.arbeitnow.com/blog/job-board-api
The provider's terms request a backlink; commercial use requires contacting
Arbeitnow. Consumers should review those terms before deployment.
"""

from typing import Any

import requests

from app.providers.base import JobProvider


class ArbeitnowProvider(JobProvider):
    API_URL = "https://www.arbeitnow.com/api/job-board-api"

    @property
    def source_name(self) -> str:
        return "arbeitnow"

    def fetch_jobs(self, search: str | None = None) -> list[dict[str, Any]]:
        response = requests.get(self.API_URL, params={"page": 1}, timeout=20)
        response.raise_for_status()
        payload = response.json()

        if not isinstance(payload, dict) or not isinstance(payload.get("data", []), list):
            raise ValueError("Unexpected Arbeitnow API response: expected a data list")

        query = search.strip().casefold() if search else ""
        jobs = []
        for item in payload.get("data", []):
            if not isinstance(item, dict):
                continue
            tags = item.get("tags") or []
            if not isinstance(tags, list):
                tags = [tags] if isinstance(tags, str) else []
            job_types = item.get("job_types") or []
            if not isinstance(job_types, list):
                job_types = [job_types] if isinstance(job_types, str) else []

            job = {
                # These aliases are consumed by the shared normalizer.
                "id": item.get("slug"),
                "title": item.get("title"),
                "company_name": item.get("company_name"),
                "description": item.get("description"),
                "tags": tags,
                "salary": None,
                "location": item.get("location") or ("Remote" if item.get("remote") else None),
                # Keep the exact URL returned by Arbeitnow.
                "url": item.get("url"),
                "job_type": job_types,
                "posted_at": item.get("created_at"),
            }

            if query:
                searchable = " ".join(
                    str(value)
                    for value in (job["title"], job["company_name"], job["description"], *tags)
                    if value
                ).casefold()
                if query not in searchable:
                    continue
            jobs.append(job)

        return jobs
