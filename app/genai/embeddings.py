"""Deterministic embedding for offline RAG.

A token-hashing embedder (feature hashing into a fixed vector) so the policy
index works without an external embeddings API. Swap in a real embedding
model by implementing `embed(text) -> list[float]` on another class.
"""

from __future__ import annotations

import hashlib
import math
import re

_TOKEN = re.compile(r"[a-z0-9]+")


class HashingEmbedder:
    def __init__(self, dims: int = 256):
        self.dims = dims

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dims
        for tok in _TOKEN.findall(text.lower()):
            h = int(hashlib.sha256(tok.encode()).hexdigest(), 16)
            vec[h % self.dims] += 1.0
            # bigram-ish signal: hash token again for a second bucket
            h2 = int(hashlib.sha256(("2:" + tok).encode()).hexdigest(), 16)
            vec[h2 % self.dims] += 0.5
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))
