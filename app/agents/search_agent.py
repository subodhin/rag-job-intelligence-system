import os
import json
import requests

from dotenv import load_dotenv
from app.services.data_service import search_jobs_by_filters


load_dotenv()


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def handle_job_search(query: str, user_context=None):

    empty_filters = {"title": None, "skills": [], "location": None}
    if not isinstance(query, str) or not query.strip():
        return {
            "intent": "job_search",
            "agent": "search_agent",
            "filters": empty_filters,
            "results": [],
            "error": "A search query is required.",
        }

    if not isinstance(user_context, dict):
        user_context = {}

    print("------ Job Search Agent!-----")

    # ---------------------------------------
    # Extract persistent context
    # ---------------------------------------

    profile = user_context.get("profile") or {}
    preferences = user_context.get("preferences") or {}
    conversation = user_context.get("conversation") or []
    profile = profile if isinstance(profile, dict) else {}
    preferences = preferences if isinstance(preferences, dict) else {}
    conversation = conversation if isinstance(conversation, list) else []

    conversation = [message for message in conversation[-6:] if isinstance(message, dict)]

    # Convert conversation into readable text
    conversation_text = "\n".join(
        f"{message.get('role', '').upper()}: {message.get('content', '')}"
        for message in conversation
    )

    # ---------------------------------------
    # Build context-aware planner prompt
    # ---------------------------------------

    prompt = f"""
You are a job-search query planner.

Your job is to convert the CURRENT USER QUERY into search filters.

You MUST use the user's profile, preferences, and previous
conversation when the current query is vague or is a follow-up.

USER PROFILE:
Target Role: {profile.get("target_role")}
Experience Level: {profile.get("experience_level")}
Skills: {profile.get("skills")}

USER PREFERENCES:
Remote Only: {preferences.get("remote_only")}
Preferred Locations: {preferences.get("preferred_locations")}
Preferred Skills: {preferences.get("preferred_skills")}

PREVIOUS CONVERSATION:
{conversation_text}

CURRENT USER QUERY:
{query}


IMPORTANT EXAMPLE:

Previous conversation:
USER: Find me remote AI Engineer jobs.

Current query:
Show me some jobs

The current query is a follow-up to the previous request.

Therefore the correct filters are:

{{
    "title": "AI Engineer",
    "skills": ["Python", "RAG"],
    "location": "remote"
}}


Now determine the filters for the ACTUAL current query.

Return ONLY a JSON OBJECT.

The JSON must have exactly these fields:

{{
    "title": null,
    "skills": [],
    "location": null
}}

Rules:

- If the current query is vague, use the previous conversation.
- Use the target role from the profile when appropriate.
- Use relevant preferred skills.
- If Remote Only is true, use "remote" as the location.
- A job role belongs in "title".
- Technical skills belong in "skills".
- Never return a JSON array.
- Never return [] as the entire response.
- Never return markdown.
- Never return an explanation.
"""

    # ---------------------------------------
    # Debug: show planner prompt
    # ---------------------------------------

    # ---------------------------------------
    # Call Groq
    # ---------------------------------------

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return {
            "intent": "job_search",
            "agent": "search_agent",
            "filters": empty_filters,
            "results": [],
            "error": "Job search is temporarily unavailable.",
        }

    try:
        response = requests.post(
        GROQ_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        json={
            "model": "openai/gpt-oss-20b",
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0
        },
        timeout=30
        )
        response.raise_for_status()
        data = response.json()
        raw_response = data["choices"][0]["message"]["content"].strip()
        filters = json.loads(raw_response)
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        return {
            "intent": "job_search",
            "agent": "search_agent",
            "filters": empty_filters,
            "results": [],
            "error": "Job search is temporarily unavailable.",
        }

    if not isinstance(filters, dict):
        filters = empty_filters
    else:
        title = filters.get("title")
        location = filters.get("location")
        skills = filters.get("skills")
        filters = {
            "title": title if isinstance(title, str) else None,
            "skills": [skill for skill in skills if isinstance(skill, str) and skill.strip()]
            if isinstance(skills, list) else [],
            "location": location if isinstance(location, str) else None,
        }

    # ---------------------------------------
    # Debug derived filters
    # ---------------------------------------

    # ---------------------------------------
    # Search jobs
    # ---------------------------------------

    try:
        jobs = search_jobs_by_filters(filters)
        if not isinstance(jobs, list) or any(not isinstance(job, dict) for job in jobs):
            raise TypeError("Job search returned an invalid result")
    except Exception:
        return {
            "intent": "job_search",
            "agent": "search_agent",
            "filters": filters,
            "results": [],
            "error": "Job search is temporarily unavailable.",
        }

    # ---------------------------------------
    # Return agent response
    # ---------------------------------------

    return {
        "intent": "job_search",
        "agent": "search_agent",
        "filters": filters,
        "results": jobs
    }
