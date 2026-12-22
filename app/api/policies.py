"""Policy retrieval endpoint (transparency into the RAG layer)."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_retriever
from app.auth import Principal, require_role
from app.genai.rag import PolicyRetriever
from app.models.domain import PolicyPassage

router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("/search", response_model=PolicyPassage)
def search(q: str = Query(..., min_length=3),
           _: Principal = Depends(require_role("analyst", "service")),
           retriever: PolicyRetriever = Depends(get_retriever)):
    return retriever.search(q)
