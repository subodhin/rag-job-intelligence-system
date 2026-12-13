import os
import math
from numbers import Real
import requests
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768

GEMINI_EMBEDDING_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/"
    f"models/{GEMINI_MODEL}:embedContent"
)


def validate_embedding(vector, expected_dimensions: int = EMBEDDING_DIMENSIONS) -> list:
    if not isinstance(vector, list) or len(vector) != expected_dimensions:
        actual = len(vector) if isinstance(vector, (list, tuple)) else "invalid"
        raise ValueError(
            f"Expected {expected_dimensions} embedding dimensions, got {actual}."
        )

    if any(
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not math.isfinite(value)
        for value in vector
    ):
        raise ValueError("Embedding values must be finite numbers.")

    return [float(value) for value in vector]


def create_embedding(text: str, task_type: str = "RETRIEVAL_QUERY") -> list:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Embedding text must be a non-empty string.")

    try:
        response = requests.post(
            GEMINI_EMBEDDING_URL,
            headers={
                "x-goog-api-key": GEMINI_API_KEY,
                "Content-Type": "application/json",
            },
            json={
                "model": f"models/{GEMINI_MODEL}",
                "content": {"parts": [{"text": text}]},
                "taskType": task_type,
                "outputDimensionality": EMBEDDING_DIMENSIONS,
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        vector = payload["embedding"]["values"]
    except requests.RequestException as exc:
        raise RuntimeError("Embedding service request failed.") from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ValueError("Embedding service returned an invalid response.") from exc

    return validate_embedding(vector)
