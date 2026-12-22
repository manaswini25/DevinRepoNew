"""Policy RAG: citations carry doc/version/section/chunk refs and the
retriever abstains on weak matches."""

from app.genai.rag import PolicyRetriever


def test_retrieval_returns_versioned_citations():
    passage = PolicyRetriever().search(
        "unauthorized card transaction escalation evidence")
    assert not passage.abstained
    assert passage.citations
    top = passage.citations[0]
    assert top.document_id == "POL-FRAUD-001"
    assert top.version == "2.3"
    assert top.section
    assert top.chunk_id.startswith("POL-FRAUD-001-v2.3")
    assert top.excerpt


def test_duplicate_policy_retrieval():
    passage = PolicyRetriever().search("duplicate charge same merchant twice")
    assert not passage.abstained
    assert any(c.document_id == "POL-DISP-002" for c in passage.citations)


def test_abstention_on_irrelevant_query():
    passage = PolicyRetriever().search(
        "xyzzy quux blorp snorkel flibberty", min_score=0.5)
    assert passage.abstained
    assert "threshold" in passage.abstain_reason


def test_abstention_on_empty_query():
    passage = PolicyRetriever().search("")
    assert passage.abstained
