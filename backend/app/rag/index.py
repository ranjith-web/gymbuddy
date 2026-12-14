"""Vector index of the exercise catalog (Chroma + bge-small via fastembed).

The index only ranks. It never adds an exercise: it is always queried with
the IDs the hard filter already allowed.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import chromadb
from fastembed import TextEmbedding

from app.catalog import Catalog
from app.config import settings

COLLECTION = "exercises"


@lru_cache
def _embedder() -> TextEmbedding:
    return TextEmbedding(settings.embedding_model)


def _client(path: Path | None):
    return chromadb.PersistentClient(path=str(path or settings.chroma_dir))


def build_index(catalog: Catalog, path: Path | None = None) -> int:
    """(Re)build the collection from the catalog. Returns the number of exercises indexed."""
    client = _client(path)
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})

    specs = sorted(catalog.exercises.values(), key=lambda e: e.id)
    docs = [e.embedding_text() for e in specs]
    col.add(
        ids=[e.id for e in specs],
        documents=docs,
        embeddings=[v.tolist() for v in _embedder().embed(docs)],
        metadatas=[{"exercise_id": e.id, "block": e.block} for e in specs],
    )
    return len(specs)


class VectorRanker:
    def __init__(self, path: Path | None = None):
        self._col = _client(path).get_collection(COLLECTION)  # raises if the index was never built

    def rank(self, query: str, ids: list[str]) -> list[str]:
        """`ids` ordered by similarity to `query`, most similar first."""
        if len(ids) <= 1:
            return list(ids)
        vec = next(iter(_embedder().query_embed(query))).tolist()
        res = self._col.query(
            query_embeddings=[vec], n_results=len(ids), where={"exercise_id": {"$in": list(ids)}}
        )
        ranked = [i for i in res["ids"][0] if i in ids]
        return ranked + [i for i in ids if i not in ranked]


def open_ranker() -> VectorRanker | None:
    """The ranker, or None if the index hasn't been built (scripts/ingest_data.py builds it)."""
    try:
        return VectorRanker()
    except Exception:  # chromadb raises different errors across versions for a missing collection
        return None
