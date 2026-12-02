
import requests

REMOTIVE_URL = "https://remotive.com/api/remote-jobs"


def get_jobs(search: str | None = None):

    params = {}

    if search:
        params["search"] = search

    response = requests.get(
        REMOTIVE_URL,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    data = response.json()

    normalized_jobs = []

    for job in data.get("jobs", []):

        normalized_jobs.append({
            "id": job["id"],
            "title": job["title"],
            "skills": job.get("tags", []),
            "salary": job.get("salary"),
            "location": job.get("candidate_required_location"),
            "job_url": job.get("url")
        })

    return normalized_jobs