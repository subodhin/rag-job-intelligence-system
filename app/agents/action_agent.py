import json

from app.tools.tool_router import select_tool, execute_tool


def get_previous_jobs(user_context):

    if not isinstance(user_context, dict):
        return []

    conversation = user_context.get(
        "conversation",
        []
    )

    if not isinstance(conversation, list):
        return []

    for message in reversed(conversation):

        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue

        try:
            response = json.loads(
                message.get("content", "")
            )

            if isinstance(response, dict) and response.get("agent") == "search_agent":
                results = response.get("results", [])
                return [job for job in results if isinstance(job, dict)] if isinstance(results, list) else []

        except (json.JSONDecodeError, TypeError):
            continue

    return []


def resolve_job(query: str, jobs):

    if not isinstance(query, str) or not isinstance(jobs, list):
        return None

    query_lower = query.lower()

    if not jobs:
        return None

    # "first job", "first one"
    if "first" in query_lower:
        return jobs[0]

    # "second job", "second one", "job 2"
    if (
        "second" in query_lower
        or "job 2" in query_lower
    ):
        if len(jobs) >= 2:
            return jobs[1]

    # "third job", "third one", "job 3"
    if (
        "third" in query_lower
        or "job 3" in query_lower
    ):
        if len(jobs) >= 3:
            return jobs[2]

    # "this job", "this one"
    if (
        "this job" in query_lower
        or "this one" in query_lower
    ):
        return jobs[0]

    return None


def handle_job_action(query: str, user_context=None):

    if not isinstance(query, str) or not query.strip():
        return {"intent": "job_action", "agent": "action_agent", "error": "A job action is required."}

    if not isinstance(user_context, dict):
        user_context = {}

    print("------ Job Action Agent -----")
    print("Action Query:", query)

    user = user_context.get("user", {})
    user = user if isinstance(user, dict) else {}

    user_id = user.get("user_id")

    # ---------------------------------------
    # Select action tool
    # ---------------------------------------

    tool_name = select_tool(
        "job_action",
        query
    )

    print(
        "Selected action tool:",
        tool_name
    )

    if tool_name is None:
        return {
            "intent": "job_action",
            "agent": "action_agent",
            "error": "Could not determine job action"
        }

    # ---------------------------------------
    # Get saved jobs
    # ---------------------------------------

    if tool_name == "get_saved_jobs":

        if not user_id:
            return {
                "intent": "job_action",
                "agent": "action_agent",
                "tool": tool_name,
                "error": "User ID is required.",
            }

        try:
            result = execute_tool(tool_name, query, user_id=user_id)
        except Exception:
            return {
                "intent": "job_action",
                "agent": "action_agent",
                "tool": tool_name,
                "error": "Could not retrieve saved jobs.",
            }

        return {
            "intent": "job_action",
            "agent": "action_agent",
            "tool": tool_name,
            "results": result
        }

    # ---------------------------------------
    # Get previous search results
    # ---------------------------------------

    jobs = get_previous_jobs(
        user_context
    )

    print(
        "Previous search jobs:",
        len(jobs)
    )

    # ---------------------------------------
    # Resolve referenced job
    # ---------------------------------------

    job = resolve_job(
        query,
        jobs
    )

    if job is None:

        return {
            "intent": "job_action",
            "agent": "action_agent",
            "tool": tool_name,
            "error": (
                "Could not identify the job. "
                "Please specify the job number or title."
            )
        }

    required_fields = ("id",) if tool_name == "track_job" else ("id", "title", "job_url")
    if any(not job.get(field) for field in required_fields):
        return {
            "intent": "job_action",
            "agent": "action_agent",
            "tool": tool_name,
            "error": "The selected job is missing required information.",
        }

    if not user_id:
        return {
            "intent": "job_action",
            "agent": "action_agent",
            "tool": tool_name,
            "error": "User ID is required.",
        }

    print(
        "Resolved Job:",
        job.get("id"),
        job.get("title")
    )

    # ---------------------------------------
    # Execute action
    # ---------------------------------------

    try:
        result = execute_tool(
            tool_name,
            query,
            user_id=user_id,
            job=job
        )
    except Exception:
        return {
            "intent": "job_action",
            "agent": "action_agent",
            "tool": tool_name,
            "job": job,
            "error": "Could not complete the job action.",
        }

    return {
        "intent": "job_action",
        "agent": "action_agent",
        "tool": tool_name,
        "job": job,
        "result": result
    }
