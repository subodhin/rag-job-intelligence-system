import json
import logging
import os
import re
import time

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

GREETINGS = {
    "hi",
    "hello",
    "hey",
    "good morning",
    "good afternoon",
    "good evening",
    "howdy",
}


def is_greeting(query: str) -> bool:
    """Recognize short greetings and common conversational salutations."""
    if not isinstance(query, str):
        return False

    normalized = re.sub(r"[^\w\s]", "", query.lower()).strip()
    normalized = re.sub(r"\s+", " ", normalized)
    if normalized in GREETINGS:
        return True

    # Common natural extensions: "hey there", "hi, how are you?", etc.
    return bool(re.fullmatch(
        r"(?:hi|hello|hey|howdy)(?:\s+(?:there|everyone| all|\w+))?"
        r"(?:\s+(?:how are you|how are things|whats up))?",
        normalized,
    ))


load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-20b"
MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 0.25
VALID_INTENTS = [
    "job_search",
    "market_insights",
    "skill_gap_analysis",
    "job_action",
    "general_conversation",
]
TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}


def _unknown_intent():
    return {"intent": "unknown"}


def detect_intent_groq(query: str):
    if not GROQ_API_KEY:
        logger.warning("Intent detection unavailable: Groq API key is not configured")
        return _unknown_intent()

    if is_greeting(query):
        return {"intent": "general_conversation"}

    prompt = f"""
You are an intent classifier for an AI job assistant.

Classify the user query into exactly ONE of these intents:

1. job_search
   Find jobs, search for job opportunities, or filter jobs.

2. market_insights
   Analyse general job market trends, salary trends, and
   in-demand skills across the job market.

3. skill_gap_analysis
   Analyse the user's skills, identify missing skills,
   compare their profile against a target role, or
   recommend skills they should improve or learn.

4. job_action
   Save, bookmark, apply, or manage existing jobs.

5. general_conversation
   Greetings, thanks, small talk, or other conversational queries
   that do not request job assistance.

EXAMPLES:

Find Python developer jobs
job_search

Find remote AI Engineer jobs
job_search

Find jobs similar to AI Engineer
job_search

What skills are most in demand?
market_insights

What are the salary trends?
market_insights

Which technologies are trending in the job market?
market_insights

Analyse my skill gaps
skill_gap_analysis

What skills am I missing for AI Engineer roles?
skill_gap_analysis

Compare my skills against AI Engineer requirements
skill_gap_analysis

What should I learn to become an AI Engineer?
skill_gap_analysis

How can I improve my profile for AI Engineer jobs?
skill_gap_analysis

Save this job
job_action

Bookmark this job
job_action

Mark this job as applied
job_action

Show my saved jobs
job_action

Hello, how are you?
general_conversation

Thanks!
general_conversation

CLASSIFICATION RULES:

- Personal skill assessment belongs to skill_gap_analysis.
- General market trends belong to market_insights.
- Finding job opportunities belongs to job_search.
- Managing saved or applied jobs belongs to job_action.
- Non-job conversation belongs to general_conversation.
- Return exactly one intent.
- Do not provide explanations.

USER QUERY:
{query}

Return ONLY valid JSON:

{{
    "intent": "job_search"
}}
"""

    request_body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    for attempt in range(MAX_ATTEMPTS):
        try:
            response = requests.post(
                GROQ_URL,
                headers={
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "Content-Type": "application/json",
                },
                json=request_body,
                timeout=15,
            )
            if response.status_code in TRANSIENT_STATUS_CODES:
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
                    continue
                logger.warning("Intent detection failed after transient API responses")
                return _unknown_intent()
            response.raise_for_status()
            data = response.json()
            raw_response = data["choices"][0]["message"]["content"]
            result = json.loads(raw_response)
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt < MAX_ATTEMPTS - 1:
                time.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
                continue
            logger.warning("Intent detection failed after transient request errors: %s", type(exc).__name__)
            return _unknown_intent()
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            logger.warning("Intent detection failed due to an API or response parsing error")
            return _unknown_intent()

        intent = result.get("intent", "unknown")
        if intent not in VALID_INTENTS:
            return _unknown_intent()
        return {"intent": intent}

    return _unknown_intent()
