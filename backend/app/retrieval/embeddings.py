"""Turns text into vectors on this computer. No text leaves the machine here."""

import logging
import os
import threading
from typing import Protocol

log = logging.getLogger("paperlens")


class Embedder(Protocol):
    name: str

    def passages(self, texts: list[str]) -> list[list[float]]: ...
    def query(self, text: str) -> list[float]: ...


class LocalEmbedder:
    """Loads the model on first use, because importing it takes several seconds."""

    def __init__(self, name: str):
        self.name = name
        self._model = None
        self._lock = threading.Lock()
        # BGE models are trained with this line in front of questions.
        self._prefix = "Represent this sentence for searching relevant passages: " if "bge" in name.lower() else ""

    def _load(self):
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from sentence_transformers import SentenceTransformer

        try:
            # Once downloaded, the model works without internet.
            return SentenceTransformer(self.name, device="cpu", local_files_only=True)
        except (OSError, ValueError):
            log.info("Downloading the search model %s. This happens once.", self.name)
            return SentenceTransformer(self.name, device="cpu")

    def _encode(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            if self._model is None:
                self._model = self._load()
            return self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()

    def passages(self, texts: list[str]) -> list[list[float]]:
        return self._encode(texts)

    def query(self, text: str) -> list[float]:
        return self._encode([self._prefix + text])[0]
