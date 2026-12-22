"""Policy RAG: chunk synthetic policy docs, index embeddings, retrieve
passages with document/version/section/chunk citations. Abstains when the
best match is below the confidence threshold or evidence is missing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.config import POLICY_DIR, get_settings
from app.genai.embeddings import HashingEmbedder, cosine
from app.models.domain import PolicyCitation, PolicyPassage


@dataclass
class PolicyChunk:
    document_id: str
    version: str
    section: str
    chunk_id: str
    text: str
    vector: list[float] = field(default_factory=list)


def _parse_policy(path: Path) -> tuple[str, str, list[tuple[str, str]]]:
    """Returns (document_id, version, [(section_title, section_text)])."""
    raw = path.read_text()
    doc_id = path.stem
    version = "unknown"
    if m := re.search(r"^Version:\s*(\S+)", raw, re.M):
        version = m.group(1)
    if m := re.search(r"^Document ID:\s*(\S+)", raw, re.M):
        doc_id = m.group(1)

    sections: list[tuple[str, str]] = []
    parts = re.split(r"^##\s+", raw, flags=re.M)
    for i, part in enumerate(parts[1:], start=1):
        title, _, body = part.partition("\n")
        sections.append((title.strip(), body.strip()))
    return doc_id, version, sections


class PolicyRetriever:
    def __init__(self, policy_dir: Path | None = None,
                 embedder: HashingEmbedder | None = None):
        self._embedder = embedder or HashingEmbedder()
        self._chunks: list[PolicyChunk] = []
        self.load(policy_dir or POLICY_DIR)

    def load(self, policy_dir: Path) -> None:
        self._chunks.clear()
        for path in sorted(policy_dir.glob("*.md")):
            doc_id, version, sections = _parse_policy(path)
            for idx, (title, body) in enumerate(sections, start=1):
                chunk = PolicyChunk(
                    document_id=doc_id,
                    version=version,
                    section=title,
                    chunk_id=f"{doc_id}-v{version}-s{idx}",
                    text=f"{title}\n{body}",
                )
                chunk.vector = self._embedder.embed(chunk.text)
                self._chunks.append(chunk)

    def search(self, query: str, top_k: int | None = None,
               min_score: float | None = None) -> PolicyPassage:
        settings = get_settings()
        top_k = top_k or settings.rag_top_k
        min_score = min_score if min_score is not None else settings.rag_min_score

        if not query.strip():
            return PolicyPassage(
                abstained=True, abstain_reason="Empty retrieval query"
            )
        if not self._chunks:
            return PolicyPassage(
                abstained=True, abstain_reason="Policy index is empty"
            )

        qv = self._embedder.embed(query)
        scored = sorted(
            ((cosine(qv, c.vector), c) for c in self._chunks),
            key=lambda t: t[0],
            reverse=True,
        )
        best = scored[0][0]
        if best < min_score:
            return PolicyPassage(
                abstained=True,
                abstain_reason=(
                    f"Best policy match score {best:.2f} below threshold "
                    f"{min_score:.2f}"
                ),
            )

        citations = [
            PolicyCitation(
                document_id=c.document_id,
                version=c.version,
                section=c.section,
                chunk_id=c.chunk_id,
                score=round(score, 4),
                excerpt=c.text[:400],
            )
            for score, c in scored[:top_k]
            if score >= min_score
        ]
        return PolicyPassage(citations=citations, abstained=False)
