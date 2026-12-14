"""REST y gRPC producen los MISMOS resultados para las mismas operaciones de negocio.

Se ejecuta un escenario completo por cada interfaz, a través de un adaptador que
devuelve datos normalizados (sin ids ni fechas) o un tipo de error común. Las dos
transcripciones deben ser idénticas: mismos precios, mismos estados, mismas
semánticas de error. Si una regla de negocio se implementara en una sola
interfaz, esta prueba lo detecta.
"""

import asyncio
import json
import re


from app.shared.database import Base
from app.shared.exceptions import ExternalServiceError
from tests.conftest import API, Aborted, FakeContext

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class ApiError(Exception):
    """Error normalizado: el mismo `kind` en REST (código HTTP) y gRPC (código de estado)."""

    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


REST_KINDS = {401: "unauthenticated", 403: "forbidden", 404: "not_found",
              409: "conflict", 422: "invalid", 502: "unavailable"}
GRPC_KINDS = {"UNAUTHENTICATED": "unauthenticated", "PERMISSION_DENIED": "forbidden",
              "NOT_FOUND": "not_found", "FAILED_PRECONDITION": "conflict",
              "INVALID_ARGUMENT": "invalid", "UNAVAILABLE": "unavailable"}


class Normalizer:
    """Sustituye ids por marcadores estables (#1, #2...) en orden de aparición.

    Las listas de objetos se ordenan ANTES de numerar: los ids reales son UUID aleatorios y el
    servicio no garantiza el orden entre filas "iguales" (dos productos con el mismo nombre, los
    renglones de una solicitud...), así que REST y gRPC podrían devolverlas en otro orden y
    numerarlas distinto. Ordenar después de numerar no sirve (sería circular).
    """

    def __init__(self):
        self.ids = {}

    def _stable_key(self, item):
        """Clave de orden independiente de los UUID nuevos: usa el marcador de los ya vistos
        (recursos creados antes en el escenario), `?` para los aún no vistos y oculta las fechas."""

        def mark(value, key=""):
            if isinstance(value, dict):
                return {k: mark(v, k) for k, v in value.items()}

            if isinstance(value, list):
                return [mark(v) for v in value]

            if key.endswith("_at"):
                return "<fecha>" if value else None

            if isinstance(value, str) and UUID_RE.match(value):
                return self.ids.get(value, "?")

            return value

        return json.dumps(mark(item), sort_keys=True, default=str)

    def __call__(self, value):
        if isinstance(value, dict):
            cleaned = {}

            for key, item in value.items():
                if key.endswith("_at"):
                    item = "<fecha>" if item else None
                item = self(item)

                if item in (None, "", []):          # ausente == vacío en proto3
                    continue

                cleaned[key] = item

            return cleaned

        if isinstance(value, list):
            if value and all(isinstance(item, dict) for item in value):
                value = sorted(value, key=self._stable_key)

            return [self(item) for item in value]

        if isinstance(value, str) and UUID_RE.match(value):
            return self.ids.setdefault(value, f"#{len(self.ids) + 1}")

        return value


# ------------------------------------------------------------------- adaptadores

