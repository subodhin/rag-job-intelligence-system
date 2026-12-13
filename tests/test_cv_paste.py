import asyncio
import json
import re
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from langchain_core.documents import Document
from pydantic import ValidationError

from app import main
from app.models.schemas import CVPasteRequest, CVSearchRequest
from app.services import cv_graph, cv_vector_store


VALID_VECTOR = [0.1] * 768


def invoke_paste(text, user_id="session-user"):
    return asyncio.run(main.paste_cv(
        CVPasteRequest(text=text),
        {"user_id": user_id},
    ))


def test_paste_cv_chunks_embeds_and_returns_compatible_response(monkeypatch):
    observed = {}
    text = "Python and data engineering experience. " * 60

    def embed_documents(chunks):
        observed["chunks"] = chunks
        return [{"document": chunk, "vector": VALID_VECTOR} for chunk in chunks]

    def store(cv_id, user_id, chunks, source_type=None):
        observed.update(cv_id=cv_id, user_id=user_id, source_type=source_type, stored_chunks=chunks)
        return len(chunks)

    monkeypatch.setattr(main, "embed_documents", embed_documents)
    monkeypatch.setattr(main, "ensure_cv_collection", lambda: None)
    monkeypatch.setattr(main, "store_cv_embeddings", store)

    response = invoke_paste(f"  {text}  ")

    assert re.fullmatch(r"cv_[0-9a-f]{8}", response["cv_id"])
    assert response["filename"] == "Pasted CV text"
    assert response["pages"] == 0
    assert response["chunks"] > 1
    assert response["embeddings"] == response["chunks"]
    assert response["status"] == "stored"
    assert response["source_type"] == "pasted_text"
    assert observed["cv_id"] == response["cv_id"]
    assert observed["user_id"] == "session-user"
    assert observed["source_type"] == "pasted_text"
    assert all(chunk.metadata["page"] is None for chunk in observed["chunks"])
    assert all(chunk.page_content.strip() for chunk in observed["chunks"])


def test_paste_cv_rejects_empty_and_whitespace_text():
    with pytest.raises(ValidationError):
        CVPasteRequest(text="")

    with pytest.raises(HTTPException) as exc_info:
        invoke_paste(" \n\t ")
    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == "Pasted CV text cannot be empty."


def test_paste_cv_enforces_maximum_length():
    with pytest.raises(ValidationError):
        CVPasteRequest(text="x" * 50001)


def test_paste_cv_returns_predictable_embedding_failure(monkeypatch):
    monkeypatch.setattr(main, "embed_documents", lambda _: (_ for _ in ()).throw(RuntimeError("Gemini unavailable")))

    with pytest.raises(HTTPException) as exc_info:
        invoke_paste("CV content")
    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "Pasted CV processing is temporarily unavailable."


def test_paste_cv_returns_predictable_qdrant_failure(monkeypatch):
    monkeypatch.setattr(main, "embed_documents", lambda docs: [{"document": doc, "vector": VALID_VECTOR} for doc in docs])
    monkeypatch.setattr(main, "ensure_cv_collection", lambda: None)
    monkeypatch.setattr(main, "store_cv_embeddings", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("Qdrant unavailable")))

    with pytest.raises(HTTPException) as exc_info:
        invoke_paste("CV content")
    assert exc_info.value.status_code == 503


def test_pasted_source_type_and_user_cv_ids_are_stored_in_qdrant_payload(monkeypatch):
    observed = {}

    class Client:
        def upsert(self, **kwargs):
            observed.update(kwargs)

    monkeypatch.setattr(cv_vector_store, "client", Client())
    document = Document("CV experience", metadata={"page": None, "source_type": "pasted_text"})

    assert cv_vector_store.store_cv_embeddings(
        "cv-pasted", "user-a", [{"document": document, "vector": VALID_VECTOR}],
        source_type="pasted_text",
    ) == 1
    payload = observed["points"][0].payload
    assert payload["cv_id"] == "cv-pasted"
    assert payload["user_id"] == "user-a"
    assert payload["source_type"] == "pasted_text"
    assert payload["page"] is None


def test_pasted_cv_can_be_retrieved_and_answered_with_chunk_citation(monkeypatch):
    cv_graph.get_cv_graph.cache_clear()
    observed = {}

    class Client:
        def query_points(self, **kwargs):
            observed.update(kwargs)
            return SimpleNamespace(points=[SimpleNamespace(
                payload={
                    "cv_id": "cv-pasted",
                    "user_id": "user-a",
                    "source_type": "pasted_text",
                    "text": "Built internal Python services.",
                    "page": None,
                    "chunk_index": 3,
                },
                score=0.8,
            )])

    monkeypatch.setattr(cv_vector_store, "client", Client())
    monkeypatch.setattr(cv_graph, "embed_query", lambda _: VALID_VECTOR)
    monkeypatch.setattr(cv_graph, "generate_response", lambda _: json.dumps({
        "answer": "You built internal Python services.",
        "citation_chunk_indices": [3],
    }))

    result = asyncio.run(main.cv_ask(
        CVSearchRequest(cv_id="cv-pasted", query="What did I build?"),
        {"user_id": "user-a"},
    ))
    cv_graph.get_cv_graph.cache_clear()

    assert result["has_relevant_context"] is True
    assert result["citations"] == [{
        "page": None,
        "chunk_index": 3,
        "source_type": "pasted_text",
        "text": "Built internal Python services.",
    }]
    assert {
        item["key"]: item["match"]["value"]
        for item in observed["query_filter"]["must"]
    } == {"cv_id": "cv-pasted", "user_id": "user-a"}
