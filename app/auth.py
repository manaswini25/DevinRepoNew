"""Demo-grade API key authentication and role-based authorization.

Roles:
  customer - submit complaints, view own case status
  analyst  - view review queue, record dispositions, view audit trail
  service  - internal caller allowed to trigger investigations/evidence reads

Customer keys:
  `api_key_customer` (default "demo-customer-key") -> bound to CUST-1024.
  `demo-customer-<CUST-ID>` -> bound to that customer, e.g.
  "demo-customer-CUST-2048". A customer principal may only file and view
  cases for its own customer id.

This is intentionally simple for the case study; swap for OAuth2/JWT in
production.
"""

import re
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.config import get_settings

_CUSTOMER_KEY_PATTERN = re.compile(r"^demo-customer-([A-Za-z0-9_-]+)$")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class Principal:
    subject: str   # e.g. "customer:CUST-1024" or "analyst:analyst-01"
    role: str      # "customer" | "analyst" | "service"
    customer_id: str | None = None
    analyst_id: str | None = None


def _lookup(api_key: str) -> Principal | None:
    s = get_settings()
    if api_key == s.api_key_customer:
        return Principal(
            subject="customer:CUST-1024", role="customer", customer_id="CUST-1024"
        )
    if api_key == s.api_key_analyst:
        return Principal(
            subject="analyst:analyst-01", role="analyst", analyst_id="analyst-01"
        )
    if api_key == s.api_key_service:
        return Principal(subject="service:investigation", role="service")
    if m := _CUSTOMER_KEY_PATTERN.match(api_key):
        cid = m.group(1)
        return Principal(subject=f"customer:{cid}", role="customer",
                         customer_id=cid)
    return None


def get_principal(api_key: str | None = Security(api_key_header)) -> Principal:
    if not api_key or (p := _lookup(api_key)) is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key",
        )
    return p


def require_role(*roles: str):
    def dep(p: Principal = Depends(get_principal)) -> Principal:
        if p.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{p.role}' cannot perform this action",
            )
        return p

    return dep
