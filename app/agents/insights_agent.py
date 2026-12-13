
from app.services.data_service import generate_insights


def handle_insight_search(query: str):

    if not isinstance(query, str) or not query.strip():
        return {
            "intent": "market_insights",
            "agent": "insight_agent",
            "error": "A market-insights query is required.",
        }

    print("------ insight Agent!-----")

    # 1. Determine market category
    category = "ai" if any(
        keyword in query.lower()
        for keyword in [
            "ai",
            "artificial intelligence",
            "llm",
            "machine learning",
            "agentic"
        ]
    ) else "general"

    # 2. Generate insights
    try:
        generated_insights = generate_insights(category)
    except Exception:
        return {
            "intent": "market_insights",
            "agent": "insight_agent",
            "error": "Market insights are temporarily unavailable.",
        }

    if not isinstance(generated_insights, dict):
        return {
            "intent": "market_insights",
            "agent": "insight_agent",
            "error": "Market insights are temporarily unavailable.",
        }

    # 3. Return response
    return {
        "intent": "market_insights",
        "agent": "insight_agent",
        "results": generated_insights
    }
