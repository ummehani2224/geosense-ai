"""RAG document ingestion pipeline using LangChain text splitters, pypdf, BeautifulSoup, and ChromaDB."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
import httpx
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.cache import cache_service
from app.core.config import get_settings
from app.models import KnowledgeDocument, KnowledgeDocumentVersion
from app.rag.embeddings import get_embedding_service
from app.rag.security import (
    MAX_URL_FETCH_BYTES,
    detect_prompt_injection,
    sanitize_retrieved_chunk,
    validate_public_url,
    validate_uploaded_document,
)
from app.rag.vectorstore import get_knowledge_store

HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$")


def _clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _extract_sections_from_markdown(text: str) -> list[tuple[str, str, str | None]]:
    """Split markdown/text into (section_heading, section_body, page_number=None) preserving heading boundaries."""
    sections: list[tuple[str, str, str | None]] = []
    current_heading = "Overview"
    buf: list[str] = []

    for line in text.split("\n"):
        m = HEADING_RE.match(line.strip())
        if m:
            if buf:
                body = _clean_text("\n".join(buf))
                if body:
                    sections.append((current_heading, body, None))
                buf = []
            current_heading = m.group(2).strip()
        else:
            buf.append(line)

    if buf:
        body = _clean_text("\n".join(buf))
        if body:
            sections.append((current_heading, body, None))

    if not sections and text.strip():
        sections.append(("Document Content", _clean_text(text), None))
    return sections


def _extract_pdf_pages(content: bytes) -> list[tuple[str, str, str | None]]:
    reader = PdfReader(io.BytesIO(content))
    pages: list[tuple[str, str, str | None]] = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = _clean_text(page.extract_text() or "")
        if txt:
            first_line = txt.split("\n", 1)[0][:120]
            pages.append((first_line or f"Page {idx}", txt, str(idx)))
    return pages


def _chunk_sections(
    sections: list[tuple[str, str, str | None]],
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[dict[str, Any]]:
    settings = get_settings()
    # Target ~600-900 tokens ≈ 2400-3600 chars, or configurable via RAG_CHUNK_SIZE (chars/token-scaled)
    raw_size = int(chunk_size or settings.RAG_CHUNK_SIZE)
    raw_overlap = int(chunk_overlap or settings.RAG_CHUNK_OVERLAP)
    # If configured in tokens (~800), map cleanly to ~3 chars/token for character splitter while respecting small test values
    char_size = raw_size * 3 if raw_size <= 1200 else raw_size
    char_overlap = min(char_size // 3, raw_overlap * 3 if raw_size <= 1200 else raw_overlap)

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max(300, char_size),
        chunk_overlap=max(40, char_overlap),
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[dict[str, Any]] = []
    for heading, body, page_num in sections:
        parts = splitter.split_text(body)
        for p in parts:
            cleaned = sanitize_retrieved_chunk(p)
            if len(cleaned) < 20:
                continue
            chunks.append(
                {
                    "section_heading": heading[:220],
                    "page_number": page_num,
                    "text": cleaned,
                }
            )
    return chunks


def _extract_md_header_metadata(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in text.split("\n")[:15]:
        s = line.strip()
        if s.startswith("# ") and "title" not in meta:
            meta["title"] = s[2:].strip()
        for key, field in [
            ("**Publishing Organization:**", "organization"),
            ("**Publication Date:**", "publication_date"),
            ("**Jurisdiction:**", "jurisdiction"),
            ("**Category:**", "category"),
            ("**Source URL:**", "source_url"),
        ]:
            if s.startswith(key):
                meta[field] = s[len(key) :].strip()
    return meta


def ingest_text_document(
    db: Session,
    *,
    title: str,
    text: str,
    organization: str = "GeoSense AI Reference",
    publication_date: str | None = None,
    source_url: str | None = None,
    jurisdiction: str = "Global",
    category: str = "research_paper",
    mime_type: str = "text/markdown",
    file_path: str | None = None,
    sections_override: list[tuple[str, str, str | None]] | None = None,
    created_by_id: int | None = None,
) -> tuple[KnowledgeDocument, bool]:
    """Ingest a document with SHA-256 duplicate detection, semantic chunking, and ChromaDB indexing.

    Returns (KnowledgeDocument, created_or_updated_bool).
    """
    cleaned_full = _clean_text(text)
    if not cleaned_full:
        raise ValueError("Document contains no extractable text.")

    content_hash = hashlib.sha256(cleaned_full.encode("utf-8")).hexdigest()
    existing = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.content_hash == content_hash))
    if existing:
        # Ensure existing doc is indexed in ChromaDB (handles fresh Chroma persist dir in tests)
        store = get_knowledge_store()
        if existing.chunk_count > 0 and store.count() > 0:
            return existing, False

    settings = get_settings()
    sections = sections_override or _extract_sections_from_markdown(cleaned_full)
    chunks = _chunk_sections(sections)
    if not chunks:
        raise ValueError("Document produced zero indexable text chunks.")

    injection_flags = detect_prompt_injection(cleaned_full)
    now = datetime.now(timezone.utc)

    # Persist canonical copy in storage if not already backed by a file
    persisted_path = file_path
    if not persisted_path:
        kb_storage = settings.storage_root / "knowledge_base"
        kb_storage.mkdir(parents=True, exist_ok=True)
        safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", title.lower())[:60]
        target_file = kb_storage / f"{safe_slug}_{content_hash[:10]}.txt"
        target_file.write_text(cleaned_full, encoding="utf-8")
        persisted_path = str(target_file)

    if existing:
        doc = existing
        doc.active_version += 1
        doc.status = "indexed"
        doc.chunk_count = len(chunks)
        doc.last_indexed_at = now
    else:
        doc = KnowledgeDocument(
            title=title[:300],
            organization=organization[:200],
            publication_date=publication_date,
            source_url=source_url,
            jurisdiction=jurisdiction[:100],
            category=category[:80],
            file_path=persisted_path,
            mime_type=mime_type,
            content_hash=content_hash,
            status="indexed",
            chunk_count=len(chunks),
            active_version=1,
            last_indexed_at=now,
            created_by_id=created_by_id,
        )
        db.add(doc)
        db.flush()

    store = get_knowledge_store()
    store.delete_document(doc.id)

    chunk_ids: list[str] = []
    chunk_texts: list[str] = []
    chunk_metas: list[dict[str, Any]] = []
    for idx, ch in enumerate(chunks):
        chunk_ids.append(f"doc_{doc.id}_v{doc.active_version}_c{idx}")
        chunk_texts.append(ch["text"])
        chunk_metas.append(
            {
                "document_id": doc.id,
                "document_title": doc.title,
                "organization": doc.organization,
                "publication_date": doc.publication_date or "",
                "source_url": doc.source_url or "",
                "page_number": ch.get("page_number") or "",
                "section_heading": ch.get("section_heading") or "",
                "jurisdiction": doc.jurisdiction,
                "category": doc.category,
                "ingestion_timestamp": now.isoformat(),
                "content_hash": doc.content_hash,
                "injection_sanitized": bool(injection_flags),
            }
        )

    store.upsert_chunks(chunk_ids=chunk_ids, texts=chunk_texts, metadatas=chunk_metas)

    embedder = get_embedding_service()
    db.add(
        KnowledgeDocumentVersion(
            document_id=doc.id,
            version_number=doc.active_version,
            content_hash=doc.content_hash,
            chunk_count=len(chunks),
            embedding_model=embedder.backend_name,
            chunk_size=settings.RAG_CHUNK_SIZE,
            chunk_overlap=settings.RAG_CHUNK_OVERLAP,
            notes="Prompt injection directives neutralized during indexing." if injection_flags else None,
        )
    )
    db.commit()
    db.refresh(doc)
    cache_service.invalidate_prefix("rag_search")
    return doc, True


def ingest_file_bytes(
    db: Session,
    *,
    filename: str,
    content: bytes,
    title: str | None = None,
    organization: str = "Uploaded Environmental Reference",
    publication_date: str | None = None,
    source_url: str | None = None,
    jurisdiction: str = "Global",
    category: str = "research_paper",
    created_by_id: int | None = None,
) -> tuple[KnowledgeDocument, bool]:
    ext = validate_uploaded_document(filename, content)
    sections_override: list[tuple[str, str, str | None]] | None = None

    if ext == ".pdf":
        sections_override = _extract_pdf_pages(content)
        full_text = "\n\n".join(body for _, body, _ in sections_override)
        mime_type = "application/pdf"
    else:
        full_text = content.decode("utf-8", errors="replace")
        mime_type = "text/markdown" if ext in {".md", ".markdown"} else "text/plain"
        md_meta = _extract_md_header_metadata(full_text)
        title = title or md_meta.get("title")
        if organization == "Uploaded Environmental Reference" and md_meta.get("organization"):
            organization = md_meta["organization"]
        publication_date = publication_date or md_meta.get("publication_date")
        source_url = source_url or md_meta.get("source_url")
        if jurisdiction == "Global" and md_meta.get("jurisdiction"):
            jurisdiction = md_meta["jurisdiction"]
        if category == "research_paper" and md_meta.get("category"):
            category = md_meta["category"]

    kb_uploads = get_settings().storage_root / "knowledge_base" / "uploads"
    kb_uploads.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(filename).name)
    out_file = kb_uploads / f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{safe_name}"
    out_file.write_bytes(content)

    return ingest_text_document(
        db,
        title=title or Path(filename).stem.replace("_", " ").title(),
        text=full_text,
        organization=organization,
        publication_date=publication_date,
        source_url=source_url,
        jurisdiction=jurisdiction,
        category=category,
        mime_type=mime_type,
        file_path=str(out_file),
        sections_override=sections_override,
        created_by_id=created_by_id,
    )


def ingest_public_url(
    db: Session,
    *,
    url: str,
    title: str | None = None,
    organization: str = "Approved Public Web Source",
    publication_date: str | None = None,
    jurisdiction: str = "Global",
    category: str = "research_paper",
    created_by_id: int | None = None,
) -> tuple[KnowledgeDocument, bool]:
    validated_url = validate_public_url(url)
    with httpx.Client(timeout=15.0, follow_redirects=False) as client:
        resp = client.get(validated_url, headers={"User-Agent": "GeoSenseAI-KnowledgeIndexer/1.0"})
        if resp.status_code in {301, 302, 303, 307, 308}:
            redir = resp.headers.get("location", "")
            validated_redir = validate_public_url(redir)
            resp = client.get(validated_redir, headers={"User-Agent": "GeoSenseAI-KnowledgeIndexer/1.0"})
        resp.raise_for_status()
        if len(resp.content) > MAX_URL_FETCH_BYTES:
            raise ValueError("Remote webpage exceeds 5 MB ingestion limit.")
        ctype = resp.headers.get("content-type", "").lower()
        if "application/pdf" in ctype:
            return ingest_file_bytes(
                db,
                filename="remote_document.pdf",
                content=resp.content,
                title=title or validated_url,
                organization=organization,
                publication_date=publication_date,
                source_url=validated_url,
                jurisdiction=jurisdiction,
                category=category,
                created_by_id=created_by_id,
            )
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
            tag.decompose()
        extracted_title = title or (soup.title.string.strip() if soup.title and soup.title.string else validated_url)
        text = soup.get_text(separator="\n")

    return ingest_text_document(
        db,
        title=extracted_title,
        text=text,
        organization=organization,
        publication_date=publication_date,
        source_url=validated_url,
        jurisdiction=jurisdiction,
        category=category,
        mime_type="text/html",
        created_by_id=created_by_id,
    )


def delete_knowledge_document(db: Session, document_id: int) -> bool:
    doc = db.get(KnowledgeDocument, document_id)
    if not doc:
        return False
    get_knowledge_store().delete_document(doc.id)
    db.delete(doc)
    db.commit()
    cache_service.invalidate_prefix("rag_search")
    return True


def reindex_knowledge_base(db: Session, document_id: int | None = None) -> dict[str, Any]:
    stmt = select(KnowledgeDocument)
    if document_id is not None:
        stmt = stmt.where(KnowledgeDocument.id == document_id)
    docs = list(db.scalars(stmt).all())
    reindexed = 0
    total_chunks = 0
    store = get_knowledge_store()
    embedder = get_embedding_service()
    settings = get_settings()

    for doc in docs:
        if not doc.file_path or not Path(doc.file_path).exists():
            continue
        p = Path(doc.file_path)
        if doc.mime_type == "application/pdf" or p.suffix.lower() == ".pdf":
            sections = _extract_pdf_pages(p.read_bytes())
        else:
            sections = _extract_sections_from_markdown(p.read_text(encoding="utf-8", errors="replace"))
        chunks = _chunk_sections(sections)
        if not chunks:
            continue
        store.delete_document(doc.id)
        now = datetime.now(timezone.utc)
        doc.active_version += 1
        doc.chunk_count = len(chunks)
        doc.last_indexed_at = now
        doc.status = "indexed"

        store.upsert_chunks(
            chunk_ids=[f"doc_{doc.id}_v{doc.active_version}_c{i}" for i in range(len(chunks))],
            texts=[c["text"] for c in chunks],
            metadatas=[
                {
                    "document_id": doc.id,
                    "document_title": doc.title,
                    "organization": doc.organization,
                    "publication_date": doc.publication_date or "",
                    "source_url": doc.source_url or "",
                    "page_number": c.get("page_number") or "",
                    "section_heading": c.get("section_heading") or "",
                    "jurisdiction": doc.jurisdiction,
                    "category": doc.category,
                    "ingestion_timestamp": now.isoformat(),
                    "content_hash": doc.content_hash,
                }
                for c in chunks
            ],
        )
        db.add(
            KnowledgeDocumentVersion(
                document_id=doc.id,
                version_number=doc.active_version,
                content_hash=doc.content_hash,
                chunk_count=len(chunks),
                embedding_model=embedder.backend_name,
                chunk_size=settings.RAG_CHUNK_SIZE,
                chunk_overlap=settings.RAG_CHUNK_OVERLAP,
                notes="Admin re-index operation.",
            )
        )
        reindexed += 1
        total_chunks += len(chunks)

    db.commit()
    cache_service.invalidate_prefix("rag_search")
    return {
        "reindexed_documents": reindexed,
        "total_chunks": total_chunks,
        "embedding_backend": embedder.backend_name,
        "vector_backend": store.backend_name,
    }


def seed_default_knowledge_base(db: Session) -> dict[str, Any]:
    """Idempotently ingest all curated verified public documents in data/knowledge_base/ plus GeoSense AI model docs."""
    repo_root = Path(__file__).resolve().parents[3]
    kb_dir = repo_root / "data" / "knowledge_base"
    ingested = 0
    skipped = 0
    total_chunks = 0

    if kb_dir.exists():
        for md_file in sorted(kb_dir.glob("*.md")):
            raw = md_file.read_text(encoding="utf-8")
            meta = _extract_md_header_metadata(raw)
            doc, created = ingest_text_document(
                db,
                title=meta.get("title") or md_file.stem.replace("_", " ").title(),
                text=raw,
                organization=meta.get("organization", "Official Environmental Reference"),
                publication_date=meta.get("publication_date"),
                source_url=meta.get("source_url"),
                jurisdiction=meta.get("jurisdiction", "Global"),
                category=meta.get("category", "research_paper"),
                mime_type="text/markdown",
                file_path=str(md_file),
            )
            if created:
                ingested += 1
            else:
                skipped += 1
            total_chunks += doc.chunk_count

    # Also index GeoSense AI's own scientific model card & ML methodology documentation
    platform_docs = [
        (repo_root / "MODEL_CARD.md", "GeoSense AI Model Card & Validation Report", "platform_documentation"),
        (repo_root / "docs" / "ML_METHODOLOGY.md", "GeoSense AI ML Downscaling & Forecasting Methodology", "platform_documentation"),
        (repo_root / "DATA_SOURCES.md", "GeoSense AI Data Sources & Licensing Provenance", "platform_documentation"),
    ]
    for path, title, cat in platform_docs:
        if path.exists():
            doc, created = ingest_text_document(
                db,
                title=title,
                text=path.read_text(encoding="utf-8"),
                organization="GeoSense AI Platform Documentation",
                publication_date="2026-12-14",
                source_url=None,
                jurisdiction="Global",
                category=cat,
                mime_type="text/markdown",
                file_path=str(path),
            )
            if created:
                ingested += 1
            else:
                skipped += 1
            total_chunks += doc.chunk_count

    return {
        "ingested": ingested,
        "skipped_duplicates": skipped,
        "total_chunks_indexed": total_chunks,
        "vector_store_count": get_knowledge_store().count(),
        "embedding_backend": get_embedding_service().backend_name,
    }
