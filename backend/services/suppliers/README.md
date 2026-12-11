# Suppliers

Microservicio de **proveedores mayoristas, catálogo de lotes y solicitudes de compra** de la
aplicación de compras comunitarias. Es independiente de los demás servicios: tiene su propia
base de datos PostgreSQL y no conoce comunidades, usuarios, participantes ni pagos.

- **gRPC** (`grpc.aio`): interfaz principal entre microservicios (p. ej. CommunityShopping).
- **REST** (FastAPI): interfaz HTTP **privada** para administración y para el catálogo del frontend.
- **Una sola lógica de negocio** compartida por ambas interfaces.

---

## 1. Responsabilidades

1. Registrar, consultar, editar y desactivar **proveedores**.
2. Administrar el **catálogo de productos** de cada proveedor.
3. Definir varias **presentaciones comerciales (lotes)** por producto, cada una con su precio.
4. Consultar productos y ofertas en un **catálogo unificado** que identifica al proveedor.
5. Crear **solicitudes de compra** dirigidas a *un* proveedor, con precios calculados en el backend.
6. Simular la comunicación comercial: **enviar la solicitud por correo** (Mailpit en desarrollo).

No administra comunidades, usuarios, participantes ni pagos.

## 2. Arquitectura híbrida REST + gRPC

```
        Frontend ──► API Gateway / backend de acceso ──┐
                                                       ▼ (red privada)
 CommunityShopping ───────── gRPC :50051 ───►  ┌──────────────────┐
                                               │    Suppliers     │
                         REST  :8000  ◄────────│  (un proceso,    │
                                               │   dos servidores)│
                                               └───┬──────────┬───┘
                                                   │          │ SMTP
                                             PostgreSQL     Mailpit
```

```
FastAPI (rutas)  ──┐                                   ┌── PurchaseOrderNotifier (puerto)
                   ├──►  services (lógica de negocio) ─┤        └─ SMTP / Mailpit
gRPC (servicers) ──┘            │                      └── repositories ──► PostgreSQL
                       app/composition.py
```

- **Los routers REST y los servicers gRPC solo traducen formatos y delegan.** Ninguno contiene
  reglas de negocio ni toca repositorios (lo verifica `tests/test_architecture.py`).
- `app/composition.py` es el único lugar que construye repositorios y servicios; REST y gRPC lo usan.
- Los servicios son síncronos (igual que en el resto del proyecto: SQLAlchemy 2.0 + psycopg3). Los
  handlers `grpc.aio` los ejecutan con `asyncio.to_thread`, cada operación con su propia sesión,
  para no bloquear el bucle de eventos.
- **Un proceso, dos servidores:** uvicorn sirve REST y el `lifespan` de FastAPI arranca el servidor
  gRPC en el mismo bucle de eventos, y lo detiene con gracia (`GRPC_SHUTDOWN_GRACE_SECONDS`) al cerrar.
  Si no puede enlazar el puerto gRPC o falta la clave JWT, el servicio **no arranca**.
- Módulos aislados: se importan entre sí **solo** a través de `public.py`.

### Estructura

```text
suppliers/
├── app/
│   ├── main.py                 # FastAPI + ciclo de vida de REST y gRPC
│   ├── composition.py          # cableado de servicios (compartido REST/gRPC)
│   ├── dependencies.py         # dependencias FastAPI: sesión, servicios, JWT y permisos
│   ├── grpc_server/            # server, interceptor de auth, servicers, conversores, errores
│   ├── proto/suppliers.proto   # contrato gRPC (+ *_pb2*.py generados, no versionados)
│   ├── modules/
│   │   ├── suppliers/          # api · models · repositories · schemas · services · public.py
│   │   ├── catalog/            # productos y ofertas de lote
│   │   ├── purchase_requests/  # solicitudes, estados, envío
│   │   └── notifications/      # puerto del notificador, SMTP, plantilla HTML
│   └── shared/                 # config, database, exceptions, security, validation
├── alembic/                    # migraciones
├── scripts/                    # generate_proto.py · make_token.py
├── tests/
├── Dockerfile · docker-compose.yml · requirements*.txt · .env.example
```

