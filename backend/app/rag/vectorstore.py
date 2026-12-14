"""Hybrid Vector (ChromaDB) + Keyword (BM25) Knowledge Base Store with RRF Reranking."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from app.core.config import get_settings
from app.rag.embeddings import get_embedding_service
from app.rag.security import sanitize_retrieved_chunk

logger = logging.getLogger(__name__)
TOKEN_RE = re.compile(r"[a-zA-Z0-9_\.\-]+")


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text or "") if len(t) > 1]


class HybridKnowledgeStore:
    """Persistent ChromaDB vector store paired with BM25 lexical retrieval and metadata filtering."""

    COLLECTION_NAME = "geosense_environmental_kb"

    def __init__(self, persist_directory: Path | None = None) -> None:
        self.persist_dir = Path(persist_directory or get_settings().chroma_root).resolve()
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._client: Any = None
        self._collection: Any = None
        self._backend = "chromadb"
        self._init_store()

    def _init_store(self) -> None:
        import chromadb

        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._collection = self._client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self._backend = "chromadb_persistent"

    @property
    def backend_name(self) -> str:
        return self._backend

    def count(self) -> int:
        return int(self._collection.count())

    def upsert_chunks(
        self,
        *,
        chunk_ids: list[str],
        texts: list[str],
        metadatas: list[dict[str, Any]],
    ) -> int:
        if not chunk_ids:
            return 0
        embedder = get_embedding_service()
        embeddings = embedder.embed_texts(texts)
        # ChromaDB metadata values must be str/int/float/bool (no None)
        clean_metas = [
            {k: ("" if v is None else (v if isinstance(v, (str, int, float, bool)) else str(v))) for k, v in m.items()}
            for m in metadatas
        ]
        self._collection.upsert(
            ids=chunk_ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=clean_metas,
        )
        return len(chunk_ids)

    def delete_document(self, document_id: int) -> None:
        try:
            self._collection.delete(where={"document_id": int(document_id)})
        except Exception as exc:
            logger.warning("Chroma delete warning for doc %s: %s", document_id, exc)

    def _matches_filters(
        self,
        meta: dict[str, Any],
        *,
        category: str | None = None,
        jurisdiction: str | None = None,
        document_id: int | None = None,
    ) -> bool:
        if document_id is not None and int(meta.get("document_id", -1)) != int(document_id):
            return False
        if category:
            cat_target = category.strip().lower()
            if str(meta.get("category", "")).strip().lower() != cat_target:
                return False
        if jurisdiction:
            jur_target = jurisdiction.strip().lower()
            doc_jur = str(meta.get("jurisdiction", "global")).strip().lower()
            # Jurisdiction filter allows exact jurisdiction match plus Global/India parent guidance when appropriate
            if jur_target == "delhi ncr":
                if doc_jur not in {"delhi ncr", "india", "global"}:
                    return False
            elif jur_target in {"bhopal", "madhya pradesh", "india"}:
                if doc_jur == "delhi ncr":
                    return False
                if doc_jur not in {jur_target, "india", "global"}:
                    return False
            else:
                if doc_jur not in {jur_target, "global"}:
                    return False
        return True

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        category: str | None = None,
        jurisdiction: str | None = None,
        document_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Combine ChromaDB vector similarity + BM25Okapi keyword scoring via Reciprocal Rank Fusion (RRF)."""
        k = int(top_k or get_settings().RAG_TOP_K)
        total_docs = self.count()
        if total_docs == 0 or not query.strip():
            return []

        # 1. Semantic vector search via ChromaDB
        embedder = get_embedding_service()
        q_emb = embedder.embed_query(query)
        n_fetch = min(total_docs, max(k * 4, 24))
        vec_res = self._collection.query(
            query_embeddings=[q_emb],
            n_results=n_fetch,
            include=["documents", "metadatas", "distances"],
        )

        vec_ids = vec_res.get("ids", [[]])[0]
        vec_docs = vec_res.get("documents", [[]])[0]
        vec_metas = vec_res.get("metadatas", [[]])[0]
        vec_dists = vec_res.get("distances", [[]])[0]

        vec_rank: dict[str, int] = {}
        chunk_store: dict[str, dict[str, Any]] = {}
        rank_counter = 0
        for cid, doc, meta, dist in zip(vec_ids, vec_docs, vec_metas, vec_dists):
            if not self._matches_filters(meta, category=category, jurisdiction=jurisdiction, document_id=document_id):
                continue
            rank_counter += 1
            vec_rank[cid] = rank_counter
            chunk_store[cid] = {
                "chunk_id": cid,
                "text": sanitize_retrieved_chunk(doc),
                "metadata": meta,
                "vector_similarity": round(max(0.0, 1.0 - float(dist)), 4),
            }

        # 2. BM25 lexical search over all filtered chunks in collection
        all_items = self._collection.get(include=["documents", "metadatas"])
        bm25_ids: list[str] = []
        bm25_corpus: list[list[str]] = []
        bm25_docs: list[str] = []
        bm25_metas: list[dict[str, Any]] = []
        for cid, doc, meta in zip(all_items.get("ids", []), all_items.get("documents", []), all_items.get("metadatas", [])):
            if not self._matches_filters(meta, category=category, jurisdiction=jurisdiction, document_id=document_id):
                continue
            bm25_ids.append(cid)
            bm25_docs.append(doc)
            bm25_metas.append(meta)
            bm25_corpus.append(_tokenize(f"{meta.get('document_title', '')} {meta.get('section_heading', '')} {doc}"))

        bm25_rank: dict[str, int] = {}
        if bm25_corpus:
            bm25 = BM25Okapi(bm25_corpus)
            q_tokens = _tokenize(query)
            scores = bm25.get_scores(q_tokens) if q_tokens else [0.0] * len(bm25_corpus)
            scored_pairs = sorted(
                zip(bm25_ids, scores, bm25_docs, bm25_metas),
                key=lambda x: float(x[1]),
                reverse=True,
            )
            for idx, (cid, sc, doc, meta) in enumerate(scored_pairs[: max(k * 4, 24)], start=1):
                if float(sc) > 0:
                    bm25_rank[cid] = idx
                    if cid not in chunk_store:
                        chunk_store[cid] = {
                            "chunk_id": cid,
                            "text": sanitize_retrieved_chunk(doc),
                            "metadata": meta,
                            "vector_similarity": 0.0,
                        }

        # 3. Reciprocal Rank Fusion (RRF, k_rrf=60) + light query-term coverage rerank
        k_rrf = 60.0
        q_terms = set(_tokenize(query))
        fused: list[dict[str, Any]] = []
        for cid, info in chunk_store.items():
            rrf_score = 0.0
            methods: list[str] = []
            if cid in vec_rank:
                rrf_score += 1.0 / (k_rrf + vec_rank[cid])
                methods.append("vector")
            if cid in bm25_rank:
                rrf_score += 1.0 / (k_rrf + bm25_rank[cid])
                methods.append("bm25")

            # Lightweight lexical overlap boost for precision reranking
            chunk_terms = set(_tokenize(f"{info['metadata'].get('document_title', '')} {info['text']}"))
            overlap = len(q_terms & chunk_terms) / max(1, len(q_terms))
            final_score = round(rrf_score * 100.0 + 0.35 * overlap, 4)
            meta = info["metadata"]

            fused.append(
                {
                    "chunk_id": cid,
                    "document_id": int(meta["document_id"]) if str(meta.get("document_id", "")).isdigit() else None,
                    "document_title": str(meta.get("document_title", "Untitled Document")),
                    "organization": str(meta.get("organization", "Unknown Organization")),
                    "publication_date": str(meta.get("publication_date") or "") or None,
                    "source_url": str(meta.get("source_url") or "") or None,
                    "page_number": str(meta.get("page_number") or "") or None,
                    "section_heading": str(meta.get("section_heading") or "") or None,
                    "jurisdiction": str(meta.get("jurisdiction", "Global")),
                    "category": str(meta.get("category", "research_paper")),
                    "text": info["text"],
                    "score": final_score,
                    "retrieval_method": "+".join(methods) if methods else "hybrid",
                }
            )

        fused.sort(key=lambda x: x["score"], reverse=True)
        return fused[:k]


_store_singleton: HybridKnowledgeStore | None = None


def get_knowledge_store() -> HybridKnowledgeStore:
    global _store_singleton
    desired = get_settings().chroma_root
    if _store_singleton is None or _store_singleton.persist_dir != desired:
        _store_singleton = HybridKnowledgeStore(desired)
    return _store_singleton
