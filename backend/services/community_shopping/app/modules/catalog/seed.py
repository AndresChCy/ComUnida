"""Catálogo inicial de productos para mayoristas comunitarios.

Cada fila es un producto con su contenido por unidad y un lote al por mayor:
el precio por unidad del lote, con el envío estimado incluido, queda entre un
20 % y un 40 % bajo el precio de tienda (ver `_RETAIL_UNIT_PRICE`). Hay un solo
producto por tipo (un arroz blanco; el arroz integral sí es otro tipo) y solo
dos categorías: «Comestibles» y «Hogar». Los precios
son valores de referencia en pesos chilenos para partir; se ajustan con el
proveedor real. Para ampliar el catálogo basta añadir filas:
la carga agrega solo los productos cuyo id aún no existe y no toca los demás.

Contenido por unidad: 1 kg = 1000 G, 1 L = 1000 ML.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.modules.catalog.models.product import ContentUnit, Product, ProductLot, ProductUnit
from app.modules.catalog.repositories import product_repository

G, ML = ContentUnit.G, ContentUnit.ML


@dataclass(frozen=True)
class _Seed:
    id: str
    name: str
    category: str
    presentation: str
    content: tuple[int, ContentUnit] | None
    lot_units: int
    lot_price: int
    description: str
    origin: str | None = "Chile"
    shelf_life_days: int | None = None
    storage: str | None = None
    brand: str | None = None


_DRY = "Guardar en un lugar fresco y seco, bien cerrado."
_COLD = "Mantener en refrigeración una vez abierto."
_HOME = "Guardar en un lugar fresco, lejos de alimentos."

_CATALOG = [
    # --- Comestibles
    _Seed("arroz-grado1-1kg", "Arroz blanco", "Comestibles", "Bolsa de 1 kg", (1000, G), 30, 32_400,
          "Arroz blanco grado 1 de grano largo, ideal para el consumo diario.", shelf_life_days=540, storage=_DRY),
    _Seed("arroz-integral-1kg", "Arroz integral", "Comestibles", "Bolsa de 1 kg", (1000, G), 30, 42_000,
          "Arroz integral con cáscara de salvado, más fibra.", shelf_life_days=360, storage=_DRY),
    _Seed("azucar-granulada-1kg", "Azúcar granulada", "Comestibles", "Bolsa de 1 kg", (1000, G), 30, 28_500,
          "Azúcar blanca refinada.", shelf_life_days=720, storage=_DRY),
    _Seed("harina-sin-polvos-1kg", "Harina sin polvos de hornear", "Comestibles", "Bolsa de 1 kg", (1000, G), 30, 22_800,
          "Harina de trigo para pan, tortillas y repostería.", shelf_life_days=300, storage=_DRY),
    _Seed("sal-mar-1kg", "Sal de mar", "Comestibles", "Bolsa de 1 kg", (1000, G), 30, 14_400,
          "Sal de mar molida para la cocina.", shelf_life_days=1080, storage=_DRY),
    _Seed("fideos-espagueti-400g", "Fideos espagueti", "Comestibles", "Paquete de 400 g", (400, G), 40, 30_800,
          "Pasta de sémola de trigo, cocción de 9 a 11 minutos.", shelf_life_days=540, storage=_DRY),
    _Seed("avena-500g", "Avena tradicional", "Comestibles", "Bolsa de 500 g", (500, G), 30, 42_000,
          "Copos de avena para desayuno y repostería.", shelf_life_days=360, storage=_DRY),
    _Seed("aceite-vegetal-900ml", "Aceite vegetal", "Comestibles", "Botella de 900 ml", (900, ML), 24, 48_960,
          "Aceite vegetal comestible de uso general.", shelf_life_days=540, storage=_HOME),
    _Seed("lentejas-1kg", "Lentejas", "Comestibles", "Bolsa de 1 kg", (1000, G), 25, 44_500,
          "Lentejas secas seleccionadas.", shelf_life_days=540, storage=_DRY),
    _Seed("garbanzos-1kg", "Garbanzos", "Comestibles", "Bolsa de 1 kg", (1000, G), 25, 51_000,
          "Garbanzos secos; requieren remojo previo.", origin="Chile", shelf_life_days=540, storage=_DRY),
    _Seed("porotos-negros-1kg", "Porotos negros", "Comestibles", "Bolsa de 1 kg", (1000, G), 25, 47_750,
          "Porotos negros secos.", shelf_life_days=540, storage=_DRY),
    _Seed("arvejas-secas-1kg", "Arvejas secas", "Comestibles", "Bolsa de 1 kg", (1000, G), 25, 36_500,
          "Arvejas partidas secas, ideales para sopas y cremas.", shelf_life_days=540, storage=_DRY),
    _Seed("atun-lomitos-170g", "Atún en lomitos al agua", "Comestibles", "Lata de 170 g", (170, G), 60, 78_000,
          "Lomitos de atún en agua, listos para consumir.", origin=None, shelf_life_days=1080, storage=_HOME),
    _Seed("jurel-conserva-425g", "Jurel en conserva", "Comestibles", "Lata de 425 g", (425, G), 36, 73_440,
          "Jurel en salsa natural.", shelf_life_days=1080, storage=_HOME),
    _Seed("salsa-tomate-200g", "Salsa de tomate", "Comestibles", "Sachet de 200 g", (200, G), 48, 33_600,
          "Salsa de tomate lista para pastas y guisos.", shelf_life_days=360, storage=_DRY + " " + _COLD),
    _Seed("leche-entera-1l", "Leche entera UHT", "Comestibles", "Caja de 1 L", (1000, ML), 24, 21_360,
          "Leche entera larga vida.", shelf_life_days=180, storage=_DRY + " " + _COLD),
    _Seed("cafe-instantaneo-170g", "Café instantáneo", "Comestibles", "Frasco de 170 g", (170, G), 24, 106_320,
          "Café instantáneo granulado.", origin=None, shelf_life_days=720, storage=_DRY),
    _Seed("te-negro-100", "Té negro en bolsitas", "Comestibles", "Caja de 100 bolsitas", None, 24, 42_720,
          "Té negro, 100 bolsitas por caja.", origin=None, shelf_life_days=720, storage=_DRY),
    _Seed("agua-sin-gas-1500ml", "Agua mineral sin gas", "Comestibles", "Botella de 1,5 L", (1500, ML), 24, 19_680,
          "Agua mineral natural sin gas.", shelf_life_days=360, storage=_HOME),
    # --- Hogar
    _Seed("detergente-ropa-3kg", "Detergente en polvo para ropa", "Hogar", "Bolsa de 3 kg", (3000, G), 8, 59_120,
          "Detergente en polvo para lavado a mano y a máquina.", origin=None, storage=_HOME),
    _Seed("lavaloza-750ml", "Lavalozas líquido", "Hogar", "Botella de 750 ml", (750, ML), 24, 33_600,
          "Lavalozas concentrado.", origin=None, storage=_HOME),
    _Seed("cloro-1l", "Cloro", "Hogar", "Botella de 1 L", (1000, ML), 24, 18_240,
          "Cloro para desinfección y blanqueado.", origin=None, storage=_HOME),
    _Seed("papel-higienico-24", "Papel higiénico", "Hogar", "Pack de 24 rollos", None, 6, 49_620,
          "Papel higiénico doble hoja, pack de 24 rollos.", origin=None, storage=_HOME),
]

# Precio de referencia por unidad en tienda (supermercado), en pesos. Solo
# documenta cuánto más barato es el lote; no se guarda en la base de datos.
_RETAIL_UNIT_PRICE = {
    "arroz-grado1-1kg": 1_700,
    "arroz-integral-1kg": 2_200,
    "azucar-granulada-1kg": 1_500,
    "harina-sin-polvos-1kg": 1_200,
    "sal-mar-1kg": 700,
    "fideos-espagueti-400g": 1_300,
    "avena-500g": 2_200,
    "aceite-vegetal-900ml": 3_200,
    "lentejas-1kg": 2_800,
    "garbanzos-1kg": 3_200,
    "porotos-negros-1kg": 3_000,
    "arvejas-secas-1kg": 2_300,
    "atun-lomitos-170g": 2_200,
    "jurel-conserva-425g": 3_200,
    "salsa-tomate-200g": 1_100,
    "leche-entera-1l": 1_300,
    "cafe-instantaneo-170g": 7_500,
    "te-negro-100": 2_800,
    "agua-sin-gas-1500ml": 1_200,
    "detergente-ropa-3kg": 12_500,
    "lavaloza-750ml": 2_200,
    "cloro-1l": 1_200,
    "papel-higienico-24": 14_000,
}


def _to_product(seed: _Seed) -> Product:
    content_amount, content_unit = seed.content if seed.content else (None, None)

    return Product(
        id=seed.id,
        name=seed.name,
        brand=seed.brand,
        description=seed.description,
        category=seed.category,
        presentation=seed.presentation,
        origin=seed.origin,
        shelf_life_days=seed.shelf_life_days,
        storage=seed.storage,
        unit=ProductUnit.UNIT,
        image_url=f"/productos/{seed.id}.png",
        content_amount=content_amount,
        content_unit=content_unit,
        lots=[
            ProductLot(
                id=f"{seed.id}-lote-{seed.lot_units}",
                units=seed.lot_units,
                price=seed.lot_price,
            )
        ],
    )


def seed_products(db: Session) -> None:
    """Agrega los productos del catálogo inicial que todavía no existen."""
    missing = [
        _to_product(seed)
        for seed in _CATALOG
        if product_repository.get_by_id(db, seed.id) is None
    ]

    if missing:
        product_repository.add_all(db, missing)
