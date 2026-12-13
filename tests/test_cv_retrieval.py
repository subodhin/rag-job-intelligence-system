import asyncio
import math

import pytest
import requests
from fastapi import HTTPException
from langchain_core.documents import Document

from app import main
from app.models.schemas import CVSearchRequest
from app.services import cv_embeddings, cv_vector_store, embedding_service


VALID_VECTOR = [0.25] * 768


class EmbeddingResponse:
    def __init__(self, values):
        self.values = values

    def raise_for_status(self):
        pass

    def json(self):
        return {"embedding": {"values": self.values}}


def test_embedding_service_validates_dimension_and_finite_values(monkeypatch):
    monkeypatch.setattr(embedding_service, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        embedding_service.requests,
        "post",
        lambda *args, **kwargs: EmbeddingResponse(VALID_VECTOR),
    )
    assert len(embedding_service.create_embedding("resume text")) == 768

    monkeypatch.setattr(
        embedding_service.requests,
        "post",
        lambda *args, **kwargs: EmbeddingResponse([0.1]),
    )
    with pytest.raises(ValueError, match="Expected 768"):
        embedding_service.create_embedding("resume text")

    invalid = VALID_VECTOR.copy()
    invalid[4] = math.nan
    monkeypatch.setattr(
        embedding_service.requests,
        "post",
        lambda *args, **kwargs: EmbeddingResponse(invalid),
    )
    with pytest.raises(ValueError, match="finite numbers"):
        embedding_service.create_embedding("resume text")


def test_document_and_query_embeddings_share_model_dimensions_and_validate(monkeypatch):
    calls = []

    def embed(text, task_type):
        calls.append((text, task_type))
        return VALID_VECTOR

    monkeypatch.setattr(cv_embeddings, "create_embedding", embed)
    document = Document(page_content="resume text", metadata={"page": 1})

    embedded = cv_embeddings.embed_documents([document])
    query_vector = cv_embeddings.embed_query("Python experience")

    assert len(embedded[0]["vector"]) == len(query_vector) == 768
    assert calls == [
        ("resume text", "RETRIEVAL_DOCUMENT"),
        ("Python experience", "RETRIEVAL_QUERY"),
    ]

    monkeypatch.setattr(cv_embeddings, "create_embedding", lambda *args, **kwargs: [float("inf")] * 768)
    with pytest.raises(ValueError, match="finite numbers"):
        cv_embeddings.embed_query("query")


def test_embedding_service_failure_is_wrapped(monkeypatch):
    monkeypatch.setattr(embedding_service, "GEMINI_API_KEY", "test-key")

    def fail(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr(embedding_service.requests, "post", fail)
    with pytest.raises(RuntimeError, match="Embedding service request failed"):
        embedding_service.create_embedding("query")


def test_store_validates_all_vectors_before_qdrant(monkeypatch):
    class Client:
        def upsert(self, **kwargs):
            pytest.fail("invalid vectors must not be sent to Qdrant")

    monkeypatch.setattr(cv_vector_store, "client", Client())
    document = Document(page_content="resume text", metadata={"page": 2})

    with pytest.raises(ValueError, match="Expected 768"):
        cv_vector_store.store_cv_embeddings(
            "cv-a", "user-a", [{"document": document, "vector": [0.1]}]
        )


def test_store_preserves_document_metadata(monkeypatch):
    observed = {}

    class Client:
        def upsert(self, **kwargs):
            observed.update(kwargs)

    monkeypatch.setattr(cv_vector_store, "client", Client())
    document = Document(page_content="resume text", metadata={"page": 4, "source": "cv.pdf"})

    assert cv_vector_store.store_cv_embeddings(
        "cv-a", "user-a", [{"document": document, "vector": VALID_VECTOR}]
    ) == 1
    payload = observed["points"][0].payload
    assert payload["cv_id"] == "cv-a"
    assert payload["user_id"] == "user-a"
    assert payload["text"] == "resume text"
    assert payload["page"] == 4


def test_search_applies_both_filters_and_returns_empty_results(monkeypatch):
    observed = {}

    class Result:
        points = []

    class Client:
        def query_points(self, **kwargs):
            observed.update(kwargs)
            return Result()

    monkeypatch.setattr(cv_vector_store, "client", Client())

    assert cv_vector_store.search_cv("cv-a", "user-a", VALID_VECTOR) == []
    conditions = observed["query_filter"]["must"]
    assert {item["key"]: item["match"]["value"] for item in conditions} == {
        "cv_id": "cv-a",
        "user_id": "user-a",
    }


def test_search_rejects_dimension_mismatch_and_wraps_qdrant_failure(monkeypatch):
    class Client:
        def query_points(self, **kwargs):
            raise RuntimeError("qdrant unavailable")

    monkeypatch.setattr(cv_vector_store, "client", Client())
    with pytest.raises(ValueError, match="Expected 768"):
        cv_vector_store.search_cv("cv-a", "user-a", [0.1])
    with pytest.raises(RuntimeError, match="CV vector search failed"):
        cv_vector_store.search_cv("cv-a", "user-a", VALID_VECTOR)


def test_cv_search_preserves_empty_success_response(monkeypatch):
    monkeypatch.setattr(main, "embed_query", lambda query: VALID_VECTOR)
    monkeypatch.setattr(main, "search_cv", lambda *args, **kwargs: [])

    response = asyncio.run(main.cv_search(
        CVSearchRequest(cv_id="cv-a", query="skills"),
        {"user_id": "user-a"},
    ))

    assert response == {"cv_id": "cv-a", "query": "skills", "results": []}


@pytest.mark.parametrize("failure", ["embedding", "qdrant"])
def test_cv_search_returns_predictable_service_failure(monkeypatch, failure):
    if failure == "embedding":
        monkeypatch.setattr(main, "embed_query", lambda query: (_ for _ in ()).throw(RuntimeError("provider detail")))
    else:
        monkeypatch.setattr(main, "embed_query", lambda query: VALID_VECTOR)
        monkeypatch.setattr(main, "search_cv", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("qdrant detail")))

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(main.cv_search(
            CVSearchRequest(cv_id="cv-a", query="skills"),
            {"user_id": "user-a"},
        ))

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "CV search is temporarily unavailable."
