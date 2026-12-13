import uuid

from qdrant_client.models import Distance, PointStruct, VectorParams

from app.services.embedding_service import EMBEDDING_DIMENSIONS, validate_embedding
from app.services.qdrant_service import client

COLLECTION_NAME = "cv_documents"


def store_cv_embeddings(cv_id, user_id, embedded_chunks, source_type=None):
    if not isinstance(cv_id, str) or not cv_id.strip():
        raise ValueError("CV ID is required.")
    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("User ID is required.")
    if not isinstance(embedded_chunks, list):
        raise ValueError("Embedded chunks must be a list.")
    if source_type is not None and source_type != "pasted_text":
        raise ValueError("Unsupported CV source type.")

    points = []

    for index, item in enumerate(embedded_chunks):
        if not isinstance(item, dict):
            raise ValueError("Embedded chunk is invalid.")
        document = item.get("document")
        if not isinstance(getattr(document, "page_content", None), str) or not document.page_content.strip():
            raise ValueError("Embedded chunk must contain document text.")
        metadata = getattr(document, "metadata", None)
        if not isinstance(metadata, dict):
            raise ValueError("Embedded document metadata is invalid.")
        vector = validate_embedding(item.get("vector"), EMBEDDING_DIMENSIONS)

        payload = {
            "cv_id": cv_id,
            "user_id": user_id,
            "text": document.page_content,
            "page": metadata.get("page"),
            "chunk_index": index,
        }
        if source_type is not None:
            payload["source_type"] = source_type

        points.append(
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vector,
                payload=payload,
            )
        )

    if points:
        try:
            client.upsert(
                collection_name=COLLECTION_NAME,
                points=points,
            )
        except Exception as exc:
            raise RuntimeError("CV vectors could not be stored.") from exc

    return len(points)


def ensure_cv_collection():
    try:
        collections = client.get_collections()

        exists = any(
            collection.name == COLLECTION_NAME
            for collection in collections.collections
        )

        if not exists:
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(
                    size=EMBEDDING_DIMENSIONS,
                    distance=Distance.COSINE,
                ),
            )
    except Exception as exc:
        raise RuntimeError("CV vector collection is unavailable.") from exc


def search_cv(cv_id, user_id, query_vector, top_k=3):
    if not isinstance(cv_id, str) or not cv_id.strip():
        raise ValueError("CV ID is required.")
    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("User ID is required.")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("Result limit must be a positive integer.")

    query_vector = validate_embedding(query_vector, EMBEDDING_DIMENSIONS)

    try:
        results = client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=top_k,
            query_filter={
                "must": [
                    {
                        "key": "cv_id",
                        "match": {"value": cv_id},
                    },
                    {
                        "key": "user_id",
                        "match": {"value": user_id},
                    },
                ]
            },
        )
    except Exception as exc:
        raise RuntimeError("CV vector search failed.") from exc

    points = getattr(results, "points", None)
    if not isinstance(points, list):
        raise RuntimeError("CV vector search returned an invalid response.")
    return points