class RestAdapter:
    def __init__(self, client, headers):
        self.client, self.headers, self.norm = client, headers, Normalizer()

    def _send(self, method, url, **kwargs):
        response = self.client.request(method, API + url, headers=self.headers, **kwargs)

        if response.status_code >= 400:
            raise ApiError(REST_KINDS[response.status_code])

        return self.norm(response.json())

    # proveedores
    def create_supplier(self, **data): return self._send("POST", "/suppliers", json=data)
    def get_supplier(self, id): return self._send("GET", f"/suppliers/{id}")
    def update_supplier(self, id, changes): return self._send("PATCH", f"/suppliers/{id}", json=changes)
    def deactivate_supplier(self, id): return self._send("DELETE", f"/suppliers/{id}")
    def list_suppliers(self, include_inactive=False):
        return self._send("GET", "/suppliers", params={"include_inactive": include_inactive})

    # catálogo
    def create_product(self, supplier_id, **data): return self._send("POST", f"/suppliers/{supplier_id}/products", json=data)
    def get_product(self, id, include_inactive=False):
        return self._send("GET", f"/catalog/{id}", params={"include_inactive": include_inactive})
    def list_catalog(self, **filters):
        return self._send("GET", "/catalog", params={k: v for k, v in filters.items() if v is not None})
    def update_product(self, id, changes): return self._send("PATCH", f"/products/{id}", json=changes)
    def create_offer(self, product_id, **data):
        return self._send("POST", f"/products/{product_id}/offers", json={k: v for k, v in data.items() if v is not None})
    def update_offer(self, id, changes): return self._send("PATCH", f"/offers/{id}", json=changes)
    def deactivate_offer(self, id): return self._send("DELETE", f"/offers/{id}")

    # solicitudes
    def create_purchase(self, supplier_id, items, address, email, source_order_id=None):
        body = {"supplier_id": supplier_id, "delivery_address": address, "contact_email": email,
                "items": [{"lot_offer_id": o, "number_of_lots": n} for o, n in items]}
        if source_order_id:
            body["source_order_id"] = source_order_id
        return self._send("POST", "/purchase-requests", json=body)
    def get_purchase(self, id): return self._send("GET", f"/purchase-requests/{id}")
    def list_purchases(self, status=None):
        return self._send("GET", "/purchase-requests", params={"status": status} if status else None)
    def set_status(self, id, status): return self._send("PATCH", f"/purchase-requests/{id}/status", json={"status": status})
    def send(self, id): return self._send("POST", f"/purchase-requests/{id}/send")


def _is_repeated(field):
    # `label` se eliminó en protobuf recientes; `is_repeated` no existe en las antiguas.
    return field.is_repeated if hasattr(field, "is_repeated") else field.label == field.LABEL_REPEATED


def message_to_dict(message):
    """Mensaje protobuf -> dict (todos los campos; los opcionales ausentes = None)."""
    out = {}

    for field in message.DESCRIPTOR.fields:
        name = field.name
        value = getattr(message, name)

        if _is_repeated(field):
            out[name] = [message_to_dict(v) if field.message_type else v for v in value]
        elif field.message_type is not None:
            if not message.HasField(name):
                out[name] = None
            elif field.message_type.full_name == "google.protobuf.Timestamp":
                out[name] = "<fecha>"
            else:
                out[name] = message_to_dict(value)
        else:
            try:
                present = message.HasField(name)       # solo los campos `optional` tienen presencia
            except ValueError:
                present = True

            if not present:
                out[name] = None
            elif field.enum_type is not None:
                out[name] = field.enum_type.values_by_number[value].name.removeprefix("PURCHASE_REQUEST_STATUS_")
            else:
                out[name] = value

    return out


