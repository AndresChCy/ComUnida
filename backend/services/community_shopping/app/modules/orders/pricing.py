"""Precio por unidad de una línea de pedido, a partir de la oferta (lote) de Suppliers.

Módulo puro (sin base de datos ni red) para poder probarlo aislado. Montos en pesos
chilenos enteros.

Reglas, por lote de la oferta:

    precio del lote  = ceil(total_price)
    envío            = ceil(precio del lote × tasa de envío)      (estimación de ejemplo)
    contenido        = unidades del lote (UNIT) o unidades × contenido de cada una,
                       convertido a la unidad del pedido (KG, G, L, ML)
    precio unitario  = ceil((precio del lote + envío) / contenido)

Todo redondea hacia arriba: lo recaudado por las unidades nunca es menor que lo que cuesta
el lote más el envío. La tasa se expresa en puntos base (1000 = 10 %).
Solo se cobra en CLP: una oferta en otra moneda no se puede cobrar con Webpay y no se usa.
"""

from collections.abc import Iterable, Mapping
from decimal import ROUND_CEILING, Decimal
from typing import Protocol
from uuid import UUID

BASIS_POINTS = 10_000
PAYABLE_CURRENCY = "CLP"

# (unidad del contenido de la oferta, unidad del pedido) -> factor de conversión.
_CONVERSIONS: dict[tuple[str, str], Decimal] = {
    ("kg", "KG"): Decimal(1),
    ("g", "KG"): Decimal("0.001"),
    ("kg", "G"): Decimal(1000),
    ("g", "G"): Decimal(1),
    ("l", "L"): Decimal(1),
    ("ml", "L"): Decimal("0.001"),
    ("l", "ML"): Decimal(1000),
    ("ml", "ML"): Decimal(1),
}


class Offer(Protocol):
    id: UUID
    quantity: int
    unit_content: Decimal | None
    content_unit: str | None
    total_price: Decimal
    currency: str


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def lot_content(offer: Offer, unit: str) -> Decimal | None:
    """Cuánto trae el lote, expresado en la unidad del pedido (None si no es comparable)."""
    if unit == "UNIT":
        return Decimal(offer.quantity)

    if offer.unit_content is None or offer.content_unit is None:
        return None

    factor = _CONVERSIONS.get((offer.content_unit.strip().lower(), unit))

    if factor is None:
        return None

    return Decimal(offer.quantity) * offer.unit_content * factor


def shipping_amount(lot_price: int, shipping_rate_bps: int) -> int:
    """Envío estimado de un lote: porcentaje del precio, hacia arriba."""
    if lot_price < 0 or shipping_rate_bps < 0:
        raise ValueError("lot price and shipping rate must not be negative")

    return _ceil(Decimal(lot_price * shipping_rate_bps) / BASIS_POINTS)


def unit_price(offer: Offer, unit: str, shipping_rate_bps: int) -> int | None:
    """Precio por unidad del pedido (con envío), o None si la oferta no sirve para cobrar."""
    if offer.currency != PAYABLE_CURRENCY:
        return None

    content = lot_content(offer, unit)

    if content is None or content <= 0:
        return None

    lot_price = _ceil(offer.total_price)

    if lot_price <= 0:
        return None

    total = lot_price + shipping_amount(lot_price, shipping_rate_bps)

    return _ceil(Decimal(total) / content)


def best_offer(
    offers: Iterable[Offer], unit: str, shipping_rate_bps: int
) -> tuple[Offer, int] | None:
    """La oferta de menor precio por unidad que se pueda cobrar, con ese precio."""
    priced = [
        (offer, price)
        for offer in offers
        if (price := unit_price(offer, unit, shipping_rate_bps)) is not None
    ]

    if not priced:
        return None

    return min(priced, key=lambda pair: pair[1])


def amount_due(
    quantities: Mapping[str, Decimal],
    unit_prices: Mapping[str, int],
) -> int:
    """Lo que paga un participante: cantidad × precio unitario de cada línea, hacia arriba."""
    return sum(
        _ceil(quantity * unit_prices[product_id])
        for product_id, quantity in quantities.items()
    )
