"""Cálculo de precios de las líneas de un pedido.

Módulo puro (sin base de datos ni framework) para poder probarlo aislado.

Reglas (montos en pesos chilenos enteros, sin decimales):

    subtotal        = lotes × precio del lote
    envío           = ceil(subtotal × tasa de envío)      (estimación de ejemplo)
    unidades        = lotes × unidades por lote
    precio unitario = ceil((subtotal + envío) / unidades)

Todo redondea hacia arriba: el total recaudado por las unidades nunca es menor
que lo que cuesta el lote más el envío. La tasa se expresa en puntos base
(1 punto base = 0,01 %; 1000 = 10 %) para evitar aritmética con decimales.
"""

from collections.abc import Mapping
from dataclasses import dataclass

BASIS_POINTS = 10_000


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


@dataclass(frozen=True)
class LinePricing:
    lots: int
    lot_units: int
    lot_price: int
    subtotal: int
    shipping_amount: int
    total_units: int
    unit_price: int

    @property
    def total(self) -> int:
        return self.subtotal + self.shipping_amount


def shipping_amount(subtotal: int, shipping_rate_bps: int) -> int:
    """Envío estimado de una línea: porcentaje del subtotal, hacia arriba."""
    if subtotal < 0 or shipping_rate_bps < 0:
        raise ValueError("subtotal and shipping rate must not be negative")

    return _ceil_div(subtotal * shipping_rate_bps, BASIS_POINTS)


def price_line(
    lots: int,
    lot_units: int,
    lot_price: int,
    shipping_rate_bps: int,
) -> LinePricing:
    if lots <= 0 or lot_units <= 0 or lot_price <= 0:
        raise ValueError("lots, lot_units and lot_price must be positive")

    subtotal = lots * lot_price
    shipping = shipping_amount(subtotal, shipping_rate_bps)
    total_units = lots * lot_units

    return LinePricing(
        lots=lots,
        lot_units=lot_units,
        lot_price=lot_price,
        subtotal=subtotal,
        shipping_amount=shipping,
        total_units=total_units,
        unit_price=_ceil_div(subtotal + shipping, total_units),
    )


def amount_due(
    quantities: Mapping[str, int],
    unit_prices: Mapping[str, int],
) -> int:
    """Lo que paga un participante: unidades × precio unitario de cada línea."""
    return sum(
        quantity * unit_prices[product_id]
        for product_id, quantity in quantities.items()
    )
