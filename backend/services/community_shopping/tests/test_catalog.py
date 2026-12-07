"""Catálogo de productos: tabla, lotes, contenido por unidad y datos iniciales."""

from sqlalchemy import select

from app.modules.catalog.models import ContentUnit, Product, ProductLot
from app.modules.catalog.seed import seed_products
from tests.conftest import API


def test_list_products_returns_active_products_with_lots(client, make_product):
    make_product("arroz", name="Arroz", lot_units=30, lot_price=90_000)
    make_product("harina", name="Harina", lot_units=25, lot_price=17_500, category="Abarrotes")
    make_product("viejo", name="Descontinuado", is_active=False)

    response = client.get(f"{API}/products")

    assert response.status_code == 200
    body = response.json()
    assert [p["id"] for p in body] == ["arroz", "harina"]  # ordenados por nombre
    arroz = body[0]
    assert arroz["unit"] == "UNIT"
    assert arroz["lots"] == [
        {
            "id": "arroz-lote-30",
            "units": 30,
            "price": 90_000,
            "reference_unit_price": 3_000,  # 90.000 / 30, sin envío
            "total_content": None,
        }
    ]


def test_product_shows_content_per_unit_and_lot_total(client, make_product):
    make_product(
        "arroz",
        lot_units=24,
        lot_price=28_800,
        content_amount=1000,
        content_unit=ContentUnit.G,
        presentation="Bolsa de 1 kg",
        origin="Chile",
        shelf_life_days=540,
        storage="Lugar fresco y seco",
    )

    body = client.get(f"{API}/products/arroz").json()

    assert body["content_amount"] == 1000
    assert body["content_unit"] == "G"
    assert body["presentation"] == "Bolsa de 1 kg"
    assert body["origin"] == "Chile"
    assert body["shelf_life_days"] == 540
    assert body["lots"][0]["total_content"] == 24_000  # 24 bolsas de 1 kg


def test_reference_unit_price_rounds_up(client, make_product):
    make_product("x", lot_units=30, lot_price=100_000)

    assert client.get(f"{API}/products/x").json()["lots"][0]["reference_unit_price"] == 3_334


def test_product_can_have_several_lots_and_hides_inactive_ones(client, session_factory, make_product):
    make_product("arroz", lot_units=30, lot_price=90_000, extra_lots=[(40, 116_000)])

    with session_factory() as db:
        db.add(ProductLot(id="arroz-lote-50", product_id="arroz", units=50, price=140_000, is_active=False))
        db.commit()

    lots = client.get(f"{API}/products/arroz").json()["lots"]

    assert [lot["units"] for lot in lots] == [30, 40]


def test_list_products_can_filter_by_category_and_search(client, make_product):
    make_product("arroz", name="Arroz grado 1", category="Abarrotes")
    make_product("leche", name="Leche entera", category="Lácteos", brand="La Granja")

    by_category = client.get(f"{API}/products", params={"category": "Lácteos"})
    by_name = client.get(f"{API}/products", params={"q": "ARROZ"})
    by_brand = client.get(f"{API}/products", params={"q": "granja"})

    assert [p["id"] for p in by_category.json()] == ["leche"]
    assert [p["id"] for p in by_name.json()] == ["arroz"]
    assert [p["id"] for p in by_brand.json()] == ["leche"]


def test_get_product(client, make_product):
    make_product("arroz", name="Arroz grado 1")

    response = client.get(f"{API}/products/arroz")

    assert response.status_code == 200
    assert response.json()["name"] == "Arroz grado 1"


def test_missing_or_inactive_product_is_404(client, make_product):
    make_product("viejo", is_active=False)

    assert client.get(f"{API}/products/no-existe").status_code == 404
    assert client.get(f"{API}/products/viejo").status_code == 404


def test_seed_loads_a_complete_catalog_once(session_factory):
    with session_factory() as db:
        seed_products(db)
        seed_products(db)  # idempotente

        products = list(db.scalars(select(Product)))

    assert len(products) >= 20
    assert not any("demo" in p.id for p in products)
    assert {p.category for p in products} == {"Comestibles", "Hogar"}
    assert len({p.name for p in products}) == len(products)  # un producto por tipo
    assert len({p.id for p in products}) == len(products)

    for product in products:
        assert len(product.lots) == 1
        assert product.lots[0].units > 0 and product.lots[0].price > 0
        assert product.presentation
        assert product.image_url == f"/productos/{product.id}.png"
        # contenido y unidad van siempre juntos
        assert (product.content_amount is None) == (product.content_unit is None)


def test_seed_adds_only_missing_products(session_factory, make_product):
    make_product("arroz-grado1-1kg", name="Arroz editado", lot_units=10, lot_price=10_000)

    with session_factory() as db:
        seed_products(db)
        arroz = db.get(Product, "arroz-grado1-1kg")

        assert arroz.name == "Arroz editado"  # no se pisa lo que ya existía
        assert len(arroz.lots) == 1 and arroz.lots[0].units == 10


def test_seed_lots_are_wholesale_20_to_40_percent_below_retail():
    from app.modules.catalog.seed import _CATALOG, _RETAIL_UNIT_PRICE
    from app.modules.orders.pricing import price_line

    assert {seed.id for seed in _CATALOG} == set(_RETAIL_UNIT_PRICE)

    for seed in _CATALOG:
        # Lo que paga cada persona por unidad, con el envío estimado (10 %) incluido.
        paid = price_line(1, seed.lot_units, seed.lot_price, 1000).unit_price
        discount = 1 - paid / _RETAIL_UNIT_PRICE[seed.id]

        assert 0.20 <= discount <= 0.40, (seed.id, round(discount, 2))
        assert seed.lot_units >= 6  # al por mayor: lotes de varias unidades
