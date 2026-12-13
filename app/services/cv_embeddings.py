
from app.services.embedding_service import create_embedding, validate_embedding


def embed_documents(documents):
    if documents is None:
        raise ValueError("Documents are required.")

    try:
        documents = list(documents)
    except TypeError as exc:
        raise ValueError("Documents must be iterable.") from exc

    for document in documents:
        if not isinstance(getattr(document, "page_content", None), str) or not document.page_content.strip():
            raise ValueError("Each document must contain non-empty text.")

    embeddings = []

    for doc in documents:
        vector = create_embedding(
            doc.page_content,
            task_type="RETRIEVAL_DOCUMENT"
        )

        vector = validate_embedding(vector)

        embeddings.append({
            "document": doc,
            "vector": vector
        })

    return embeddings


def embed_query(query: str):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string.")

    vector = create_embedding(
        query,
        task_type="RETRIEVAL_QUERY"
    )
    return validate_embedding(vector)
