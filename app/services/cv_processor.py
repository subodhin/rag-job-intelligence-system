from langchain_text_splitters import RecursiveCharacterTextSplitter


def chunk_documents(documents):
    if documents is None:
        raise ValueError("Documents are required")

    try:
        documents = list(documents)
    except TypeError as exc:
        raise ValueError("Documents must be iterable") from exc

    if not documents:
        return []

    for document in documents:
        if not isinstance(getattr(document, "page_content", None), str):
            raise ValueError("Each document must contain text")
        if not isinstance(getattr(document, "metadata", None), dict):
            raise ValueError("Each document must contain metadata")

    text_documents = [document for document in documents if document.page_content.strip()]
    if not text_documents:
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=100,
    )
    chunks = splitter.split_documents(text_documents)

    if not isinstance(chunks, list) or any(
        not isinstance(getattr(chunk, "page_content", None), str)
        or not chunk.page_content.strip()
        or not isinstance(getattr(chunk, "metadata", None), dict)
        for chunk in chunks
    ):
        raise ValueError("Unable to generate valid document chunks")

    return chunks
