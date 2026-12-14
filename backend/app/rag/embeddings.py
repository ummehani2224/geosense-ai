"""Configurable local embeddings for RAG using Sentence Transformers with transparent offline fallback."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Any

import numpy as np

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"[a-zA-Z0-9_\.\-]+")


class EmbeddingService:
    """Provides normalized dense vectors using Sentence Transformers (`all-MiniLM-L6-v2` / `bge-small-en-v1.5`).

    If HuggingFace model weights are unavailable in an offline/air-gapped environment,
    gracefully falls back to deterministic 384-d hashed n-gram projections while
    reporting `embedding_backend='local_hashed_fallback'` transparently.
    """

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or get_settings().EMBEDDING_MODEL
        self._st_model: Any = None
        self._load_attempted = False
        self._backend = "uninitialized"
        self.dimension = 384

    def _ensure_loaded(self) -> None:
        if self._load_attempted:
            return
        self._load_attempted = True
        try:
            from sentence_transformers import SentenceTransformer

            try:
                self._st_model = SentenceTransformer(self.model_name, local_files_only=True)
            except Exception:
                self._st_model = SentenceTransformer(self.model_name, local_files_only=False)
            dim_fn = getattr(self._st_model, "get_embedding_dimension", None) or getattr(
                self._st_model, "get_sentence_embedding_dimension", None
            )
            self.dimension = int((dim_fn() if callable(dim_fn) else 384) or 384)
            self._backend = f"sentence_transformers:{self.model_name}"
            logger.info("Loaded SentenceTransformer embedding model: %s (dim=%d)", self.model_name, self.dimension)
        except Exception as exc:
            logger.warning(
                "SentenceTransformer '%s' unavailable (%s); falling back to deterministic 384-d lexical hash embeddings.",
                self.model_name,
                exc,
            )
            self._st_model = None
            self.dimension = 384
            self._backend = "local_hashed_fallback"

    @property
    def backend_name(self) -> str:
        self._ensure_loaded()
        return self._backend

    def _hash_embed(self, text: str) -> list[float]:
        vec = np.zeros(self.dimension, dtype=np.float32)
        tokens = [t.lower() for t in TOKEN_RE.findall(text or "")]
        if not tokens:
            vec[0] = 1.0
            return vec.tolist()
        # Unigrams + bigrams for better semantic/phrase overlap
        features = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
        for tok in features:
            digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
            h_val = int.from_bytes(digest, "little")
            idx = h_val % self.dimension
            sign = 1.0 if ((h_val >> 16) & 1) == 0 else -1.0
            vec[idx] += sign
        norm = float(np.linalg.norm(vec))
        if norm > 0 and not math.isnan(norm):
            vec /= norm
        return vec.tolist()

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self._ensure_loaded()
        if not texts:
            return []
        if self._st_model is not None:
            embs = self._st_model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return [e.tolist() for e in embs]
        return [self._hash_embed(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


_embedding_singleton: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    global _embedding_singleton
    desired = get_settings().EMBEDDING_MODEL
    if _embedding_singleton is None or _embedding_singleton.model_name != desired:
        _embedding_singleton = EmbeddingService(desired)
    return _embedding_singleton
