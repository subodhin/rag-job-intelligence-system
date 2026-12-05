import requests

from app.providers.base import JobProvider


class RemotiveProvider(JobProvider):

    API_URL = "https://remotive.com/api/remote-jobs"

    @property
    def source_name(self) -> str:
        return "remotive"

    def fetch_jobs(self, search: str | None = None) -> list[dict]:

        params = {}

        if search:
            params["search"] = search

        response = requests.get(
            self.API_URL,
            params=params,
            timeout=20
        )

        response.raise_for_status()

        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Unexpected Remotive API response: expected an object")

        jobs = data.get("jobs", [])
        if not isinstance(jobs, list):
            raise ValueError("Unexpected Remotive API response: expected a jobs list")

        return jobs
