"""Cálculo de precios de una línea de pedido (módulo puro, sin base de datos)."""

import pytest

from app.modules.orders.pricing import amount_due, price_line, shipping_amount


def test_example_two_lots_of_thirty_units():
    line = price_line(lots=2, lot_units=30, lot_price=90_000, shipping_rate_bps=1000)

    assert line.subtotal == 180_000
    assert line.shipping_amount == 18_000
    assert line.total == 198_000
    assert line.total_units == 60
    assert line.unit_price == 3_300


def test_unit_price_rounds_up_to_whole_pesos():
    # 100.000 + 10 % = 110.000; entre 30 unidades = 3.666,67 → 3.667.
    line = price_line(lots=1, lot_units=30, lot_price=100_000, shipping_rate_bps=1000)

    assert line.unit_price == 3_667
    # Lo recaudado nunca es menor que el costo (lote + envío).
    assert line.unit_price * line.total_units >= line.total


def test_shipping_rounds_up():
    assert shipping_amount(subtotal=9_999, shipping_rate_bps=1000) == 1_000  # 999,9
    assert shipping_amount(subtotal=10_000, shipping_rate_bps=1000) == 1_000
    assert shipping_amount(subtotal=10_001, shipping_rate_bps=1000) == 1_001  # 1000,1


def test_zero_shipping_rate_means_no_shipping():
    line = price_line(lots=1, lot_units=10, lot_price=5_000, shipping_rate_bps=0)

    assert line.shipping_amount == 0
    assert line.unit_price == 500


@pytest.mark.parametrize("lots, lot_units, lot_price", [(0, 30, 1), (1, 0, 1), (1, 30, 0), (-1, 30, 1)])
def test_invalid_quantities_are_rejected(lots, lot_units, lot_price):
    with pytest.raises(ValueError):
        price_line(lots, lot_units, lot_price, shipping_rate_bps=1000)


def test_negative_shipping_rate_is_rejected():
    with pytest.raises(ValueError):
        shipping_amount(1_000, -1)


def test_amount_due_adds_every_line():
    assert amount_due({"a": 5}, {"a": 3_300}) == 16_500
    assert amount_due({"a": 2, "b": 10}, {"a": 3_300, "b": 250}) == 9_100
    assert amount_due({}, {}) == 0
