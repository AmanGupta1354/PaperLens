"""Finds the passages of one paper that best match a question, using Qdrant."""

import logging
import re
import threading
import uuid
from pathlib import Path

from qdrant_client import QdrantClient, models

from ..papers.parser import ParsedPaper
from .embeddings import Embedder
from .passages import Passage, split_paper

log = logging.getLogger(__name__)


def connect(url: str, folder: Path) -> QdrantClient:
    """A Qdrant server when a URL is set, otherwise Qdrant inside this process."""
    if url:
        return QdrantClient(url=url, timeout=20)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        return QdrantClient(path=str(folder))
    except RuntimeError as error:
        raise RuntimeError(
            f"{folder} is in use, so another PaperLens backend is probably running. Stop it first, or set QDRANT_URL."
        ) from error


class PassageStore:
    def __init__(self, client: QdrantClient, embedder: Embedder, on_server: bool = False):
        self._client = client
        self._embedder = embedder
        self._on_server = on_server
        # Vectors from different models can't be mixed, so each model has its own collection.
        self._collection = "passages_" + re.sub(r"[^a-z0-9]+", "_", embedder.name.lower()).strip("_")
        # Qdrant's in-process mode isn't safe to use from several threads at once.
        self._lock = threading.Lock()

    @staticmethod
    def _only(analysis_id: str) -> models.Filter:
        return models.Filter(must=[models.FieldCondition(key="analysis_id", match=models.MatchValue(value=analysis_id))])

    def _count(self, analysis_id: str) -> int:
        with self._lock:
            if not self._client.collection_exists(self._collection):
                return 0
            return self._client.count(self._collection, count_filter=self._only(analysis_id), exact=True).count

    def ensure(self, analysis_id: str, paper: ParsedPaper) -> list[Passage]:
        """Index the paper unless that's already done. Returns all its passages."""
        passages = split_paper(paper)
        if not passages or self._count(analysis_id) == len(passages):
            return passages
        vectors = self._embedder.passages([f"{passage.section}\n{passage.text}" for passage in passages])
        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{analysis_id}/{passage.number}")),
                vector=vector,
                payload={"analysis_id": analysis_id, "number": passage.number},
            )
            for passage, vector in zip(passages, vectors, strict=True)
        ]
        with self._lock:
            if not self._client.collection_exists(self._collection):
                self._client.create_collection(
                    self._collection,
                    vectors_config=models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE),
                )
                if self._on_server:  # has no effect in-process
                    self._client.create_payload_index(
                        self._collection, "analysis_id", models.PayloadSchemaType.KEYWORD
                    )
            self._client.delete(self._collection, models.FilterSelector(filter=self._only(analysis_id)))
            self._client.upsert(self._collection, points, wait=True)
        return passages

    def search(self, analysis_id: str, query: str, limit: int) -> list[int]:
        """Return the numbers of the best passages, best first. Only this paper is searched."""
        vector = self._embedder.query(query)
        with self._lock:
            found = self._client.query_points(
                self._collection, query=vector, query_filter=self._only(analysis_id), limit=limit
            )
        return [point.payload["number"] for point in found.points]

    def forget(self, analysis_id: str) -> None:
        """Remove a deleted paper. The index holds no text, so a failure here is logged and nothing more."""
        try:
            with self._lock:
                if self._client.collection_exists(self._collection):
                    self._client.delete(self._collection, models.FilterSelector(filter=self._only(analysis_id)))
        except Exception:
            log.exception("The search index still holds a deleted paper")

    def close(self) -> None:
        with self._lock:
            self._client.close()
