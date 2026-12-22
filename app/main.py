"""FastAPI application entrypoint."""

from fastapi import FastAPI

from app.api import audit, cases, evidence, investigate, policies, review
from app.config import get_settings
from app.orchestration.factory import available_runtimes


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=(
            "AI-assisted fraud investigation for FinTrust Bank (synthetic "
            "training data). The system recommends review routes; an "
            "authorized analyst always makes the final disposition. No "
            "automatic refunds, freezes or fraud verdicts."),
        version="0.1.0",
    )

    app.include_router(cases.router)
    app.include_router(investigate.router)
    app.include_router(review.router)
    app.include_router(evidence.router)
    app.include_router(policies.router)
    app.include_router(audit.router)

    @app.get("/health")
    def health():
        return {"status": "ok", "runtimes": available_runtimes()}

    return app


app = create_app()