class GrpcAdapter:
    def __init__(self, servicers, pb):
        self.s, self.pb, self.norm = servicers, pb, Normalizer()

    def _call(self, method, request, unwrap=None):
        try:
            response = asyncio.run(method(request, FakeContext()))
        except Aborted as aborted:
            raise ApiError(GRPC_KINDS[aborted.code.name]) from None

        data = message_to_dict(response)

        return self.norm(data[unwrap] if unwrap else data)

    @staticmethod
    def _text(changes):
        """REST borra con null; gRPC borra con cadena vacía."""
        return {k: ("" if v is None else v) for k, v in changes.items()}

    # proveedores
    def create_supplier(self, **d):
        return self._call(self.s.suppliers.CreateSupplier, self.pb.CreateSupplierRequest(**{k: v for k, v in d.items() if v is not None}))
    def get_supplier(self, id): return self._call(self.s.suppliers.GetSupplier, self.pb.GetSupplierRequest(id=id))
    def update_supplier(self, id, changes):
        return self._call(self.s.suppliers.UpdateSupplier, self.pb.UpdateSupplierRequest(id=id, **self._text(changes)))
    def deactivate_supplier(self, id):
        return self._call(self.s.suppliers.DeactivateSupplier, self.pb.DeactivateSupplierRequest(id=id))
    def list_suppliers(self, include_inactive=False):
        return self._call(self.s.suppliers.ListSuppliers, self.pb.ListSuppliersRequest(include_inactive=include_inactive), "suppliers")

    # catálogo
    def create_product(self, supplier_id, **d):
        return self._call(self.s.catalog.CreateProduct, self.pb.CreateProductRequest(supplier_id=supplier_id, **{k: v for k, v in d.items() if v is not None}))
    def get_product(self, id, include_inactive=False):
        return self._call(self.s.catalog.GetProduct, self.pb.GetProductRequest(id=id, include_inactive=include_inactive))
    def list_catalog(self, **f):
        return self._call(self.s.catalog.ListCatalog, self.pb.ListCatalogRequest(**{k: v for k, v in f.items() if v is not None}), "products")
    def update_product(self, id, changes):
        return self._call(self.s.catalog.UpdateProduct, self.pb.UpdateProductRequest(id=id, **self._text(changes)))
    def create_offer(self, product_id, **d):
        return self._call(self.s.catalog.CreateLotOffer, self.pb.CreateLotOfferRequest(product_id=product_id, **{k: v for k, v in d.items() if v is not None}))
    def update_offer(self, id, changes):
        return self._call(self.s.catalog.UpdateLotOffer, self.pb.UpdateLotOfferRequest(id=id, **self._text(changes)))
    def deactivate_offer(self, id):
        return self._call(self.s.catalog.DeactivateLotOffer, self.pb.DeactivateLotOfferRequest(id=id))

    # solicitudes
    def create_purchase(self, supplier_id, items, address, email, source_order_id=None):
        extra = {"source_order_id": source_order_id} if source_order_id else {}
        request = self.pb.CreatePurchaseRequestRequest(
            supplier_id=supplier_id, delivery_address=address, contact_email=email,
            items=[self.pb.PurchaseItemInput(lot_offer_id=o, number_of_lots=n) for o, n in items], **extra)
        return self._call(self.s.purchases.CreatePurchaseRequest, request)
    def get_purchase(self, id): return self._call(self.s.purchases.GetPurchaseRequest, self.pb.GetPurchaseRequestRequest(id=id))
    def list_purchases(self, status=None):
        extra = {"status": getattr(self.pb, f"PURCHASE_REQUEST_STATUS_{status}")} if status else {}
        return self._call(self.s.purchases.ListPurchaseRequests, self.pb.ListPurchaseRequestsRequest(**extra), "purchase_requests")
    def set_status(self, id, status):
        return self._call(self.s.purchases.UpdatePurchaseStatus,
                          self.pb.UpdatePurchaseStatusRequest(id=id, status=getattr(self.pb, f"PURCHASE_REQUEST_STATUS_{status}")))
    def send(self, id): return self._call(self.s.purchases.SendPurchaseRequest, self.pb.SendPurchaseRequestRequest(id=id))


# ------------------------------------------------------------------- escenario

