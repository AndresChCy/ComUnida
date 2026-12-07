from pydantic import BaseModel

from app.modules.catalog.models.product import ContentUnit, ProductUnit


class ProductLotResponse(BaseModel):
    id: str
    # Unidades que trae el lote.
    units: int
    # Precio del lote en pesos enteros.
    price: int
    # Precio por unidad sin envío (price ÷ units, hacia arriba). Es una
    # referencia: el precio final de un pedido incluye el envío.
    reference_unit_price: int
    # Contenido total del lote (units × content_amount del producto), en
    # `content_unit`; null si el producto no declara contenido por unidad.
    total_content: int | None


class ProductResponse(BaseModel):
    id: str
    name: str
    brand: str | None
    description: str | None
    category: str
    presentation: str | None
    origin: str | None
    barcode: str | None
    shelf_life_days: int | None
    storage: str | None
    unit: ProductUnit
    # Contenido de CADA unidad (peso o volumen), entero en G o ML.
    content_amount: int | None
    content_unit: ContentUnit | None
    image_url: str | None
    lots: list[ProductLotResponse]
