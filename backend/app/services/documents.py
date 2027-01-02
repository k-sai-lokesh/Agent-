"""Upload, list, search and delete reference documents. Every query is filtered by owner."""

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.documents import rank
from app.documents.chunk import chunks
from app.documents.extract import FILE_TYPES, DocumentError, extract
from app.llm.gemini import Gemini, GeminiError
from app.models import Document, DocumentChunk
from app.services.datasets import display_name
from app.storage.files import FileTooLarge

TOP = 5


class UnsupportedDocument(Exception):
    pass


class TooManyDocuments(Exception):
    pass


@dataclass(frozen=True)
class Passage:
    document_id: uuid.UUID
    document: str
    page: int | None
    text: str
    score: float
    allow_ai: bool


@dataclass(frozen=True)
class Found:
    passages: list[Passage]
    method: str  # "meaning" or "keywords"
    searched: int  # passages looked through
    documents: int
    note: str | None = None


def count(db: Session, user_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count()).select_from(Document).where(Document.user_id == user_id)
    ) or 0


def listing(db: Session, user_id: uuid.UUID) -> list[Document]:
    return list(db.scalars(
        select(Document)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at.desc(), Document.id)
    ))


def create(
    db: Session, user_id: uuid.UUID, source: BinaryIO, filename: str, llm: Gemini | None,
    allow_ai: bool,
) -> tuple[Document, str | None]:
    """Returns the document and a warning, if any. The caller commits."""
    settings = get_settings()
    name = display_name(filename)[:255]
    file_type = Path(name).suffix.lower().removeprefix(".")
    if file_type not in FILE_TYPES:
        raise UnsupportedDocument("Choose a .pdf, .docx, .txt or .md file.")
    if count(db, user_id) >= settings.max_documents_per_user:
        raise TooManyDocuments
    data = source.read(settings.max_document_size + 1)
    if len(data) > settings.max_document_size:
        raise FileTooLarge
    if not data:
        raise DocumentError("The file is empty.")

    pages = extract(data, file_type)
    pieces = chunks(pages)
    vectors: list[list[float]] | None = None
    warning = None
    if allow_ai and llm:
        try:
            vectors = llm.embed([text for _, text in pieces], "RETRIEVAL_DOCUMENT")
        except GeminiError as error:
            warning = (
                f"Gemini could not prepare this document ({error}), so it is searched by "
                "keywords."
            )
    elif allow_ai:
        warning = "Gemini is not set up on this server, so this document is searched by keywords."

    document = Document(
        user_id=user_id,
        filename=name,
        file_type=file_type,
        size_bytes=len(data),
        page_count=len(pages) if file_type == "pdf" else None,
        chunk_count=len(pieces),
        allow_ai=allow_ai,
        embedding_model=llm.embedding_model if llm and vectors else None,
    )
    document.chunks = [
        DocumentChunk(
            position=position, page=page, text=text,
            embedding=rank.pack(vectors[position]) if vectors else None,
        )
        for position, (page, text) in enumerate(pieces)
    ]
    db.add(document)
    db.flush()
    db.refresh(document, ["created_at"])
    return document, warning


def remove(db: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> bool:
    result = db.execute(
        delete(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    return result.rowcount > 0


def search(db: Session, user_id: uuid.UUID, question: str, llm: Gemini | None) -> Found:
    rows = db.execute(
        select(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(Document.user_id == user_id)
        .order_by(Document.created_at, Document.id, DocumentChunk.position)
    ).all()
    documents = len({d.id for _, d in rows})
    if not rows:
        return Found([], "keywords", 0, 0)

    scores: list[float] | None = None
    note = None
    if llm:
        # Comparing by meaning is only fair if every passage was prepared the same way.
        if all(d.embedding_model == llm.embedding_model and c.embedding for c, d in rows):
            try:
                query = llm.embed([question], "RETRIEVAL_QUERY")[0]
                scores = rank.by_meaning(query, [c.embedding for c, _ in rows])
            except (GeminiError, ValueError) as error:
                note = f"Search by meaning failed ({error}), so keywords were used."
        elif any(d.embedding_model for _, d in rows):
            note = "Not every document was prepared for search by meaning, so keywords were used."
    method = "meaning"
    if scores is None:
        method = "keywords"
        scores = rank.by_words(question, [c.text for c, _ in rows])

    best = sorted(range(len(rows)), key=lambda i: -scores[i])[:TOP]
    passages = [
        Passage(
            document_id=rows[i][1].id,
            document=rows[i][1].filename,
            page=rows[i][0].page,
            text=rows[i][0].text,
            score=round(float(scores[i]), 3),
            allow_ai=rows[i][1].allow_ai,
        )
        for i in best
        if scores[i] > 0
    ]
    return Found(passages, method, len(rows), documents, note)