def run_scenario(api, notifier):
    """Mismo recorrido de negocio para cualquier interfaz. Devuelve la transcripción."""
    log = []

    def step(label, operation):
        try:
            log.append((label, operation()))
        except ApiError as error:
            log.append((label, f"ERROR:{error.kind}"))

        return log[-1][1]

    zero = "00000000-0000-0000-0000-000000000001"
    raw = lambda result: result if isinstance(result, dict) else None   # noqa: E731

    # --- proveedores
    south = step("crear proveedor", lambda: api.create_supplier(
        name="Mayorista Sur", email="ventas@mayoristasur.cl", rut="76.123.456-7", phone="123", address="Av. 1"))
    north = step("crear otro proveedor", lambda: api.create_supplier(name="Distribuidora Norte", email="n@norte.cl"))
    sid, nid = _ids(api, south), _ids(api, north)
    step("proveedor inválido", lambda: api.create_supplier(name="", email="x@x.cl"))
    step("correo inválido", lambda: api.create_supplier(name="X", email="malo"))
    step("obtener proveedor", lambda: api.get_supplier(sid))
    step("proveedor inexistente", lambda: api.get_supplier(zero))
    step("editar proveedor", lambda: api.update_supplier(sid, {"name": "Mayorista Sur SpA", "phone": None}))
    step("edición vacía", lambda: api.update_supplier(sid, {}))
    step("listar proveedores", lambda: api.list_suppliers())

    # --- catálogo
    rice = step("crear producto", lambda: api.create_product(sid, name="Arroz grado 1", brand="Tucapel", category="Granos", description="Grado 1"))
    rice_n = step("crear mismo producto otro proveedor", lambda: api.create_product(nid, name="Arroz grado 1", brand="Tucapel", category="Granos"))
    step("producto de proveedor inexistente", lambda: api.create_product(zero, name="X"))
    pid, pnid = _ids(api, rice), _ids(api, rice_n)
    small = step("oferta 10 x $8.000", lambda: api.create_offer(pid, quantity=10, unit_of_measure="bolsa", unit_content="1", content_unit="kg", total_price="8000"))
    large = step("oferta 100 x $72.000", lambda: api.create_offer(pid, quantity=100, unit_of_measure="bolsa", unit_content="1", content_unit="kg", total_price="72000"))
    cheap = step("oferta centavos", lambda: api.create_offer(pid, quantity=1, unit_of_measure="u", unit_content="0.5", content_unit="L", total_price="0.10"))
    foreign = step("oferta de otro proveedor", lambda: api.create_offer(pnid, quantity=5, unit_of_measure="bolsa", total_price="4000"))
    step("oferta de producto inexistente", lambda: api.create_offer(zero, quantity=1, unit_of_measure="u", total_price="1"))
    step("oferta con precio negativo", lambda: api.create_offer(pid, quantity=1, unit_of_measure="u", total_price="-1"))
    step("oferta con 0 unidades", lambda: api.create_offer(pid, quantity=0, unit_of_measure="u", total_price="1"))
    step("oferta con 3 decimales", lambda: api.create_offer(pid, quantity=1, unit_of_measure="u", total_price="1.005"))
    step("contenido sin unidad", lambda: api.create_offer(pid, quantity=1, unit_of_measure="u", unit_content="1", total_price="1"))
    step("obtener producto con ofertas", lambda: api.get_product(pid))
    step("catálogo unificado", lambda: api.list_catalog())
    step("catálogo por nombre y categoría", lambda: api.list_catalog(name="arroz", category="granos"))
    step("catálogo por proveedor", lambda: api.list_catalog(supplier_id=nid))
    step("editar producto", lambda: api.update_product(pid, {"brand": "Miraflores", "description": None}))
    oid_small, oid_large, oid_cheap, oid_foreign = (_ids(api, o) for o in (small, large, cheap, foreign))

    # --- solicitudes
    ok = step("crear solicitud", lambda: api.create_purchase(
        sid, [(oid_small, 3), (oid_large, 2)], "Av. Los Carrera 1234", "compras@comunidad.cl", source_order_id="11111111-2222-3333-4444-555555555555"))
    rid = _ids(api, ok)
    step("total sin errores de float", lambda: api.create_purchase(sid, [(oid_cheap, 3)], "x", "a@b.cl"))
    step("oferta de otro proveedor", lambda: api.create_purchase(sid, [(oid_small, 1), (oid_foreign, 1)], "x", "a@b.cl"))
    step("oferta inexistente", lambda: api.create_purchase(sid, [(zero, 1)], "x", "a@b.cl"))
    step("proveedor inexistente", lambda: api.create_purchase(zero, [(oid_small, 1)], "x", "a@b.cl"))
    step("cero lotes", lambda: api.create_purchase(sid, [(oid_small, 0)], "x", "a@b.cl"))
    step("lotes negativos", lambda: api.create_purchase(sid, [(oid_small, -2)], "x", "a@b.cl"))
    step("oferta repetida", lambda: api.create_purchase(sid, [(oid_small, 1), (oid_small, 2)], "x", "a@b.cl"))
    step("correo de contacto inválido", lambda: api.create_purchase(sid, [(oid_small, 1)], "x", "malo"))

    # El proveedor cambia precio y presentación: la solicitud ya creada no cambia.
    step("subir precio", lambda: api.update_offer(oid_small, {"total_price": "9999", "quantity": 20}))
    step("snapshot intacto", lambda: api.get_purchase(rid))
    step("desactivar oferta", lambda: api.deactivate_offer(oid_small))
    step("producto solo con ofertas activas", lambda: api.get_product(pid))
    step("producto con todas las ofertas", lambda: api.get_product(pid, include_inactive=True))
    step("oferta inactiva rechazada", lambda: api.create_purchase(sid, [(oid_small, 1)], "x", "a@b.cl"))

    # --- estados y envío
    step("DRAFT -> CONFIRMED inválido", lambda: api.set_status(rid, "CONFIRMED"))
    step("SENT a mano inválido", lambda: api.set_status(rid, "SENT"))
    step("FAILED a mano inválido", lambda: api.set_status(rid, "FAILED"))
    step("DRAFT -> PENDING_SEND", lambda: api.set_status(rid, "PENDING_SEND"))
    sent_before = len(notifier.sent)
    step("enviar", lambda: api.send(rid))
    step("reenviar (idempotente)", lambda: api.send(rid))
    log.append(("correos enviados", len(notifier.sent) - sent_before))
    step("SENT -> CONFIRMED", lambda: api.set_status(rid, "CONFIRMED"))
    step("CONFIRMED es final", lambda: api.set_status(rid, "CANCELLED"))
    step("enviar solicitud confirmada", lambda: api.send(rid))
    step("enviar solicitud inexistente", lambda: api.send(zero))

    # Fallo de SMTP: 502/UNAVAILABLE, la solicitud queda FAILED y se puede reintentar.
    second = step("crear otra solicitud", lambda: api.create_purchase(sid, [(oid_large, 1)], "Calle 2", "otro@comunidad.cl"))
    sid2 = _ids(api, second)
    notifier.error = ExternalServiceError("Could not send the purchase request email")
    step("enviar con SMTP caído", lambda: api.send(sid2))
    step("estado tras el fallo", lambda: api.get_purchase(sid2))
    notifier.error = None
    step("reintentar", lambda: api.send(sid2))
    step("listar por estado SENT", lambda: api.list_purchases("SENT"))
    step("listar por estado CONFIRMED", lambda: api.list_purchases("CONFIRMED"))

    # --- desactivación
    step("desactivar proveedor", lambda: api.deactivate_supplier(sid))
    step("catálogo sin proveedor inactivo", lambda: api.list_catalog())
    step("solicitud a proveedor inactivo", lambda: api.create_purchase(sid, [(oid_large, 1)], "x", "a@b.cl"))
    step("proveedores con inactivos", lambda: api.list_suppliers(include_inactive=True))

    return log


