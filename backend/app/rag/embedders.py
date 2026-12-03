"""Turn text into vectors (lists of numbers) so similar texts end up close together.

Same adapter idea as app/llm: the rest of the code only knows `Embedder`, so the
embedding model can be swapped by configuration.
"""

import hashlib
import math
import re
from typing import Protocol

import httpx

from app.config import Settings
from app.errors import UpstreamUnavailableError


class Embedder(Protocol):
    name: str
    dim: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Offline embedder: character 2- and 3-grams hashed into a fixed-size vector.

    It only knows spelling, not meaning ("들뜸" and "박리" are unrelated to it), but it
    handles Korean without word splitting, needs no download, and is deterministic,
    which makes it ideal for tests and CI. Use OllamaEmbedder for real semantics.
    """

    name = "hash"

    def __init__(self, dim: int = 512):
        self.dim = dim

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for word in re.findall(r"\w+", text.lower()):
            padded = f" {word} "
            for n in (2, 3):
                for i in range(len(padded) - n + 1):
                    h = hashlib.blake2b(padded[i : i + n].encode(), digest_size=8).digest()
                    idx = int.from_bytes(h[:4], "little") % self.dim
                    vec[idx] += 1.0 if h[4] & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]


class OllamaEmbedder:
    name = "ollama"

    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dim = 0  # learned from the first response

    async def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                r = await client.post(
                    f"{self.base_url}/api/embed", json={"model": self.model, "input": texts}
                )
                r.raise_for_status()
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise UpstreamUnavailableError(f"Ollama not reachable: {exc}") from exc
        vectors = r.json()["embeddings"]
        self.dim = len(vectors[0])
        return vectors


def get_embedder(settings: Settings) -> Embedder:
    if settings.embed_provider == "ollama":
        return OllamaEmbedder(settings.ollama_base_url, settings.ollama_embed_model)
    return HashEmbedder()