> Adaptada a las convenciones de `community_shopping` (capas por módulo, `public.py`, `/api/v1`,
> Alembic en la raíz), no a la estructura plana orientativa del enunciado.

---

## 3. Modelo de datos

```
suppliers 1 ───< catalog_products 1 ───< lot_offers
    │                                         ▲
    │                                         │ (referencia, sin cascada)
    └───< purchase_requests 1 ───< purchase_request_items
              │
              └─ source_order_id  (UUID de OTRO servicio, sin clave foránea)
```

| Tabla | Campos principales |
|---|---|
| `suppliers` | `id` UUID, `name`, `rut`?, `email`, `phone`?, `address`?, `is_active`, `created_at`, `updated_at` |
| `catalog_products` | `id`, `supplier_id`→suppliers, `name`, `description`?, `category`?, `brand`?, `is_active`, fechas |
| `lot_offers` | `id`, `product_id`→products, `quantity`, `unit_of_measure`, `unit_content`?, `content_unit`?, `total_price`, `currency` (CLP), `is_active`, fechas |
| `purchase_requests` | `id`, `supplier_id`, `source_order_id`?, `delivery_address`, `contact_email`, `status`, `total_price`, **`currency`**, **`sent_at`**?, **`last_error`**?, fechas |
| `purchase_request_items` | `id`, `purchase_request_id`, `lot_offer_id`, `product_name`, `lot_quantity`, `unit_of_measure`, **`unit_content`**?, **`content_unit`**?, `number_of_lots`, `unit_price`, `subtotal` |

Los campos en **negrita** no estaban en el enunciado y se añadieron con motivo:
`currency` (un total sin moneda no es interpretable y por eso se exige una sola moneda por
solicitud), `unit_content`/`content_unit` (sin ellos el snapshot no podría describir la
presentación "10 bolsas de 1 kg" que debe aparecer en el correo), y `sent_at`/`last_error`
(diagnosticar un envío fallido).

**Lote:** distingue tres datos que no deben confundirse. En *"10 bolsas de 1 kg a $8.000"*:
`quantity = 10` (unidades del lote), `unit_content = 1 kg` (contenido de cada unidad) y
`total_price = 8000` (precio de **todo** el lote). Un producto puede tener varias ofertas
independientes (10 bolsas a $8.000, 100 bolsas a $72.000).

**Dinero:** `Decimal` / `NUMERIC(14,2)` en todas partes. Nunca `float`: se rechaza explícitamente
(`0.10 × 3` da exactamente `0.30`). Máximo 2 decimales (no se redondea en silencio). Los precios
viajan como **texto decimal** (`"8000.00"`) tanto en REST como en gRPC.

**Snapshots:** cada línea de una solicitud copia nombre, presentación, precio y cantidad. Cambiar
o desactivar después la oferta **no** altera solicitudes anteriores. Desactivar nunca borra.

## 4. Reglas de negocio

| # | Regla | Resultado |
|---|---|---|
| 1 | No hay ofertas para productos inexistentes | 404 / `NOT_FOUND` |
| 2 | Solicitud solo a proveedores existentes y activos | 404 · 409 / `NOT_FOUND` · `FAILED_PRECONDITION` |
| 3 | Las ofertas de la solicitud deben estar activas (oferta **y** producto) | 409 / `FAILED_PRECONDITION` |
| 4 | Todas las ofertas pertenecen al proveedor indicado | 422 / `INVALID_ARGUMENT` |
| 5 | Lotes enteros y > 0 | 422 / `INVALID_ARGUMENT` |
| 6 | Precios ≥ 0, sin float, máx. 2 decimales | 422 / `INVALID_ARGUMENT` |
| 7–8 | El total sale de los precios **almacenados**: `SUM(number_of_lots × unit_price)`. El cliente **no puede** enviar precios (ni existe el campo; REST rechaza `unit_price`/`total_price` con 422) | — |
| 9 | Solicitud y líneas se guardan en **una transacción** | — |
| 10–11 | Desactivar no borra; las solicitudes conservan precios y cantidades originales | — |
| 12 | Una solicitud = un proveedor (para varios, solicitudes independientes) | — |
| + | Una oferta no puede repetirse en una solicitud; todas deben compartir moneda; máx. 100 líneas | 422 |

