"""Reference documents that the research agent can search."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status

from app.api.auth import client_ip, enforce
from app.core.config import get_settings
from app.documents.extract import DocumentError
from app.llm import gemini
from app.schemas.documents import (
    DocumentInfo,
    PassageInfo,
    SearchRequest,
    SearchResponse,
    Uploaded,
)
from app.security.dependencies import CurrentUser, Db
from app.security.rate_limit import analytics_limiter, upload_limiter
from app.security.upload_limit import too_large_message
from app.services import documents
from app.services.auth import audit
from app.storage.files import FileTooLarge

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("", response_model=list[DocumentInfo])
def list_documents(user: CurrentUser, db: Db) -> list[DocumentInfo]:
    return [DocumentInfo.model_validate(d) for d in documents.listing(db, user.id)]


@router.post("/upload", response_model=Uploaded, status_code=status.HTTP_201_CREATED)
def upload(
    file: Annotated[UploadFile, File()],
    user: CurrentUser,
    request: Request,
    db: Db,
    use_gemini: Annotated[bool, Form()] = False,
) -> Uploaded:
    enforce(upload_limiter, str(user.id))
    user_id = user.id
    try:
        document, warning = documents.create(
            db, user_id, file.file, file.filename or "",
            gemini.configured() if use_gemini else None, use_gemini,
        )
    except documents.UnsupportedDocument as error:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(error))
    except FileTooLarge:
        raise HTTPException(413, too_large_message(get_settings().max_document_size))
    except documents.TooManyDocuments:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Document limit reached. Delete one before uploading."
        )
    except DocumentError as error:
        raise HTTPException(422, str(error))
    audit(db, "document_upload", client_ip(request), user_id)
    info = DocumentInfo.model_validate(document)
    db.commit()
    return Uploaded(document=info, warning=warning)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: uuid.UUID, user: CurrentUser, request: Request, db: Db) -> None:
    user_id = user.id
    if not documents.remove(db, user_id, document_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    audit(db, "document_delete", client_ip(request), user_id)
    db.commit()


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, user: CurrentUser, db: Db) -> SearchResponse:
    enforce(analytics_limiter, str(user.id))
    llm = gemini.configured() if body.use_gemini else None
    found = documents.search(db, user.id, body.query, llm)
    return SearchResponse(
        method=found.method,
        documents=found.documents,
        passages=[PassageInfo.model_validate(p) for p in found.passages],
        note=found.note,
    )
