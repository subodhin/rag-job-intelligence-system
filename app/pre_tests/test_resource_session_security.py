from fastapi.testclient import TestClient
import pytest

from app import main
from app.context import session_router


def client_for(monkeypatch, token_users):
    monkeypatch.setattr(
        session_router,
        "get_active_guest_session",
        lambda token: (
            {"session_id": token, "user_id": token_users[token], "expires_at": "future"}
            if token in token_users
            else None
        ),
    )
    return TestClient(main.app)


def test_cv_routes_require_session(monkeypatch):
    client = client_for(monkeypatch, {})

    upload = client.post(
        "/cv/upload",
        files={"file": ("cv.pdf", b"pdf", "application/pdf")},
    )
    search = client.post("/cv/search", json={"cv_id": "cv_abc", "query": "skills"})

    assert upload.status_code == 401
    assert search.status_code == 401


def test_cv_search_is_scoped_to_session_owner_and_ignores_client_user_id(monkeypatch):
    client = client_for(monkeypatch, {"guest-a-token": "guest-a"})
    observed = {}

    def search_cv(cv_id, user_id, query_vector, top_k=3):
        observed.update(cv_id=cv_id, user_id=user_id, top_k=top_k)
        return []

    monkeypatch.setattr(main, "embed_query", lambda query: [0.1])
    monkeypatch.setattr(main, "search_cv", search_cv)

    response = client.post(
        "/cv/search?user_id=guest-b",
        json={"cv_id": "cv_guest_b", "query": "skills", "user_id": "guest-b"},
        headers={"Authorization": "Bearer guest-a-token"},
    )

    assert response.status_code == 200
    assert observed == {"cv_id": "cv_guest_b", "user_id": "guest-a", "top_k": 3}


def test_cv_upload_stores_authenticated_owner(monkeypatch, tmp_path):
    client = client_for(monkeypatch, {"guest-a-token": "guest-a"})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "parse_cv", lambda path: ["page"])
    monkeypatch.setattr(main, "chunk_documents", lambda documents: ["chunk"])
    monkeypatch.setattr(main, "embed_documents", lambda chunks: [{"vector": [0.1], "document": object()}])
    monkeypatch.setattr(main, "ensure_cv_collection", lambda: None)
    observed = {}

    def store_cv_embeddings(cv_id, user_id, embedded_chunks):
        observed.update(user_id=user_id, cv_id=cv_id)
        return 1

    monkeypatch.setattr(main, "store_cv_embeddings", store_cv_embeddings)

    response = client.post(
        "/cv/upload?user_id=guest-b",
        files={"file": ("cv.pdf", b"pdf", "application/pdf")},
        headers={"Authorization": "Bearer guest-a-token"},
    )

    assert response.status_code == 200
    assert observed["user_id"] == "guest-a"


def test_job_tracking_endpoints_require_session_and_scope_to_owner(monkeypatch):
    client = client_for(monkeypatch, {"guest-a-token": "guest-a"})
    observed = {}
    monkeypatch.setattr(main, "get_saved_jobs", lambda user_id: observed.update(read=user_id) or [])
    monkeypatch.setattr(
        main,
        "track_job",
        lambda user_id, job_id, status: observed.update(write=user_id, job_id=job_id, status=status)
        or {"success": True},
    )

    assert client.get("/jobs/saved").status_code == 401
    assert client.put("/jobs/123/tracking", json={"status": "applied"}).status_code == 401

    headers = {"Authorization": "Bearer guest-a-token"}
    assert client.get("/jobs/saved?user_id=guest-b", headers=headers).status_code == 200
    response = client.put(
        "/jobs/123/tracking?user_id=guest-b",
        json={"status": "applied", "user_id": "guest-b"},
        headers=headers,
    )

    assert response.status_code == 200
    assert observed == {"read": "guest-a", "write": "guest-a", "job_id": 123, "status": "applied"}


@pytest.mark.parametrize(
    ("neon_database_url", "placeholder"),
    [(None, "?"), ("postgresql://configured", "%s")],
)
def test_tracking_queries_scope_updates_and_reads_by_user(
    monkeypatch, neon_database_url, placeholder
):
    from app.context import database
    from app.tools import job_tools

    calls = []

    class Cursor:
        rowcount = 1

        def execute(self, query, params=()):
            calls.append((query, params))

        def fetchall(self):
            return []

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(job_tools, "get_connection", Connection)
    monkeypatch.setattr(database, "NEON_DATABASE_URL", neon_database_url)
    job_tools.track_job("guest-a", "123", "applied")
    job_tools.get_saved_jobs("guest-a")

    assert f"WHERE user_id = {placeholder}" in calls[0][0]
    assert calls[0][1][-2:] == ("guest-a", "123")
    assert f"WHERE user_id = {placeholder}" in calls[1][0]
    assert calls[1][1] == ("guest-a",)


def test_qdrant_cv_search_filter_includes_owner_and_cv(monkeypatch):
    from app.services import cv_vector_store

    observed = {}

    class QueryResult:
        points = []

    class Client:
        def query_points(self, **kwargs):
            observed.update(kwargs)
            return QueryResult()

    monkeypatch.setattr(cv_vector_store, "client", Client())

    assert cv_vector_store.search_cv("cv-b", "guest-a", [0.1] * 768) == []
    conditions = observed["query_filter"]["must"]
    assert {condition["key"]: condition["match"]["value"] for condition in conditions} == {
        "cv_id": "cv-b",
        "user_id": "guest-a",
    }
