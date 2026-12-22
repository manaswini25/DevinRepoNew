"""Complaint fact extraction into a constrained JSON schema.

Design: an LLM (when configured) produces JSON that is validated against
`ComplaintExtraction`. When no provider is configured (the default, and in
tests), a deterministic rule-based extractor produces the same schema. Both
paths mark unknown fields explicitly instead of guessing.
"""

from __future__ import annotations

import json
import re

from app.config import get_settings
from app.models.domain import (
    AllegationType,
    ComplaintExtraction,
    ExtractionFlag,
)

_KNOWN_CITIES = [
    "bengaluru", "bangalore", "mumbai", "delhi", "chennai",
    "hyderabad", "pune", "kolkata", "ahmedabad", "jaipur",
]

_EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "allegation": {"enum": ["unauthorized", "duplicate", "suspicious", "unknown"]},
        "summary": {"type": "string"},
        "amount": {"type": ["number", "null"]},
        "currency": {"type": ["string", "null"]},
        "merchant_or_beneficiary": {"type": ["string", "null"]},
        "customer_reported_location": {"type": ["string", "null"]},
        "transaction_location_claimed": {"type": ["string", "null"]},
        "device_unrecognized": {"type": ["boolean", "null"]},
        "facts": {"type": "array", "items": {"type": "string"}},
        "unknown_fields": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["allegation", "summary"],
}

PROMPT = """You are a banking complaint intake assistant. Extract structured
facts from the complaint text below into JSON matching this schema:
{schema}

Rules:
- Only extract facts stated in the text; put missing items in unknown_fields.
- Never infer fraud or guilt.
- complaint text:
\"\"\"{text}\"\"\"
"""


def _norm_city(raw: str) -> str:
    r = raw.strip().title()
    return "Bengaluru" if r.lower() == "bangalore" else r


class _RuleExtractor:
    """Deterministic offline extractor producing schema-valid output."""

    name = "offline-deterministic"

    def extract(self, text: str) -> ComplaintExtraction:
        lower = text.lower()
        out = ComplaintExtraction(extractor=self.name)

        # Allegation type
        if any(w in lower for w in ["duplicate", "charged twice", "double charged"]):
            out.allegation = AllegationType.DUPLICATE
        elif any(w in lower for w in ["unauthorized", "did not make", "didn't make",
                                       "not mine", "never authorized", "fraud"]):
            out.allegation = AllegationType.UNAUTHORIZED
        elif any(w in lower for w in ["suspicious", "strange", "unusual", "unknown charge"]):
            out.allegation = AllegationType.SUSPICIOUS
        else:
            out.allegation = AllegationType.UNKNOWN
            out.validation_flags.append(ExtractionFlag.MISSING_ALLEGATION)
            out.unknown_fields.append("allegation")

        # Amount: Rs/Rs./INR/₹ followed by digits with optional commas/decimals
        m = re.search(r"(?:rs\.?|inr|₹)\s*([0-9][0-9,]*(?:\.\d+)?)", lower)
        if not m:
            m = re.search(r"([0-9][0-9,]*(?:\.\d+)?)\s*(?:rs\.?|inr|rupees)", lower)
        if m:
            out.amount = float(m.group(1).replace(",", ""))
            out.currency = "INR"
            out.facts.append(f"Disputed amount INR {out.amount:g}")
        else:
            out.validation_flags.append(ExtractionFlag.MISSING_AMOUNT)
            out.unknown_fields.append("amount")

        # Locations: "in <city>" / "at <city>" / "from <city>"
        cities_found = [_norm_city(c) for c in _KNOWN_CITIES if c in lower]
        if cities_found:
            out.customer_reported_location = cities_found[0]
            out.facts.append(f"Customer mentions {cities_found[0]}")
        else:
            out.validation_flags.append(ExtractionFlag.MISSING_LOCATION)
            out.unknown_fields.append("customer_reported_location")

        # Claimed transaction location phrase, e.g. "transaction was in Mumbai"
        tloc = re.search(r"(?:transaction|charge|payment|purchase)\s+(?:was\s+)?(?:made\s+)?(?:in|at|from)\s+([a-z]+)", lower)
        if tloc and _norm_city(tloc.group(1)) in [_norm_city(c) for c in _KNOWN_CITIES]:
            out.transaction_location_claimed = _norm_city(tloc.group(1))

        # Device hints
        if any(p in lower for p in ["unrecognized device", "unknown device",
                                     "not my device", "new device"]):
            out.device_unrecognized = True
            out.facts.append("Customer reports an unrecognized device")

        # Merchant hint after "at" near merchant-like words is unreliable; keep
        # it an unknown unless a quoted name appears.
        q = re.search(r"[\"']([A-Za-z0-9 &.'-]{3,40})[\"']", text)
        if q:
            out.merchant_or_beneficiary = q.group(1)
            out.facts.append(f"Merchant/beneficiary: {q.group(1)}")

        out.summary = (
            f"{out.allegation.value.capitalize()} dispute"
            + (f" for INR {out.amount:g}" if out.amount else "")
            + (f" reported from {out.customer_reported_location}"
               if out.customer_reported_location else "")
        )
        if len(text.split()) < 6:
            out.validation_flags.append(ExtractionFlag.AMBIGUOUS_TEXT)
        return out


class _LLMExtractor:
    """LLM-backed extractor. Validates model output against the schema; on
    any failure falls back to the deterministic extractor."""

    def __init__(self):
        self._fallback = _RuleExtractor()
        self._settings = get_settings()

    name = "llm"

    def extract(self, text: str) -> ComplaintExtraction:
        provider = self._settings.llm_provider
        try:
            raw = self._call_llm(text, provider)
            data = json.loads(raw)
            result = ComplaintExtraction.model_validate(data)
            result.extractor = f"llm:{provider}:{self._settings.llm_model}"
            return result
        except Exception:
            return self._fallback.extract(text)

    def _call_llm(self, text: str, provider: str) -> str:
        prompt = PROMPT.format(schema=json.dumps(_EXTRACTION_SCHEMA), text=text)
        if provider == "openai":
            from openai import OpenAI  # optional dependency

            client = OpenAI(api_key=self._settings.openai_api_key)
            resp = client.chat.completions.create(
                model=self._settings.llm_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0,
            )
            return resp.choices[0].message.content or "{}"
        if provider == "gemini":
            from google import genai  # optional dependency

            client = genai.Client(api_key=self._settings.gemini_api_key)
            resp = client.models.generate_content(
                model=self._settings.llm_model, contents=prompt
            )
            return resp.text or "{}"
        raise ValueError(f"Unsupported provider: {provider}")


class ComplaintExtractor:
    """Facade: uses an LLM when configured, otherwise deterministic rules."""

    def __init__(self):
        settings = get_settings()
        self._impl = (
            _LLMExtractor()
            if settings.llm_provider in ("openai", "gemini")
            else _RuleExtractor()
        )

    @property
    def schema(self) -> dict:
        return _EXTRACTION_SCHEMA

    def extract(self, complaint_text: str) -> ComplaintExtraction:
        return self._impl.extract(complaint_text)
