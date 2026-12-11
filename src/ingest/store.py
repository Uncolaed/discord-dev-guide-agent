"""Persistent vector index over the chunk corpus (M5).

Chroma in local persistent mode with an explicit cosine space. Vectors are
normalized by the embedder, so cosine is the metric that matches; Chroma returns
a *distance*, where 0 means identical. The tool layer has to present it that way
rather than as a similarity score.

IDs come from the chunker, so re-ingesting the same content replaces rows instead
of duplicating them, and rows whose source disappeared are deleted.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = "data/chroma"
COLLECTION = "discord_docs"


@dataclass
class Hit:
    chunk_id: str
    text: str
    metadata: dict
    distance: float


class DocsIndex:
    def __init__(self, path: str | Path = DEFAULT_PATH, collection: str = COLLECTION) -> None:
        import chromadb

        self.client = chromadb.PersistentClient(path=str(path))
        self.collection = self.client.get_or_create_collection(
            name=collection,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def _metadata(row: dict) -> dict:
        meta = dict(row["metadata"])
        meta["heading_path"] = " > ".join(meta.get("heading_path", []))
        return meta

    def build(self, rows: list[dict], vectors: list[list[float]], batch_size: int = 256) -> dict:
        ids = [row["id"] for row in rows]
        metadatas = [self._metadata(row) for row in rows]
        documents = [row["document"] for row in rows]

        for start in range(0, len(ids), batch_size):
            window = slice(start, start + batch_size)
            self.collection.upsert(
                ids=ids[window],
                embeddings=vectors[window],
                documents=documents[window],
                metadatas=metadatas[window],
            )

        existing = set(self.collection.get(include=[])["ids"])
        stale = sorted(existing - set(ids))
        if stale:
            self.collection.delete(ids=stale)
        return {"upserted": len(ids), "deleted": len(stale), "count": self.collection.count()}

    def search(
        self,
        vector: list[float],
        k: int = 5,
        where: dict | None = None,
    ) -> list[Hit]:
        result = self.collection.query(
            query_embeddings=[vector],
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        return [
            Hit(chunk_id=id_, text=text, metadata=meta, distance=distance)
            for id_, text, meta, distance in zip(
                result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
            )
        ]

    def count(self) -> int:
        return self.collection.count()
