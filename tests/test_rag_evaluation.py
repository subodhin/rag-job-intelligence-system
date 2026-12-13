import json
from types import SimpleNamespace

import pytest

from evaluation import evaluate_retrieval, metrics


def test_retrieval_metrics():
    retrieved, relevant = [8, 3, 9], [3, 9]
    assert metrics.recall_at_k(retrieved, relevant, 2) == 0.5
    assert metrics.precision_at_k(retrieved, relevant, 2) == 0.5
    assert metrics.mean_reciprocal_rank(retrieved, relevant) == 0.5
    assert metrics.hit_rate_at_k(retrieved, relevant, 2) == 1.0


def test_empty_and_missing_relevance():
    assert metrics.recall_at_k([], [1], 3) == 0
    assert metrics.precision_at_k([], [1], 3) == 0
    assert metrics.mean_reciprocal_rank([], [1]) == 0
    assert metrics.hit_rate_at_k([], [1], 3) == 0
    assert metrics.recall_at_k([1], [], 3) == 0
    assert metrics.hit_rate_at_k([1], [], 3) == 0


@pytest.mark.parametrize("args", [([1], [1], 0), ([1], "1", 2), ([1, 1], [1], 2), ([None], [1], 2)])
def test_invalid_metric_inputs(args):
    with pytest.raises(ValueError):
        metrics.recall_at_k(*args)


def test_answer_fact_and_reference_checks():
    result = metrics.evaluate_answer("Python and AWS experience", ["Python", "AWS", "FastAPI"], [{"chunk_index": 2}], [2, 4])
    assert result == {"answer_non_empty": True, "facts_found": ["Python", "AWS"], "fact_coverage": 2 / 3, "citations_valid": True}
    assert not metrics.evaluate_answer(" ", [], [8], [2])["citations_valid"]


def test_runner_reuses_embedding_and_search_services(monkeypatch, tmp_path):
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps({"questions": [{"question": "Q", "category": "skills", "relevant_chunk_ids": [2]}]}))
    monkeypatch.setattr(evaluate_retrieval, "embed_query", lambda query: [0.1] * 768)
    monkeypatch.setattr(evaluate_retrieval, "search_cv", lambda *a, **kw: [SimpleNamespace(payload={"chunk_index": 2})])
    report = evaluate_retrieval.evaluate("cv", "user", 1, dataset)
    assert report["results"][0]["metrics"]["recall_at_k"] == 1


@pytest.mark.parametrize("field,value", [
    ("cv", "YOUR_TEST_CV_ID"), ("user", "YOUR_TEST_USER_ID"),
    ("cv", "TEST_CV_ID"), ("user", "TEST_USER_ID"),
])
def test_runner_rejects_placeholder_ids(field, value, tmp_path):
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps({"questions": []}))
    cv_id, user_id = (value, "real-user") if field == "cv" else ("real-cv", value)
    with pytest.raises(ValueError, match="placeholder"):
        evaluate_retrieval.evaluate(cv_id, user_id, 1, dataset)


@pytest.mark.parametrize("record_count,diagnostic", [
    (0, "No matching indexed CV records were found"),
    (4, "Matching CV records exist (4), but semantic retrieval returned no results"),
])
def test_zero_retrieval_diagnoses_with_both_exact_filters(monkeypatch, tmp_path, caplog, record_count, diagnostic):
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps({"questions": [
        {"question": "Q1", "category": "skills", "relevant_chunk_ids": [1]},
        {"question": "Q2", "category": "skills", "relevant_chunk_ids": [2]},
    ]}))
    monkeypatch.setattr(evaluate_retrieval, "embed_query", lambda _query: [0.1] * 3)
    monkeypatch.setattr(evaluate_retrieval, "search_cv", lambda *a, **kw: [])
    calls = []

    def count(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(count=record_count)

    monkeypatch.setattr(evaluate_retrieval.client, "count", count)
    with caplog.at_level("WARNING", logger=evaluate_retrieval.__name__):
        evaluate_retrieval.evaluate("private-cv", "private-user", 2, dataset)
    assert diagnostic in caplog.text
    assert "zero chunks for every evaluation question" in caplog.text
    assert len(calls) == 1
    assert calls[0]["count_filter"] == {"must": [
        {"key": "cv_id", "match": {"value": "private-cv"}},
        {"key": "user_id", "match": {"value": "private-user"}},
    ]}
    assert calls[0]["exact"] is True


def test_successful_retrieval_with_no_expected_chunk_id_is_distinguished(monkeypatch, tmp_path, caplog):
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps({"questions": [{"question": "Q", "category": "skills", "relevant_chunk_ids": [2]}]}))
    monkeypatch.setattr(evaluate_retrieval, "embed_query", lambda _query: [0.1] * 3)
    monkeypatch.setattr(evaluate_retrieval, "search_cv", lambda *a, **kw: [SimpleNamespace(payload={"chunk_index": 5})])
    with caplog.at_level("WARNING", logger=evaluate_retrieval.__name__):
        evaluate_retrieval.evaluate("cv", "user", 1, dataset)
    assert "retrieval succeeded, but expected chunk IDs were not found" in caplog.text
    assert "No matching indexed CV records" not in caplog.text


def test_verbose_diagnostics_cover_workflow_without_sensitive_values(monkeypatch, tmp_path, caplog):
    dataset = tmp_path / "private-name.json"
    dataset.write_text(json.dumps({"questions": [{"question": "synthetic question text", "category": "skills", "relevant_chunk_ids": [2]}]}))
    monkeypatch.setattr(evaluate_retrieval, "embed_query", lambda query: [0.1] * 3)
    monkeypatch.setattr(evaluate_retrieval, "search_cv", lambda *a, **kw: [SimpleNamespace(payload={"chunk_index": 2, "text": "private CV passage"}, score=0.75)])
    with caplog.at_level("INFO", logger=evaluate_retrieval.__name__):
        evaluate_retrieval.evaluate("sensitive-cv-id", "sensitive-user-id", 1, dataset)
    logs = caplog.text
    assert "Evaluation started" in logs
    assert "k=1" in logs and "questions=1" in logs and "private-name.json" in logs
    assert "embedding generation started" in logs and "dimensions=3" in logs and "duration_seconds=" in logs
    assert "Qdrant retrieval started" in logs and "cv_scoped_filter=true" in logs and "user_scoped_filter=true" in logs
    assert "chunk_ids=[2]" in logs and "similarity_scores=[0.75]" in logs
    assert "Recall@1" in logs and "average metrics" in logs
    for secret in ("sensitive-cv-id", "sensitive-user-id", "synthetic question text", "private CV passage", "0.1"):
        assert secret not in logs


def test_stage_errors_are_logged_without_exception_details(monkeypatch, tmp_path, caplog):
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps({"questions": [{"question": "Q", "category": "skills", "relevant_chunk_ids": [2]}]}))
    def failed_embedding(_question):
        raise RuntimeError("secret api-key-value")
    monkeypatch.setattr(evaluate_retrieval, "embed_query", failed_embedding)
    with caplog.at_level("ERROR", logger=evaluate_retrieval.__name__), pytest.raises(RuntimeError):
        evaluate_retrieval.evaluate("cv", "user", 1, dataset)
    assert "embedding generation failed" in caplog.text
    assert "secret api-key-value" not in caplog.text