**Catálogo por defecto = lo comprable:** productos activos, de proveedores activos, con al menos una
oferta activa, mostrando solo sus ofertas activas. `include_inactive=true` muestra todo.

## 5. Estados de las solicitudes

```
DRAFT ──► PENDING_SEND ──► SENT ──► CONFIRMED   (final)
  │            │  ▲          ├────► REJECTED    (final)
  │            ▼  │          └────► CANCELLED   (final)
  │          FAILED           
  └────────────► CANCELLED  (también desde PENDING_SEND y FAILED)
```

- **`SENT` ≠ `CONFIRMED`:** que el correo salga no significa que el proveedor acepte. No hay
  confirmaciones automáticas: `CONFIRMED`/`REJECTED` se registran manualmente con
  `PATCH …/status` cuando el proveedor responde.
- **`SENT` y `FAILED` no se pueden fijar a mano** (409): los establece solo la operación *enviar*,
  porque reflejan un envío real.
- Cancelar tras `SENT` solo deja constancia local; **no avisa al proveedor**.
- Transición inválida → 409 / `FAILED_PRECONDITION`.

### Envío por correo: idempotencia y fallos

- El correo se envía **solo** al invocar *enviar* (REST `POST …/send` o gRPC `SendPurchaseRequest`).
- Con la fila bloqueada (`SELECT … FOR UPDATE`), dos envíos simultáneos se serializan: el segundo ve
  `SENT` y **no reenvía**. Reintentar una solicitud ya `SENT` devuelve el estado actual (idempotente).
- Si el envío falla (SMTP caído, rechazo…) la solicitud queda `FAILED` con `last_error`
  (p. ej. `Email delivery failed: ConnectionRefusedError`, sin hosts ni credenciales) y la llamada
  responde **502 / `UNAVAILABLE`**. Se puede reintentar.
- El correo lleva un `Message-ID` estable por solicitud y `Reply-To` = correo de contacto.
- Límite conocido: el correo es *at-least-once*. Si el proceso muere después de que el servidor SMTP
  aceptó el mensaje pero antes de guardar `SENT`, un reintento reenviará (el `Message-ID` igual permite
  reconocerlo como duplicado).

---

## 6. Variables de entorno

Ver `.env.example`. Las principales:

| Variable | Por defecto | Descripción |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://postgres:postgres@localhost:5432/suppliers` | Base de datos **propia** del servicio |
| `JWT_VERIFICATION_KEY` | — (**obligatoria**) | Secreto HS* (≥ 32 caracteres) o clave **pública** PEM (RS*/ES*). Sin ella el servicio no arranca |
| `JWT_ALGORITHM` | `HS256` | `HS256/384/512`, `RS256/384/512`, `ES256/384/512` (nunca `none`) |
| `JWT_ISSUER` / `JWT_AUDIENCE` | vacío / — | Si se definen, se exigen en el token. **Recomendado** fijar la audiencia (`suppliers`) |
| `GRPC_ENABLED` · `GRPC_HOST` · `GRPC_PORT` | `true` · `0.0.0.0` · `50051` | Servidor gRPC |
| `GRPC_TLS_CERT_FILE` · `GRPC_TLS_KEY_FILE` | vacío | Activan TLS en el puerto gRPC |
| `GRPC_TLS_CLIENT_CA_FILE` | vacío | Además exige certificado de cliente (mTLS) |
| `SMTP_HOST` · `SMTP_PORT` | `localhost` · `1025` | Mailpit en desarrollo |
| `SMTP_USERNAME` · `SMTP_PASSWORD` · `SMTP_STARTTLS` · `SMTP_USE_SSL` | — | SMTP real |
| `SMTP_TIMEOUT_SECONDS` · `MAIL_FROM` | `10` · `compras@community-shopping.local` | |
| `APP_ENV` | `development` | `production` desactiva `/docs` y `/openapi.json` |

## 7. Ejecutar localmente

Requiere Python 3.12+, PostgreSQL y (opcional) Mailpit.

