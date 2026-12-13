import asyncio

import pytest
from fastapi import HTTPException
from langchain_core.documents import Document
from pypdf import PdfWriter

from app import main
from app.services.cv_parser import parse_cv
from app.services.cv_processor import chunk_documents


def make_pdf(path, page_count=2):
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=612, height=792)
    with path.open("wb") as pdf_file:
        writer.write(pdf_file)


def test_parse_valid_pdf_returns_every_page_without_logging_content(tmp_path, capsys):
    path = tmp_path / "two-pages.pdf"
    make_pdf(path, 2)

    documents = parse_cv(path)

    assert len(documents) == 2
    assert [document.metadata["page"] for document in documents] == [0, 1]
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("content", [b"", b"not a pdf"])
def test_parse_rejects_empty_and_corrupt_files(tmp_path, content):
    path = tmp_path / "invalid.pdf"
    path.write_bytes(content)

    with pytest.raises(ValueError):
        parse_cv(path)


def test_parse_rejects_missing_file(tmp_path):
    with pytest.raises(ValueError):
        parse_cv(tmp_path / "missing.pdf")


def test_chunking_preserves_metadata_and_skips_textless_pages():
    documents = [
        Document(page_content="A" * 1200, metadata={"source": "cv.pdf", "page": 2}),
        Document(page_content="  ", metadata={"source": "cv.pdf", "page": 3}),
    ]

    chunks = chunk_documents(documents)

    assert len(chunks) > 1
    assert all(chunk.metadata == {"source": "cv.pdf", "page": 2} for chunk in chunks)
    assert all(chunk.page_content.strip() for chunk in chunks)
    assert chunk_documents([Document(page_content="", metadata={"page": 0})]) == []


def upload(file_content):
    class FakeUploadFile:
        filename = "resume.pdf"
        content_type = "application/pdf"

        async def read(self):
            return file_content

    file = FakeUploadFile()
    return asyncio.run(main.upload_cv(file=file, session={"user_id": "guest-a"}))


def test_upload_rejects_empty_pdf(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(HTTPException) as exc_info:
        upload(b"")
    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Uploaded PDF is empty."


def test_upload_handles_valid_pdf_with_no_extractable_text(tmp_path, monkeypatch):
    pdf_path = tmp_path / "image-only.pdf"
    make_pdf(pdf_path, 2)
    content = pdf_path.read_bytes()
    monkeypatch.chdir(tmp_path)

    with pytest.raises(HTTPException) as exc_info:
        upload(content)

    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == "PDF contains no extractable text."


def test_upload_returns_predictable_parse_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def fail(_path):
        raise ValueError("internal parser detail")

    monkeypatch.setattr(main, "parse_cv", fail)
    with pytest.raises(HTTPException) as exc_info:
        upload(b"broken pdf")
    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == "Uploaded file is not a readable PDF."
    assert "internal parser detail" not in str(exc_info.value.detail)


def test_upload_returns_predictable_processing_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "parse_cv", lambda _path: [Document(page_content="resume text", metadata={"page": 0})])
    monkeypatch.setattr(main, "chunk_documents", lambda documents: documents)
    monkeypatch.setattr(main, "embed_documents", lambda chunks: (_ for _ in ()).throw(RuntimeError("embedding failure")))

    with pytest.raises(HTTPException) as exc_info:
        upload(b"%PDF-test")
    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "CV processing failed."


def test_upload_success_preserves_response_contract(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "parse_cv", lambda _path: [Document(page_content="resume text", metadata={"page": 0})])
    monkeypatch.setattr(main, "chunk_documents", lambda documents: documents)
    monkeypatch.setattr(main, "embed_documents", lambda chunks: [{"vector": [0.1, 0.2], "document": chunks[0]}])
    monkeypatch.setattr(main, "ensure_cv_collection", lambda: None)
    monkeypatch.setattr(main, "store_cv_embeddings", lambda cv_id, user_id, chunks: 1)

    result = upload(b"%PDF-test")

    assert result["status"] == "stored"
    assert result["pages"] == 1
    assert result["chunks"] == 1
    assert result["embeddings"] == 1
    assert result["vector_size"] == 2
    assert result["stored"] == 1
