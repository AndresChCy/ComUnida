"""Carga un catálogo de DEMOSTRACIÓN (proveedores, productos y lotes). Idempotente.

Sirve para desarrollar el flujo completo sin administrar el catálogo a mano: los
ids de producto que imprime son los que Community Shopping valida al crear un
pedido (`items[].product_id`). Re-ejecutarlo no duplica nada.

    python scripts/seed_demo.py                       # usa DATABASE_URL
    docker compose exec suppliers python scripts/seed_demo.py

NO es para producción: los proveedores y precios son ficticios.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# (nombre, correo, [(producto, marca, categoría, [(unidades, unidad, contenido, unidad de contenido, precio del lote)])])
DEMO_CATALOG = [
    ("Mayorista Sur", "ventas@mayoristasur.example", [
        ("Arroz grado 1", "Tucapel", "Granos", [
            (10, "bolsa", "1", "kg", "8000"),
            (100, "bolsa", "1", "kg", "72000"),
        ]),
        ("Azúcar granulada", "Iansa", "Despensa", [
            (10, "bolsa", "1", "kg", "11000"),
        ]),
        ("Fideos espagueti", "Carozzi", "Pastas", [
            (20, "paquete", "400", "g", "15000"),
        ]),
    ]),
    ("Distribuidora Norte", "pedidos@distribuidoranorte.example", [
        ("Aceite de maravilla", "Chef", "Aceites", [
            (12, "botella", "1", "L", "15000"),
            (36, "botella", "1", "L", "42000"),
        ]),
        ("Harina sin polvos", "Selecta", "Despensa", [
            (10, "bolsa", "1", "kg", "9000"),
        ]),
        ("Leche entera", "Soprole", "Lácteos", [
            (12, "caja", "1", "L", "11500"),
        ]),
    ]),
]


def seed_demo_catalog(services) -> list:
    """Crea lo que falte (por nombre de proveedor y de producto). Devuelve los productos."""
    existing = {s.name: s for s in services.suppliers.list_suppliers(include_inactive=True, limit=500)}
    products = []

    for supplier_name, email, items in DEMO_CATALOG:
        supplier = existing.get(supplier_name) or services.suppliers.create_supplier(
            name=supplier_name, email=email
        )
        known = {
            view.name: view
            for view in services.catalog.list_catalog(
                supplier_id=supplier.id, include_inactive=True, limit=500
            )
        }

        for name, brand, category, offers in items:
            if name in known:
                products.append(known[name])
                continue

            view = services.catalog.create_product(
                supplier.id, name=name, brand=brand, category=category
            )

            for quantity, unit, content, content_unit, price in offers:
                services.catalog.create_offer(
                    view.id,
                    quantity=quantity,
                    unit_of_measure=unit,
                    unit_content=content,
                    content_unit=content_unit,
                    total_price=price,
                )

            products.append(services.catalog.get_product(view.id))

    return products


def main() -> int:
    from app.composition import build_services, get_notifier
    from app.shared.database import SessionLocal

    # Todo dentro de la sesión: los lotes se cargan perezosamente desde la base.
    with SessionLocal() as db:
        products = seed_demo_catalog(build_services(db, get_notifier()))

        print(f"{'Producto':<24}{'Proveedor':<22}id")

        for product in products:
            print(f"{product.name:<24}{product.supplier.name:<22}{product.id}")

            for offer in product.offers:
                price = f"{int(offer.total_price):,}".replace(",", ".")
                content = format(offer.unit_content.normalize(), "f")     # 1.000 -> 1 ; 400.000 -> 400
                print(f"    lote: {offer.quantity} {offer.unit_of_measure} de "
                      f"{content} {offer.content_unit} = ${price}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