```bash
cd backend/services/suppliers
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env        # y completa JWT_VERIFICATION_KEY (ver .env.example)

python scripts/generate_proto.py        # genera el código gRPC desde el .proto
alembic upgrade head                    # crea las tablas
uvicorn app.main:app --reload --port 8000   # REST :8000 + gRPC :50051
```

Token de desarrollo (Suppliers solo *valida* tokens; en producción los emite el servicio de identidad):

```bash
python scripts/make_token.py                                   # todos los permisos
python scripts/make_token.py --sub community-shopping --scope "catalog:read purchases:write"
```

## 8. Ejecutar con Docker

```bash
cp .env.example .env                    # define JWT_VERIFICATION_KEY y POSTGRES_PASSWORD
docker network create community_shopping_services   # una sola vez para todo el backend
docker compose up --build
docker compose exec suppliers python scripts/seed_demo.py   # opcional: catálogo de demostración
```

| Servicio | Acceso |
|---|---|
| REST | `http://localhost:8001` (solo localhost; docs en `/docs`) |
| gRPC | `localhost:50051` (solo localhost) · `suppliers:50051` dentro de la red `community_shopping_services` |
| Mailpit (correos) | `http://localhost:8025` |
| PostgreSQL | no se publica |

El compose tiene su **propia** base de datos y no interfiere con el de `community_shopping`.
Los puertos publicados en `127.0.0.1` son **solo para desarrollo**: en producción se quitan; REST es
privado (lo consume un gateway por la red interna) y gRPC solo lo alcanzan los microservicios
autorizados. **Ocultar los puertos no es la defensa:** ambas interfaces exigen JWT y permisos.

### Integración con Community Shopping

Ambos servicios ya están conectados (`../community_shopping`): comparten la red externa
`community_shopping_services` y Community Shopping llega a `suppliers:50051`. Su cliente y
su contrato están documentados en `../community_shopping/docs/suppliers-service.md`.

1. **Una sola vez:** `docker network create community_shopping_services`.
2. **Secreto compartido.** El valor de `JWT_VERIFICATION_KEY` de este servicio debe ser
   **exactamente** el `SUPPLIERS_JWT_KEY` del `.env` de Community Shopping:
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   Si usas `JWT_AUDIENCE`/`JWT_ISSUER`, Community Shopping debe configurar los mismos
   (`SUPPLIERS_JWT_AUDIENCE`/`SUPPLIERS_JWT_ISSUER`).
3. **Catálogo.** Los productos de un pedido son referencias lógicas a los ids de este catálogo:
   `docker compose exec suppliers python scripts/seed_demo.py` carga productos de demostración
   e imprime sus ids.

Qué usa Community Shopping de este servicio: `GetProduct` y `ListCatalog` (validar y mostrar
productos), y `Create/List/Get/SendPurchaseRequest` (comprar para un pedido `CLOSED`, con
`source_order_id` = id del pedido). Solo pide `catalog:read`, `purchases:read`,
`purchases:write` y `purchases:send`: **nunca `catalog:write`**.

El `.proto` lo define este servicio; Community Shopping tiene una copia que su test
`test_suppliers_contract.py` compara con esta. **Si cambias `app/proto/suppliers.proto`, hazlo de
forma compatible y copia el archivo a `../community_shopping/app/proto/`.**

## 9. Migraciones (Alembic)

```bash
alembic upgrade head                 # aplicar
alembic downgrade -1                 # revertir la última
alembic revision -m "descripcion"    # nueva migración (escríbela a mano, ver 0001)
```

La migración inicial es `alembic/versions/0001_initial_schema.py`. **No se usa `create_all()`** fuera de
las pruebas. `tests/test_migrations.py` verifica que la migración sube, baja y coincide con los modelos.

## 10. Generar código desde Protocol Buffers

El código generado depende de la versión de protobuf instalada, por eso **no se versiona**:

```bash
python scripts/generate_proto.py
# equivale a (desde la raíz del servicio):
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. --pyi_out=. app/proto/suppliers.proto
```

Genera `app/proto/suppliers_pb2.py`, `suppliers_pb2_grpc.py` y `.pyi`. El `Dockerfile` lo hace en el
build. Se invoca con `-I.` y la ruta `app/proto/suppliers.proto` para que los imports generados sean
`from app.proto import suppliers_pb2`.

