"""Thread-safe persistent FAISS vector store with atomic metadata persistence."""

import json
import os
import tempfile
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import faiss
import numpy as np


@dataclass
class StoredChunk:
    """Metadata for a single indexed vector chunk."""

    chunk_id: str
    document_id: str
    source: str
    modality: str
    text: str
    created_at: str
    metadata: dict[str, Any]


class FaissVectorStore:
    """Persistent FAISS IndexFlatIP backed by on-disk index and JSON metadata."""

    def __init__(self, index_dir: Path, embedding_dim: int) -> None:
        self.index_dir = Path(index_dir)
        self.embedding_dim = embedding_dim
        self.index_path = self.index_dir / "vectors.faiss"
        self.meta_path = self.index_dir / "metadata.json"
        self._lock = threading.RLock()
        self._chunks: list[StoredChunk] = []
        self._index: faiss.IndexFlatIP = faiss.IndexFlatIP(self.embedding_dim)
        self._initialize_or_load()

    def _initialize_or_load(self) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        if self.index_path.exists() and self.meta_path.exists():
            loaded_index = faiss.read_index(str(self.index_path))
            if loaded_index.d != self.embedding_dim:
                raise ValueError(
                    f"FAISS index dimension {loaded_index.d} does not match "
                    f"configured EMBEDDING_DIM {self.embedding_dim}"
                )
            with self.meta_path.open("r", encoding="utf-8") as fh:
                raw_chunks = json.load(fh)
            chunks = [StoredChunk(**item) for item in raw_chunks]
            if loaded_index.ntotal != len(chunks):
                raise ValueError(
                    f"FAISS vector count ({loaded_index.ntotal}) != metadata count ({len(chunks)})"
                )
            self._index = loaded_index
            self._chunks = chunks
        else:
            self._index = faiss.IndexFlatIP(self.embedding_dim)
            self._chunks = []
            self._persist()

    def _atomic_write_bytes(self, target: Path, writer_fn: Any) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(self.index_dir), prefix=".tmp_")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            writer_fn(tmp_path)
            os.replace(tmp_path, target)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def _persist(self) -> None:
        self._atomic_write_bytes(
            self.index_path,
            lambda p: faiss.write_index(self._index, str(p)),
        )
        payload = [asdict(c) for c in self._chunks]
        self._atomic_write_bytes(
            self.meta_path,
            lambda p: p.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            ),
        )

    @property
    def total_chunks(self) -> int:
        with self._lock:
            return len(self._chunks)

    def is_healthy(self) -> bool:
        """Verify on-disk storage directory and files are intact and writable."""
        with self._lock:
            if not self.index_dir.exists():
                return False
            if not self.index_path.exists() or not self.meta_path.exists():
                return False
            return os.access(self.index_dir, os.W_OK)

    def reload_from_disk(self) -> int:
        """Reload index from disk (used after restore from backup)."""
        with self._lock:
            self._initialize_or_load()
            return len(self._chunks)

    def add_chunks(
        self,
        document_id: str,
        source: str,
        modality: str,
        texts: list[str],
        embeddings: np.ndarray,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        if len(texts) == 0:
            return 0
        if embeddings.shape != (len(texts), self.embedding_dim):
            raise ValueError(
                f"Expected embeddings shape {(len(texts), self.embedding_dim)}, "
                f"got {embeddings.shape}"
            )

        vectors = np.ascontiguousarray(embeddings, dtype=np.float32)
        now = datetime.now(UTC).isoformat()
        base_meta = metadata or {}

        with self._lock:
            if not self.index_path.exists() or not self.meta_path.exists():
                raise RuntimeError(
                    "FAISS index files missing on disk; restore or reinitialize store"
                )

            self._index.add(vectors)
            for idx, text in enumerate(texts):
                self._chunks.append(
                    StoredChunk(
                        chunk_id=f"{document_id}:{idx}",
                        document_id=document_id,
                        source=source,
                        modality=modality,
                        text=text,
                        created_at=now,
                        metadata=dict(base_meta),
                    )
                )
            self._persist()
            return len(texts)

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 4,
        modality_filter: str | None = None,
    ) -> list[tuple[StoredChunk, float]]:
        with self._lock:
            if not self._chunks:
                return []
            if not self.index_path.exists():
                raise RuntimeError("FAISS index file missing on disk")

            q = np.ascontiguousarray(
                query_embedding.reshape(1, self.embedding_dim),
                dtype=np.float32,
            )
            search_k = len(self._chunks) if modality_filter else min(top_k, len(self._chunks))
            scores, indices = self._index.search(q, search_k)

            results: list[tuple[StoredChunk, float]] = []
            for score, idx in zip(scores[0], indices[0], strict=True):
                if idx < 0 or idx >= len(self._chunks):
                    continue
                chunk = self._chunks[idx]
                if modality_filter and chunk.modality != modality_filter:
                    continue
                results.append((chunk, float(score)))
                if len(results) >= top_k:
                    break
            return results

    def list_documents(self) -> list[dict[str, Any]]:
        with self._lock:
            grouped: dict[str, dict[str, Any]] = {}
            for chunk in self._chunks:
                entry = grouped.get(chunk.document_id)
                if entry is None:
                    grouped[chunk.document_id] = {
                        "document_id": chunk.document_id,
                        "source": chunk.source,
                        "modality": chunk.modality,
                        "chunk_count": 1,
                        "created_at": chunk.created_at,
                    }
                else:
                    entry["chunk_count"] += 1
            return list(grouped.values())

    def delete_document(self, document_id: str) -> int:
        with self._lock:
            keep_indices = [
                i for i, chunk in enumerate(self._chunks) if chunk.document_id != document_id
            ]
            removed = len(self._chunks) - len(keep_indices)
            if removed == 0:
                return 0

            new_index = faiss.IndexFlatIP(self.embedding_dim)
            if keep_indices:
                reconstructed = np.vstack(
                    [self._index.reconstruct(i) for i in keep_indices]
                ).astype(np.float32)
                new_index.add(reconstructed)

            self._index = new_index
            self._chunks = [self._chunks[i] for i in keep_indices]
            self._persist()
            return removed
