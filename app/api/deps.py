"""Shared API dependencies: singletons for store, audit log, retriever."""

from functools import lru_cache

from app.audit import AuditLog
from app.config import get_settings
from app.genai.rag import PolicyRetriever
from app.store.repository import CaseStore


@lru_cache
def get_store() -> CaseStore:
    return CaseStore(get_settings().case_store_path)


@lru_cache
def get_audit() -> AuditLog:
    return AuditLog(get_settings().audit_log_path)


@lru_cache
def get_retriever() -> PolicyRetriever:
    return PolicyRetriever()