## 11. Pruebas

```bash
pip install -r requirements-dev.txt
pytest                      # todo (genera el código gRPC si falta)
pytest -m "not grpc_server" # sin los servidores gRPC reales en proceso
pytest --cov=app
```

Usan SQLite en memoria y un notificador simulado: **no dependen de servicios externos**. Para correr
contra PostgreSQL: `TEST_DATABASE_URL=postgresql+psycopg://… pytest`.

| Archivo | Cubre |
|---|---|
| `test_suppliers`, `test_catalog`, `test_purchase_requests` | Reglas de negocio, precios, snapshots, estados, envío, transaccionalidad |
| `test_notifications`, `test_smtp_wire` | Correo: contenido, plantilla, escape HTML, errores SMTP; intercambio SMTP real por socket |
| `test_security`, `test_grpc_auth`, `test_rest` | JWT, permisos por endpoint/RPC, 401/403 |
| `test_grpc_servicers`, `test_grpc_server` | Operaciones gRPC (directas y con servidor `grpc.aio` real) |
| `test_parity` | **REST y gRPC dan resultados idénticos** para el mismo escenario |
| `test_architecture`, `test_migrations`, `test_config` | Aislamiento de módulos, sin float, migraciones, arranque seguro |

---

## 12. Seguridad

Ambas interfaces comparten `app/shared/security.py`. Suppliers **no tiene usuarios ni credenciales**:
solo valida JWT.

### Contrato del token

El servicio de referencia aún no implementa autenticación y el servicio de identidad todavía no existe,
así que **este es el contrato que Suppliers exige** (ajústalo cuando Users defina el suyo):

| Claim | Obligatorio | Uso |
|---|---|---|
| `exp` | sí | Expiración |
| `sub` | sí | Quién llama (usuario o microservicio) |
| `iss`, `aud` | si `JWT_ISSUER`/`JWT_AUDIENCE` están definidos | Emisor y destinatario |
| `scope` (texto o lista) y/o `permissions` (lista) | — | Permisos concedidos |
| `roles` con `"admin"` | — | Concede todos los permisos |

| Permiso | Permite |
|---|---|
| `catalog:read` | Consultar proveedores, catálogo y ofertas |
| `catalog:write` | Crear/editar/desactivar proveedores, productos y ofertas |
| `purchases:read` | Consultar solicitudes |
| `purchases:write` | Crear solicitudes y cambiar su estado |
| `purchases:send` | Enviar la solicitud al proveedor |

- **REST:** `Authorization: Bearer <jwt>`; 401 sin token/inválido/expirado (`WWW-Authenticate: Bearer`),
  403 sin el permiso. La autenticación se resuelve **antes** de validar el cuerpo. Sin CORS: la API no
  se consume desde navegadores.
- **gRPC:** metadata `authorization: Bearer <jwt>`. Un único **interceptor** autentica y autoriza cada
  método (`UNAUTHENTICATED` / `PERMISSION_DENIED`); los métodos no declarados se **deniegan** por
  defecto. Estar en la red de Docker no concede acceso.
- El algoritmo lo fija la configuración, no el token (se rechaza `alg: none` y la confusión HS/RS).
- **TLS:** `GRPC_TLS_CERT_FILE` + `GRPC_TLS_KEY_FILE` (y `GRPC_TLS_CLIENT_CA_FILE` para mTLS). Sin ellos
  el servidor avisa en el log que corre sin TLS; el JWT sigue siendo obligatorio.
- Los errores internos nunca se filtran: REST devuelve 500 genérico y gRPC `INTERNAL: Internal server
  error`; el detalle queda solo en el log.

---

## 13. ¿gRPC o REST?

| Quién consume | Interfaz | Para qué |
|---|---|---|
| **Otros microservicios** (CommunityShopping…) | **gRPC** | Todo: consultar proveedores/catálogo, **crear solicitudes**, consultarlas, **actualizar estado** y **enviarlas** |
| **Frontend** (vía gateway) | **REST** | Mostrar el catálogo (`GET /catalog`, `GET /catalog/{id}`). Hoy el frontend lo obtiene a través de la fachada `GET /api/v1/catalog` de Community Shopping, que consulta por gRPC |
| **Administración** (vía gateway) | **REST** | Gestionar proveedores, productos y ofertas; revisar y gestionar solicitudes |

