"""Run the labelled retrieval benchmark against the configured CV Qdrant collection."""

import argparse
import hashlib
import json
import logging
import math
from pathlib import Path
import time
from typing import Any

from app.services.cv_embeddings import embed_query
from app.services.cv_vector_store import COLLECTION_NAME, client, search_cv
from evaluation.metrics import hit_rate_at_k, mean_reciprocal_rank, precision_at_k, recall_at_k

logger = logging.getLogger(__name__)


def _safe_id(identifier: str) -> str:
    """Return a stable, non-reversible identifier for diagnostic logs."""
    return hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:10]


def _validate_identifier(identifier: str, label: str) -> None:
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError(f"{label} is required")
    normalized = identifier.strip().casefold().replace("-", "_").replace(" ", "_")
    if normalized.startswith(("your_", "placeholder_")) or normalized in {
        "test_cv_id", "test_user_id", "example_cv_id", "example_user_id",
    }:
        raise ValueError(f"{label} appears to be a placeholder value")


def _count_matching_records(cv_id: str, user_id: str) -> int:
    """Count records scoped to the exact CV and owner IDs used for retrieval."""
    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter={"must": [
            {"key": "cv_id", "match": {"value": cv_id}},
            {"key": "user_id", "match": {"value": user_id}},
        ]},
        exact=True,
    )
    count = getattr(result, "count", None)
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise RuntimeError("Qdrant record diagnostic returned an invalid count")
    return count


def evaluate(cv_id: str, user_id: str, k: int, dataset_path: Path) -> dict[str, Any]:
    _validate_identifier(cv_id, "CV ID")
    _validate_identifier(user_id, "User ID")
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("K must be a positive integer")
    try:
        dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
        questions = dataset["questions"]
        if not isinstance(questions, list):
            raise ValueError("questions must be a list")
    except Exception as exc:
        logger.error("Dataset loading failed (%s)", type(exc).__name__)
        raise RuntimeError("Evaluation dataset could not be loaded or is invalid") from exc

    logger.info(
        "Evaluation started: cv_id_hash=%s k=%d questions=%d dataset=%s",
        _safe_id(cv_id), k, len(questions), dataset_path.name,
    )
    rows = []
    all_retrievals_empty = True
    for number, item in enumerate(questions, 1):
        embedding_started = time.perf_counter()
        logger.info("Question %d: embedding generation started", number)
        try:
            vector = embed_query(item["question"])
        except Exception as exc:
            logger.error("Question %d: embedding generation failed (%s)", number, type(exc).__name__)
            raise RuntimeError(f"Embedding generation failed for question {number}") from exc
        embedding_duration = time.perf_counter() - embedding_started
        try:
            dimensions = len(vector)
        except TypeError as exc:
            logger.error("Question %d: embedding generation failed (invalid vector)", number)
            raise RuntimeError(f"Embedding generation returned invalid vector for question {number}") from exc
        logger.info(
            "Question %d: embedding generation completed dimensions=%d duration_seconds=%.4f",
            number, dimensions, embedding_duration,
        )

        retrieval_started = time.perf_counter()
        logger.info(
            "Question %d: Qdrant retrieval started cv_scoped_filter=true user_scoped_filter=true",
            number,
        )
        try:
            points = search_cv(cv_id, user_id, vector, top_k=k)
        except Exception as exc:
            logger.error("Question %d: Qdrant retrieval failed (%s)", number, type(exc).__name__)
            raise RuntimeError(f"Qdrant retrieval failed for question {number}") from exc
        retrieval_duration = time.perf_counter() - retrieval_started
        ids = []
        scores = []
        for point in points:
            payload = getattr(point, "payload", None)
            chunk_id = payload.get("chunk_index") if isinstance(payload, dict) else None
            if isinstance(chunk_id, bool) or not isinstance(chunk_id, int) or chunk_id < 0:
                logger.error("Question %d: Qdrant retrieval returned invalid chunk metadata", number)
                raise RuntimeError(f"Qdrant retrieval returned invalid chunk metadata for question {number}")
            ids.append(chunk_id)
            score = getattr(point, "score", None)
            if isinstance(score, (int, float)) and not isinstance(score, bool) and math.isfinite(score):
                scores.append(float(score))
            else:
                scores.append(None)
        logger.info(
            "Question %d: Qdrant retrieval completed chunks=%d chunk_ids=%s similarity_scores=%s duration_seconds=%.4f",
            number, len(ids), ids, scores, retrieval_duration,
        )
        relevant = item["relevant_chunk_ids"]
        if ids:
            all_retrievals_empty = False
            if not set(ids).intersection(relevant):
                logger.warning(
                    "Question %d: retrieval succeeded, but expected chunk IDs were not found",
                    number,
                )
        try:
            row_metrics = {
                "recall_at_k": recall_at_k(ids, relevant, k),
                "precision_at_k": precision_at_k(ids, relevant, k),
                "mrr": mean_reciprocal_rank(ids, relevant),
                "hit_rate_at_k": hit_rate_at_k(ids, relevant, k),
            }
        except Exception as exc:
            logger.error("Question %d: metric calculation failed (%s)", number, type(exc).__name__)
            raise RuntimeError(f"Metric calculation failed for question {number}") from exc
        logger.info(
            "Question %d metrics: Recall@%d=%.4f Precision@%d=%.4f MRR=%.4f Hit Rate@%d=%.4f",
            number, k, row_metrics["recall_at_k"], k, row_metrics["precision_at_k"],
            row_metrics["mrr"], k, row_metrics["hit_rate_at_k"],
        )
        rows.append({
            "question": item["question"], "category": item["category"],
            "retrieved_chunk_ids": ids, "metrics": row_metrics,
        })
    if questions and all_retrievals_empty:
        logger.warning(
            "Qdrant returned zero chunks for every evaluation question; CV/user filters may not match indexed records. Checking records with both supplied filters"
        )
        try:
            matching_count = _count_matching_records(cv_id, user_id)
        except Exception as exc:
            logger.warning("Indexed record diagnostic failed (%s)", type(exc).__name__)
        else:
            if matching_count == 0:
                logger.warning("No matching indexed CV records were found for the supplied CV ID and user ID")
            else:
                logger.warning(
                    "Matching CV records exist (%d), but semantic retrieval returned no results",
                    matching_count,
                )
    averages = {
        name: (sum(row["metrics"][name] for row in rows) / len(rows) if rows else 0.0)
        for name in ("recall_at_k", "precision_at_k", "mrr", "hit_rate_at_k")
    }
    logger.info("Evaluation average metrics across %d questions: %s", len(rows), averages)
    return {"cv_id": cv_id, "k": k, "question_count": len(rows), "results": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cv-id", required=True)
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--dataset", type=Path, default=Path(__file__).parent / "datasets/cv_rag_eval.json")
    parser.add_argument("--verbose", action="store_true", help="Show detailed evaluation diagnostics")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        report = evaluate(args.cv_id, args.user_id, args.k, args.dataset)
    except Exception as exc:
        parser.exit(1, f"Evaluation unavailable or invalid: {type(exc).__name__}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