def _ids(api, result):
    """El id real (sin normalizar) del último recurso creado: se recupera del normalizador."""
    # El normalizador asigna #n por orden de aparición; la inversa da el UUID real.
    token = result["id"]

    return next(real for real, mark in api.norm.ids.items() if mark == token)


def normalized_email(message):
    return {
        "supplier_name": message.supplier_name,
        "supplier_email": message.supplier_email,
        "delivery_address": message.delivery_address,
        "contact_email": message.contact_email,
        "currency": message.currency,
        "total_price": str(message.total_price),
        "lines": sorted((l.product_name, l.presentation, l.number_of_lots, str(l.unit_price), str(l.subtotal)) for l in message.lines),
    }


def test_rest_and_grpc_produce_identical_results(client, admin, servicers, pb, notifier, engine):
    rest_log = run_scenario(RestAdapter(client, admin), notifier)

    # Cada interfaz parte de una base de datos vacía: si no, la segunda corrida lista también
    # los proveedores y productos que creó la primera.
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    grpc_log = run_scenario(GrpcAdapter(servicers, pb), notifier)

    assert len(rest_log) == len(grpc_log)
    for rest_entry, grpc_entry in zip(rest_log, grpc_log):
        assert rest_entry == grpc_entry, f"REST y gRPC difieren en: {rest_entry[0]}"

    # Los correos que salieron por cada interfaz son idénticos (salvo el id de la solicitud).
    assert len(notifier.sent) == 4
    assert [normalized_email(m) for m in notifier.sent[:2]] == [normalized_email(m) for m in notifier.sent[2:]]


def test_the_scenario_really_exercises_success_and_error_paths(servicers, pb, notifier):
    """Guarda contra una comparación vacía: el escenario produce datos y errores de cada tipo."""
    log = run_scenario(GrpcAdapter(servicers, pb), notifier)
    outcomes = [entry for _, entry in log if isinstance(entry, str) and entry.startswith("ERROR:")]
    successes = [entry for _, entry in log if isinstance(entry, (dict, list))]

    assert len(successes) > 30
    assert {o for o in outcomes} == {
        "ERROR:invalid", "ERROR:not_found", "ERROR:conflict", "ERROR:unavailable"}
    labelled = dict(log)
    assert labelled["crear solicitud"]["total_price"] == "168000.00"
    assert labelled["total sin errores de float"]["total_price"] == "0.30"
    assert labelled["snapshot intacto"]["total_price"] == "168000.00"
    assert labelled["estado tras el fallo"]["status"] == "FAILED"
    assert labelled["reintentar"]["status"] == "SENT"
    assert labelled["correos enviados"] == 1