Regla práctica: **la comunicación entre servicios va por gRPC**; REST es la puerta para personas.
Ambas ejecutan la misma lógica y devuelven los mismos datos.

### Endpoints REST (prefijo `/api/v1`)

| Método y ruta | Permiso | Descripción |
|---|---|---|
| `POST /suppliers` | `catalog:write` | Registrar proveedor |
| `GET /suppliers` | `catalog:read` | Listar (`include_inactive`, `limit`, `offset`) |
| `GET /suppliers/{id}` | `catalog:read` | Consultar |
| `PATCH /suppliers/{id}` | `catalog:write` | Editar (parcial; `null` borra un opcional) |
| `DELETE /suppliers/{id}` | `catalog:write` | Desactivar (idempotente, devuelve el proveedor) |
| `GET /catalog` | `catalog:read` | Catálogo unificado (`supplier_id`, `category`, `name`, `include_inactive`) |
| `GET /catalog/{product_id}` | `catalog:read` | Producto con sus ofertas |
| `POST /suppliers/{id}/products` | `catalog:write` | Registrar producto |
| `PATCH /products/{id}` · `DELETE /products/{id}` | `catalog:write` | Editar · desactivar |
| `POST /products/{id}/offers` | `catalog:write` | Crear oferta de lote |
| `PATCH /offers/{id}` · `DELETE /offers/{id}` | `catalog:write` | Editar · desactivar |
| `POST /purchase-requests` | `purchases:write` | Crear solicitud (nace `DRAFT`) |
| `GET /purchase-requests` | `purchases:read` | Listar (`supplier_id`, `status`, `source_order_id`) |
| `GET /purchase-requests/{id}` | `purchases:read` | Consultar con detalle |
| `PATCH /purchase-requests/{id}/status` | `purchases:write` | Actualizar estado |
| `POST /purchase-requests/{id}/send` | `purchases:send` | Enviar al proveedor |
| `GET /health` | — | Estado (sin autenticación) |

Paginación: `limit` (1–500, por defecto 100) y `offset`.
Errores: `{"detail": "<mensaje>"}` — 401 · 403 · 404 · 409 · 422 · 502. Documentación en `/docs`.

### Métodos gRPC (`suppliers.v1`, contrato en `app/proto/suppliers.proto`)

| Servicio | Método | Permiso |
|---|---|---|
| `SupplierService` | `CreateSupplier` · `UpdateSupplier` · `DeactivateSupplier` | `catalog:write` |
| | `GetSupplier` · `ListSuppliers` | `catalog:read` |
| `CatalogService` | `CreateProduct` · `UpdateProduct` · `CreateLotOffer` · `UpdateLotOffer` · `DeactivateLotOffer` | `catalog:write` |
| | `GetProduct` · `ListCatalog` | `catalog:read` |
| `PurchaseService` | `CreatePurchaseRequest` · `UpdatePurchaseStatus` | `purchases:write` |
| | `GetPurchaseRequest` · `ListPurchaseRequests` | `purchases:read` |
| | `SendPurchaseRequest` | `purchases:send` |

Convenciones del contrato: UUID como `string`; precios y cantidades decimales como **`string`**
(`"8000.00"`, nunca `float`); fechas con `google.protobuf.Timestamp`; campos `optional` con presencia
(en actualizaciones, ausente = no cambia, `""` = borrar); estados como enum `PurchaseRequestStatus`.
Para desactivar un producto por gRPC: `UpdateProduct(is_active = false)`.

| REST | gRPC |
|---|---|
| 401 | `UNAUTHENTICATED` |
| 403 | `PERMISSION_DENIED` |
| 404 | `NOT_FOUND` |
| 409 | `FAILED_PRECONDITION` |
| 422 | `INVALID_ARGUMENT` |
| 502 | `UNAVAILABLE` (reintentable) |
| 500 | `INTERNAL` (sin detalles) |

---

## 14. Ejemplos

Todos asumen `TOKEN=$(python scripts/make_token.py)` y Docker (`localhost:8001`).

