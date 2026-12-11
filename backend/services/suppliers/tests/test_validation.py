"""Reglas de validación compartidas (las que aplican igual a REST y gRPC)."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.shared.exceptions import BusinessRuleViolation
from app.shared.validation import (
    clean_text,
    page_bounds,
    parse_enum,
    parse_money,
    parse_positive_int,
    parse_quantity,
    parse_uuid,
)


@pytest.mark.parametrize("value,expected", [
    ("8000", Decimal("8000.00")),
    ("8000.5", Decimal("8000.50")),
    (" 72000.00 ", Decimal("72000.00")),
    (Decimal("0.10"), Decimal("0.10")),
    (0, Decimal("0.00")),
    (500, Decimal("500.00")),
    ("999999999999.99", Decimal("999999999999.99")),
])
def test_money_accepts_valid_amounts(value, expected):
    result = parse_money(value)

    assert result == expected and isinstance(result, Decimal)


@pytest.mark.parametrize("value", [
    -1, "-0.01", "abc", "", "1e3x", "NaN", "Infinity", "-Infinity",
    "0.001", "8000.555",                 # no se redondea en silencio
    "1000000000000",                      # excede NUMERIC(14,2)
    8000.5, 0.1,                          # nunca float
    True, None, [], {},
])
def test_money_rejects_invalid_amounts(value):
    with pytest.raises(BusinessRuleViolation):
        parse_money(value)


def test_money_never_goes_through_float():
    # 0.1 + 0.2 != 0.3 en float; con Decimal las sumas de importes son exactas.
    assert parse_money("0.10") + parse_money("0.20") == parse_money("0.30")


def test_quantity_rules():
    assert parse_quantity("0.5", "unit_content") == Decimal("0.500")
    for bad in ["0", "-1", "0.0001", "abc", 1.5, None]:
        with pytest.raises(BusinessRuleViolation):
            parse_quantity(bad, "unit_content")


@pytest.mark.parametrize("value", [0, -1, 1.0, "1", None, True, 2_000_000_001])
def test_positive_int_rejects(value):
    with pytest.raises(BusinessRuleViolation):
        parse_positive_int(value, "n")


def test_text_rules():
    assert clean_text("  hola  ", "f", max_length=10) == "hola"
    assert clean_text("   ", "f", max_length=10, required=False) is None
    assert clean_text(None, "f", max_length=10, required=False) is None
    for bad in [None, "", "x" * 11, 5, "a\x00b", "a\nb"]:
        with pytest.raises(BusinessRuleViolation):
            clean_text(bad, "f", max_length=10)
    assert clean_text("a\nb", "f", max_length=10, multiline=True) == "a\nb"


def test_uuid_parsing():
    value = uuid4()

    assert parse_uuid(value, "id") == value
    assert parse_uuid(str(value), "id") == value
    for bad in ["x", "", None, 5]:
        with pytest.raises(BusinessRuleViolation):
            parse_uuid(bad, "id")


def test_enum_parsing():
    from app.modules.purchase_requests.models import PurchaseRequestStatus as S

    assert parse_enum(S, "SENT", "status") is S.SENT
    assert parse_enum(S, S.SENT, "status") is S.SENT
    with pytest.raises(BusinessRuleViolation, match="DRAFT"):
        parse_enum(S, "nope", "status")


@pytest.mark.parametrize("limit,offset,expected", [
    (None, None, (100, 0)),
    (0, 0, (100, 0)),
    (10, 5, (10, 5)),
    (500, 0, (500, 0)),
])
def test_page_bounds(limit, offset, expected):
    assert page_bounds(limit, offset) == expected


@pytest.mark.parametrize("limit,offset", [(501, 0), (-1, 0), (10, -1), (True, 0)])
def test_page_bounds_rejects(limit, offset):
    with pytest.raises(BusinessRuleViolation):
        page_bounds(limit, offset)
