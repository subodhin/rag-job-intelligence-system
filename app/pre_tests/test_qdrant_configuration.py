from app.services import cv_vector_store, qdrant_service


def test_cv_and_job_services_share_configured_qdrant_client():
    assert cv_vector_store.client is qdrant_service.client
    assert qdrant_service.QDRANT_URL