### REST: el ejemplo del enunciado (arroz Tucapel)

```bash
H='-H "Authorization: Bearer '$TOKEN'" -H "Content-Type: application/json"'

# 1) proveedor
curl -s -X POST localhost:8001/api/v1/suppliers $H -d '{
  "name": "Mayorista Sur", "email": "ventas@mayoristasur.cl", "rut": "76.123.456-7"}'

# 2) producto del proveedor
curl -s -X POST localhost:8001/api/v1/suppliers/$SUPPLIER_ID/products $H -d '{
  "name": "Arroz grado 1", "brand": "Tucapel", "category": "Granos"}'

# 3) dos lotes independientes del mismo producto
curl -s -X POST localhost:8001/api/v1/products/$PRODUCT_ID/offers $H -d '{
  "quantity": 10, "unit_of_measure": "bolsa", "unit_content": "1", "content_unit": "kg", "total_price": "8000"}'
curl -s -X POST localhost:8001/api/v1/products/$PRODUCT_ID/offers $H -d '{
  "quantity": 100, "unit_of_measure": "bolsa", "unit_content": "1", "content_unit": "kg", "total_price": "72000"}'
```

Respuesta de `GET /api/v1/catalog` (el proveedor va en cada producto):

```json
[{
  "id": "6f1c…", "name": "Arroz grado 1", "brand": "Tucapel", "category": "Granos",
  "is_active": true,
  "supplier": {"id": "3fa8…", "name": "Mayorista Sur", "is_active": true},
  "offers": [
    {"id": "a1…", "product_id": "6f1c…", "quantity": 10,  "unit_of_measure": "bolsa",
     "unit_content": "1.000", "content_unit": "kg", "total_price": "8000.00",  "currency": "CLP", "is_active": true, "...": "..."},
    {"id": "b2…", "product_id": "6f1c…", "quantity": 100, "unit_of_measure": "bolsa",
     "unit_content": "1.000", "content_unit": "kg", "total_price": "72000.00", "currency": "CLP", "is_active": true, "...": "..."}
  ],
  "created_at": "2026-12-05T15:00:00Z", "updated_at": "2026-12-05T15:00:00Z"
}]
```

### REST: crear y enviar una solicitud

El cliente indica **solo oferta y lotes**; el precio y el total los calcula el servidor.

```bash
curl -s -X POST localhost:8001/api/v1/purchase-requests $H -d '{
  "supplier_id": "'$SUPPLIER_ID'",
  "source_order_id": "11111111-2222-3333-4444-555555555555",
  "delivery_address": "Av. Los Carrera 1234, Concepción",
  "contact_email": "compras@comunidad.cl",
  "items": [
    {"lot_offer_id": "'$SMALL_OFFER'", "number_of_lots": 3},
    {"lot_offer_id": "'$LARGE_OFFER'", "number_of_lots": 2}
  ]}'
```

```json
{
  "id": "c9d0…", "supplier_id": "3fa8…", "source_order_id": "11111111-2222-3333-4444-555555555555",
  "delivery_address": "Av. Los Carrera 1234, Concepción", "contact_email": "compras@comunidad.cl",
  "status": "DRAFT", "total_price": "168000.00", "currency": "CLP",
  "items": [
    {"lot_offer_id": "a1…", "product_name": "Arroz grado 1", "lot_quantity": 10, "unit_of_measure": "bolsa",
     "unit_content": "1.000", "content_unit": "kg", "number_of_lots": 3,
     "unit_price": "8000.00", "subtotal": "24000.00"},
    {"lot_offer_id": "b2…", "product_name": "Arroz grado 1", "lot_quantity": 100, "unit_of_measure": "bolsa",
     "unit_content": "1.000", "content_unit": "kg", "number_of_lots": 2,
     "unit_price": "72000.00", "subtotal": "144000.00"}
  ],
  "sent_at": null, "last_error": null
}
```

```bash
curl -s -X POST localhost:8001/api/v1/purchase-requests/$REQUEST_ID/send $H     # → status "SENT"
curl -s -X PATCH localhost:8001/api/v1/purchase-requests/$REQUEST_ID/status $H -d '{"status": "CONFIRMED"}'
```

Errores típicos:

