import os

from langchain_community.document_loaders import PyPDFLoader


def parse_cv(file_path: str):
    """Load every page from a readable, non-empty PDF."""
    if not isinstance(file_path, (str, os.PathLike)) or not os.path.isfile(file_path):
        raise ValueError("Unable to read PDF file")

    try:
        if os.path.getsize(file_path) == 0:
            raise ValueError("PDF file is empty")

        documents = PyPDFLoader(str(file_path)).load()
    except Exception as exc:
        raise ValueError("Unable to parse PDF file") from exc

    if not isinstance(documents, list) or not documents:
        raise ValueError("PDF contains no pages")

    # Keep blank or image-only pages in the parsed page list. Chunking skips
    # their empty text while page counts and page metadata remain available.
    return documents
