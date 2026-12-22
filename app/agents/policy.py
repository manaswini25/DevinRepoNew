"""Agent 4 - Banking Policy Retrieval.

Output: retrieved synthetic policy passages with document/version/section/
chunk references, or an explicit abstention.
"""

from __future__ import annotations

from app.genai.rag import PolicyRetriever
from app.models.domain import (
    AllegationType,
    ComplaintExtraction,
    PolicyPassage,
    RiskAssessment,
)


def run(extraction: ComplaintExtraction,
        risk: RiskAssessment,
        retriever: PolicyRetriever | None = None) -> PolicyPassage:
    retriever = retriever or PolicyRetriever()

    query_parts: list[str] = []
    if extraction.allegation == AllegationType.UNAUTHORIZED:
        query_parts.append("unauthorized card transaction evidence escalation")
    elif extraction.allegation == AllegationType.DUPLICATE:
        query_parts.append("duplicate payment dispute evidence routing")
    else:
        query_parts.append("suspicious payment review policy")

    for ind in risk.indicators:
        query_parts.append(ind.name.replace("_", " "))
    query_parts.append("human review audit requirements priority")

    return retriever.search(" ; ".join(query_parts))
