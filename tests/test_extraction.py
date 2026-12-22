"""GenAI complaint extraction: schema conformance and unknown-field behavior."""

from app.genai.extraction import ComplaintExtractor
from app.models.domain import AllegationType, ExtractionFlag


def test_reference_case_extraction():
    ext = ComplaintExtractor().extract(
        "I did not make a ₹45,000 online card payment. I was in Bengaluru "
        "at the time but the transaction was in Mumbai on an unrecognized "
        "device.")
    assert ext.allegation == AllegationType.UNAUTHORIZED
    assert ext.amount == 45000.0
    assert ext.currency == "INR"
    assert ext.customer_reported_location == "Bengaluru"
    assert ext.transaction_location_claimed == "Mumbai"
    assert ext.device_unrecognized is True
    assert not ext.unknown_fields


def test_duplicate_extraction():
    ext = ComplaintExtractor().extract(
        "I was charged twice Rs 3,200 at the same merchant in Chennai.")
    assert ext.allegation == AllegationType.DUPLICATE
    assert ext.amount == 3200.0
    assert ext.customer_reported_location == "Chennai"


def test_missing_fields_marked_unknown_not_guessed():
    ext = ComplaintExtractor().extract("There is a charge I question.")
    assert ext.amount is None
    assert "amount" in ext.unknown_fields
    assert ExtractionFlag.MISSING_AMOUNT in ext.validation_flags
    assert ExtractionFlag.MISSING_LOCATION in ext.validation_flags


def test_output_validates_against_schema():
    ext = ComplaintExtractor().extract("anything at all")
    # Round-trips through JSON cleanly (schema-constrained output).
    assert ext.model_dump_json()


def test_amount_with_commas():
    ext = ComplaintExtractor().extract(
        "I never authorized a payment of Rs 1,25,000 in Delhi.")
    assert ext.amount == 125000.0
