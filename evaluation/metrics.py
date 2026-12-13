"""Small deterministic retrieval and answer evaluation helpers."""

from collections.abc import Sequence
from typing import Any


def _ids(values: Sequence[Any], name: str) -> list[Any]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ValueError(f"{name} must be a sequence of IDs")
    result = list(values)
    try:
        if any(value is None for value in result):
            raise ValueError(f"{name} IDs cannot be None")
        if len(set(result)) != len(result):
            raise ValueError(f"{name} IDs must be unique")
    except TypeError as exc:
        raise ValueError(f"{name} IDs must be hashable") from exc
    return result


def _k(k: int) -> int:
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("k must be a positive integer")
    return k


def recall_at_k(retrieved_ids: Sequence[Any], relevant_ids: Sequence[Any], k: int) -> float:
    retrieved, relevant, k = _ids(retrieved_ids, "retrieved"), _ids(relevant_ids, "relevant"), _k(k)
    return len(set(retrieved[:k]) & set(relevant)) / len(relevant) if relevant else 0.0


def precision_at_k(retrieved_ids: Sequence[Any], relevant_ids: Sequence[Any], k: int) -> float:
    retrieved, relevant, k = _ids(retrieved_ids, "retrieved"), set(_ids(relevant_ids, "relevant")), _k(k)
    top = retrieved[:k]
    return len(set(top) & relevant) / len(top) if top else 0.0


def mean_reciprocal_rank(retrieved_ids: Sequence[Any], relevant_ids: Sequence[Any]) -> float:
    retrieved, relevant = _ids(retrieved_ids, "retrieved"), set(_ids(relevant_ids, "relevant"))
    return next((1.0 / rank for rank, value in enumerate(retrieved, 1) if value in relevant), 0.0)


def hit_rate_at_k(retrieved_ids: Sequence[Any], relevant_ids: Sequence[Any], k: int) -> float:
    retrieved, relevant, k = _ids(retrieved_ids, "retrieved"), set(_ids(relevant_ids, "relevant")), _k(k)
    return float(bool(set(retrieved[:k]) & relevant))


def evaluate_answer(answer: str, expected_facts: Sequence[str], citations: Sequence[Any], retrieved_ids: Sequence[Any]) -> dict[str, Any]:
    """Check simple fact substring coverage and citation IDs; not semantic groundedness."""
    if not isinstance(answer, str):
        raise ValueError("answer must be a string")
    facts = _ids(expected_facts, "expected facts")
    if any(not isinstance(fact, str) or not fact.strip() for fact in facts):
        raise ValueError("expected facts must be non-empty strings")
    retrieved = set(_ids(retrieved_ids, "retrieved"))
    if isinstance(citations, (str, bytes)) or not isinstance(citations, Sequence):
        raise ValueError("citations must be a sequence")
    cited = []
    for citation in citations:
        chunk_id = citation.get("chunk_index") if isinstance(citation, dict) else citation
        cited.append(chunk_id)
    cited = _ids(cited, "citation")
    found = [fact for fact in facts if fact.casefold() in answer.casefold()]
    return {
        "answer_non_empty": bool(answer.strip()),
        "facts_found": found,
        "fact_coverage": len(found) / len(facts) if facts else 0.0,
        "citations_valid": bool(cited) and all(chunk_id in retrieved for chunk_id in cited),
    }
