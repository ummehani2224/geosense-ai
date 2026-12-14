"""RAG Knowledge Base Management & Hybrid Retrieval API endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.cache import cache_service
from app.core.database import get_db
from app.models import KnowledgeDocument, User, UserRole
from app.rag.embeddings import get_embedding_service
from app.rag.ingestion import (
    delete_knowledge_document,
    ingest_file_bytes,
    ingest_public_url,
    ingest_text_document,
    reindex_knowledge_base,
    seed_default_knowledge_base,
)
from app.rag.vectorstore import get_knowledge_store

router = APIRouter(prefix="/knowledge", tags=["RAG Knowledge Base"])


class ReindexRequest(BaseModel):
    document_id: int | None = None


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=6, ge=1, le=20)
    category: str | None = None
    jurisdiction: str | None = None
    document_id: int | None = None


def _serialize_doc(doc: KnowledgeDocument) -> dict[str, Any]:
    return {
        "id": doc.id,
        "title": doc.title,
        "organization": doc.organization,
        "publication_date": doc.publication_date,
        "source_url": doc.source_url,
        "jurisdiction": doc.jurisdiction,
        "category": doc.category,
        "mime_type": doc.mime_type,
        "content_hash": doc.content_hash,
        "status": doc.status,
        "chunk_count": doc.chunk_count,
        "active_version": doc.active_version,
        "last_indexed_at": doc.last_indexed_at.isoformat() if doc.last_indexed_at else None,
        "created_at": doc.created_at.isoformat(),
    }


@router.get("/documents")
def list_knowledge_documents(
    category: str | None = Query(default=None),
    jurisdiction: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    stmt = select(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc())
    if category:
        stmt = stmt.where(KnowledgeDocument.category == category)
    if jurisdiction:
        stmt = stmt.where(KnowledgeDocument.jurisdiction.ilike(f"%{jurisdiction}%"))
    docs = list(db.scalars(stmt).all())
    store = get_knowledge_store()
    embedder = get_embedding_service()
    return {
        "items": [_serialize_doc(d) for d in docs],
        "total": len(docs),
        "vector_backend": store.backend_name,
        "vector_chunk_count": store.count(),
        "embedding_model": embedder.backend_name,
    }


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def create_knowledge_document(
    file: UploadFile | None = File(default=None),
    source_url: str | None = Form(default=None),
    raw_text: str | None = Form(default=None),
    title: str | None = Form(default=None),
    organization: str = Form(default="Official Environmental Reference"),
    publication_date: str | None = Form(default=None),
    jurisdiction: str = Form(default="Global"),
    category: str = Form(default="research_paper"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ANALYST)),
) -> dict[str, Any]:
    """Upload a PDF/TXT/MD document, ingest an SSRF-validated public URL, or ingest plain text (Admin/Analyst only)."""
    try:
        if file is not None:
            content = await file.read()
            doc, created = ingest_file_bytes(
                db,
                filename=file.filename or "document.txt",
                content=content,
                title=title,
                organization=organization,
                publication_date=publication_date,
                source_url=source_url,
                jurisdiction=jurisdiction,
                category=category,
                created_by_id=current_user.id,
            )
        elif source_url:
            doc, created = ingest_public_url(
                db,
                url=source_url,
                title=title,
                organization=organization,
                publication_date=publication_date,
                jurisdiction=jurisdiction,
                category=category,
                created_by_id=current_user.id,
            )
        elif raw_text:
            doc, created = ingest_text_document(
                db,
                title=title or "Uploaded Reference Note",
                text=raw_text,
                organization=organization,
                publication_date=publication_date,
                source_url=source_url,
                jurisdiction=jurisdiction,
                category=category,
                created_by_id=current_user.id,
            )
        else:
            raise ValueError("Provide either an uploaded file (PDF/TXT/MD), a public source_url, or raw_text.")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Ingestion failed: {exc}") from exc

    payload = _serialize_doc(doc)
    payload["duplicate_detected"] = not created
    return payload


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_knowledge_document(
    document_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.ANALYST)),
) -> None:
    deleted = delete_knowledge_document(db, document_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge document not found.")


@router.post("/reindex")
def reindex_documents(
    payload: ReindexRequest | None = None,
    seed_defaults: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.ADMIN, UserRole.ANALYST)),
) -> dict[str, Any]:
    if seed_defaults:
        return seed_default_knowledge_base(db)
    return reindex_knowledge_base(db, document_id=payload.document_id if payload else None)


@router.post("/search")
def search_knowledge(
    payload: KnowledgeSearchRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    store = get_knowledge_store()
    # Auto-seed verified public reference corpus if KB is completely empty
    if store.count() == 0:
        seed_default_knowledge_base(db)

    kb_version = store.count()
    cache_key = cache_service.build_key(
        "rag_search",
        q=payload.query.strip().lower()[:120],
        k=payload.top_k,
        cat=payload.category or "all",
        jur=payload.jurisdiction or "all",
        doc=payload.document_id or "all",
        kbv=kb_version,
    )
    cached = cache_service.get_json(cache_key)
    if cached:
        return cached

    hits = store.hybrid_search(
        payload.query,
        top_k=payload.top_k,
        category=payload.category,
        jurisdiction=payload.jurisdiction,
        document_id=payload.document_id,
    )
    result = {
        "query": payload.query,
        "hits": hits,
        "total_hits": len(hits),
        "retrieval_backend": f"{store.backend_name}+bm25_rrf",
        "embedding_backend": get_embedding_service().backend_name,
    }
    cache_service.set_json(cache_key, result, ttl_seconds=300)
    return result