```jsonc
// POST /purchase-requests con una oferta de otro proveedor → 422
{"detail": "All lot offers of a purchase request must belong to the supplier of the request"}
// con una oferta desactivada → 409
{"detail": "Lot offer is not active: b2…"}
// enviando "unit_price" → 422 (los precios no se aceptan del cliente)
// SMTP caído en /send → 502, la solicitud queda FAILED y se puede reintentar
{"detail": "Could not send the purchase request email"}
```

### gRPC (cliente Python, p. ej. CommunityShopping)

```python
import grpc
from app.proto import suppliers_pb2 as pb, suppliers_pb2_grpc as pb_grpc   # generado desde el .proto

channel = grpc.insecure_channel("suppliers:50051")      # grpc.secure_channel(...) con TLS
purchases = pb_grpc.PurchaseServiceStub(channel)
auth = (("authorization", f"Bearer {token}"),)

request = purchases.CreatePurchaseRequest(
    pb.CreatePurchaseRequestRequest(
        supplier_id=supplier_id,
        source_order_id=order_id,                        # id del pedido en CommunityShopping
        delivery_address="Av. Los Carrera 1234, Concepción",
        contact_email="compras@comunidad.cl",
        items=[pb.PurchaseItemInput(lot_offer_id=offer_id, number_of_lots=3)],   # sin precio
    ),
    metadata=auth, timeout=10,
)
print(request.total_price)            # "24000.00"  (texto decimal)

try:
    purchases.SendPurchaseRequest(pb.SendPurchaseRequestRequest(id=request.id), metadata=auth)
except grpc.RpcError as e:
    if e.code() == grpc.StatusCode.UNAVAILABLE:          # falló el correo: reintentar
        ...
```

Con `grpcurl` (sin reflexión, usando el `.proto`):

```bash
grpcurl -plaintext -import-path . -proto app/proto/suppliers.proto \
  -H "authorization: Bearer $TOKEN" -d '{"include_inactive": false}' \
  localhost:50051 suppliers.v1.SupplierService/ListSuppliers
```

## 15. Ver los correos en Mailpit

1. `docker compose up` y abre **http://localhost:8025**.
2. Crea y envía una solicitud (`POST …/send` o gRPC `SendPurchaseRequest`).
3. El correo aparece en la bandeja: HTML con el identificador de la solicitud, proveedor, productos,
   lotes, presentación, precio por lote, subtotales, total, dirección de entrega y correo de contacto
   (más una alternativa en texto plano). La plantilla es `app/modules/notifications/templates/purchase_order.html`.

Para reemplazar SMTP por una integración real basta otra implementación de `PurchaseOrderNotifier`
(`app/modules/notifications/contracts.py`) devuelta por `app/composition.py::get_notifier`; el negocio no cambia.

---

## 16. Decisiones y pendientes

- **Prefijo `/api/v1`** en REST (convención del repo) en lugar de rutas sin prefijo.
- **Autenticación:** no existe aún en el repo; este servicio define y documenta su contrato de token
  (sección 12). Cuando Users emita tokens habrá que alinear claims y permisos.
- **Sin `DeactivateProduct` en gRPC:** el enunciado no lo lista; se usa `UpdateProduct(is_active=false)`.
- **Sin deduplicación de solicitudes por `source_order_id` en este servicio:** crear dos veces crea dos
  solicitudes. Community Shopping lo evita antes de llamar (no crea otra solicitud vigente al mismo
  proveedor para un pedido, con el pedido bloqueado); otro consumidor debe hacer lo propio o se
  podría definir una clave de idempotencia aquí.
- **Secreto JWT compartido (HS256):** quien lo posea puede acuñar tokens con cualquier permiso, así
  que Suppliers no puede limitar a un servicio por su cuenta. Para aislar servicios: RS256 con un
  emisor central (Users) o una clave por servicio.
- **Cancelar tras `SENT`** no notifica al proveedor (no hay canal de cancelación automatizado).
- **Entrega *at-least-once*** del correo (ver sección 5).
- **Sin cola de reintentos:** `FAILED` se reintenta llamando de nuevo a *enviar*.
- **Mailpit** sin versión fijada en el compose (`latest`): conviene fijarla.
