import logging

from app.agents.search_agent import handle_job_search
from app.agents.insights_agent import handle_insight_search
from app.agents.action_agent import handle_job_action
from app.agents.skill_gap_agent import handle_skill_gap_analysis

logger = logging.getLogger(__name__)


def route_request(intent: str, query: str, user_context=None):
    if isinstance(intent, dict):
        intent = intent.get("intent")

    if not isinstance(intent, str) or not isinstance(query, str) or not query.strip():
        return {"error": "Invalid routing input"}

    intent = intent.strip()
    if intent == "general_conversation":
        return {
            "intent": "general_conversation",
            "message": "Hello! I can help you find jobs, analyse skills, explore job market insights, or manage saved jobs.",
        }

    if intent == "unknown":
        return {"message": "Please ask a job-related question."}

    handlers = {
        "job_search": lambda: handle_job_search(query, user_context),
        "market_insights": lambda: handle_insight_search(query),
        "job_action": lambda: handle_job_action(query, user_context),
        "skill_gap_analysis": lambda: handle_skill_gap_analysis(query, user_context),
    }
    handler = handlers.get(intent)
    if handler is None:
        return {"error": "Unknown intent"}

    try:
        return handler()
    except Exception:
        logger.exception("Request routing failed for intent %s", intent)
        return {"error": "Request could not be processed"}
