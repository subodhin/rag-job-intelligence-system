
from app.services.data_service import generate_insights


def handle_insight_search(query: str):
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
    generated_insights = generate_insights(category)

    # 3. Return response
    return {
        "intent": "market_insights",
        "agent": "insight_agent",
        "results": generated_insights
    }
