# Community Shopping

Monolito modular (FastAPI + SQLAlchemy 2.0 + PostgreSQL) con tres módulos:
`communities`, `orders` y `catalog` (fachada de solo lectura de Suppliers).
Requiere Python 3.11 o superior.

> En el conjunto del backend **no se expone directamente**: el único punto de entrada público es el
> API Gateway (`../gateway`). Esta fachada de catálogo se mantiene aquí a propósito (el gateway
> la reenvía); el dueño del catálogo sigue siendo Suppliers.

**Users es un microservicio aparte** (`backend/services/users`): este servicio no
tiene tabla `users` ni claves foráneas hacia ella. Los ids de usuario son UUID
simples. La **identidad** sale del JWT que emite Users (validado localmente con su
clave pública) y el **estado** del usuario (¿existe? ¿está activo?) se consulta a
Users con credenciales de máquina a través del contrato `UsersClient`
(`app/shared/users_client.py`). Ver [Integración con Users](#integración-con-users).

## Levantar con Docker Compose

El conjunto completo (Users + Community, cada uno con su base de datos) se levanta
desde la raíz del backend: ver [`../../README.md`](../../README.md).

Para trabajar **solo con este servicio** (sin Users), `docker-compose.yml` arranca en
**modo demostración** (`DEMO_USERS=true`): sin JWT y con usuarios ficticios. Es solo para
desarrollo y el servicio se niega a arrancar así con `ENVIRONMENT=production`.

```bash
cd backend/services/community_shopping
cp .env.example .env          # opcional: ajusta credenciales
docker compose up --build
```

* API: http://localhost:8000 · documentación: http://localhost:8000/docs
* El contenedor `api` ejecuta `alembic upgrade head` antes de arrancar.
* PostgreSQL no se publica al exterior (ver comentario en `docker-compose.yml`).
* Detener conservando datos: `docker compose down` · borrando datos: `docker compose down -v`.

## Contrato de la API

La API debe cumplir [`docs/openapi.yaml`](docs/openapi.yaml); las reglas
generales, el formato de errores y los pendientes están en
[`docs/CONTRACT.md`](docs/CONTRACT.md). Lo que este servicio exige del
microservicio Users está en [`docs/users-service.openapi.yaml`](docs/users-service.openapi.yaml).
Documentación interactiva: http://localhost:8000/docs · `tests/test_contract.py`
falla si el código y el contrato difieren.

## Migraciones

```bash
docker compose run --rm api alembic upgrade head        # aplicar
docker compose run --rm api alembic downgrade -1        # revertir la última
```

Sin Docker (con `DATABASE_URL` apuntando a un PostgreSQL):

```bash
alembic upgrade head
alembic revision --autogenerate -m "descripcion"        # nueva migración
```

## Pruebas

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Usan SQLite en memoria (no requieren PostgreSQL); simulan Users con `MockTransport`/mocks, y
`tests/test_auth.py` firma JWT reales con un par de claves de prueba. Para ejecutarlas contra
PostgreSQL: `TEST_DATABASE_URL=postgresql+psycopg://... pytest` (usa una base
de pruebas: se crean y eliminan las tablas).

## Integración continua

`.github/workflows/ci.yml` (en la raíz del repositorio) corre en cada Pull
Request hacia `main` y en cada push a `main`:

| Check | Qué hace |
|---|---|
| `Lint & syntax` | `compileall` + `ruff` (solo errores de sintaxis y nombres indefinidos) |
| `Tests (py3.11)` / `Tests (py3.12)` | `pytest` con SQLite en memoria; falla si la cobertura de `communities` baja del 95 % |
| `Migrations & tests (PostgreSQL)` | `alembic upgrade → downgrade → upgrade` y `pytest` contra PostgreSQL 16 |
| `Docker build` | construye la imagen |

Para reproducirlo en local (desde esta carpeta):

```bash
python -m compileall -q app alembic tests
pip install ruff && ruff check --select E9,F63,F7,F82 app alembic tests
pytest -ra --cov=app.modules.communities --cov-report=term-missing --cov-fail-under=95
```

**Para que bloquee el merge** hay que activarlo en GitHub: *Settings → Branches →
Add branch protection rule* (rama `main`) → *Require a pull request before
merging* y *Require status checks to pass before merging*, y seleccionar los
cinco checks de la tabla (aparecen tras la primera ejecución).

## Reglas de arquitectura

* Un módulo solo importa a otro a través de su `public.py` (lo verifica
  `tests/test_architecture.py`).
* `public.py` delega en los **services** de su módulo, nunca en sus
  repositories (también verificado en los tests).
* `app/dependencies.py` es el único lugar que construye y conecta repositorios,
  servicios e interfaces públicas.
* Los servicios lanzan errores de dominio (`app/shared/exceptions.py`);
  `app/main.py` los traduce a HTTP.

## Metas de los pedidos

Cada pedido define `goal_amount` y `unit` (`UNIT`, `KG`, `G`, `L`, `ML`). Cada
participante indica su `quantity`. La suma de las cantidades de los
participantes **ACTIVE** no puede superar la meta (se puede igualar). Un
participante puede retirarse con `DELETE /api/v1/orders/{order_id}/participants/{user_id}`:
su registro pasa a `WITHDRAWN` (se conserva como historial) y su cantidad
vuelve a quedar disponible. Solo se puede mientras el pedido esté abierto. Si
vuelve a participar, se reutiliza su misma fila. La
validación bloquea la fila del pedido (`SELECT ... FOR UPDATE`) para que
participaciones simultáneas no la excedan.

## Integración con Users

| Qué | Cómo |
|---|---|
| ¿Quién hace la petición? | JWT RS256 de Users en `Authorization: Bearer`, validado **localmente** (`app/shared/auth.py`, `app/shared/security.py`). Sin token: `401`. |
| ¿Quién actúa en cada operación? | Siempre el `sub` del token. Los campos `created_by` / `acting_user_id` / `user_id` de los cuerpos están **deprecados**; si se envían deben coincidir (`403` si no). |
| ¿El usuario sigue activo? | `RemoteUsersClient.is_active_user` → `GET /api/v1/internal/users/{id}` con un token de servicio (scope `users:read-status`). Se consulta en cada escritura, porque un JWT sigue siendo válido tras desactivar al usuario. |
| Si Users falla | `503` (nunca "usuario inexistente"). Las lecturas con JWT válido siguen funcionando. |
| Supresión de datos (Ley 21.719) | `python -m app.cli privacy-sync` consume el feed de Users y desvincula al usuario aquí. Ver `docs/CONTRACT.md`. |

### Variables de entorno

| Variable | Uso |
|---|---|
| `JWT_PUBLIC_KEY` / `JWT_PUBLIC_KEY_PATH` | Clave **pública** de Users (no es secreta). Si recibe una privada, el servicio no arranca |
| `JWT_ISSUER` / `JWT_AUDIENCE` | `users-service` / `community-service` |
| `USERS_SERVICE_URL` | p. ej. `http://users-service:8000` |
| `USERS_CLIENT_ID` + `USERS_CLIENT_SECRET` (o `_FILE`) | Credenciales de máquina con scope `users:read-status` |
| `PRIVACY_CLIENT_ID` + `PRIVACY_CLIENT_SECRET` (o `_FILE`) | Credenciales **distintas**, solo `erasure:read-feed`, para `privacy-sync` (si faltan, usa las de arriba) |
| `PRIVACY_SYNC_INTERVAL_SECONDS` | Periodo del bucle (300) |
| `ENVIRONMENT` | `production` rechaza `DEMO_USERS=true` y CORS `*` |
| `CORS_ALLOWED_ORIGINS` | Lista separada por comas (por defecto `*`, solo desarrollo) |

Al arrancar, el servicio **falla de inmediato** si falta alguna de las anteriores (en vez de
fallar en la primera petición).

### Sincronizar supresiones

```bash
python -m app.cli privacy-sync --once     # un ciclo (cron)
python -m app.cli privacy-sync            # bucle (el compose raíz lo ejecuta como servicio)
```

Es idempotente y registra cada supresión en la tabla `erasure_log` (sin el id del usuario).
Si Users no responde, reintenta en el siguiente ciclo.

## Integración con Suppliers

Se comunica con Suppliers por **gRPC** (su interfaz entre microservicios), mediante el
contrato `SuppliersClient` (`app/shared/suppliers_client.py`), igual que `UsersClient`.
Las operaciones de Suppliers que usa y los permisos que solicita están en
[`docs/suppliers-service.md`](docs/suppliers-service.md); el comportamiento visible
de la API, en [`docs/CONTRACT.md`](docs/CONTRACT.md).

| Qué | Cómo |
|---|---|
| `product_id` de un pedido | Referencia lógica verificada con `GetProduct`; se guarda `supplier_id` y `product_name` |
| `GET /catalog`, `GET /catalog/{id}` | Fachada de solo lectura para el frontend |
| `POST /orders/{id}/purchase-requests` | Pide a Suppliers comprar lotes de un pedido `CLOSED` (`source_order_id` = id del pedido) |
| `GET /orders/{id}/purchase-requests` | Las solicitudes del pedido, consultadas a Suppliers |
| `POST /orders/{id}/purchase-requests/{rid}/send` | Suppliers envía el correo al proveedor (idempotente) |

**Autenticación entre servicios.** Cada llamada lleva un JWT de 60 s firmado con
`SUPPLIERS_JWT_KEY`, que debe ser **idéntica** a `JWT_VERIFICATION_KEY` en el `.env` de
Suppliers. Solicita solo `catalog:read`, `purchases:read`, `purchases:write` y
`purchases:send` (nunca `catalog:write`).

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"   # el MISMO valor en ambos .env
```

**Errores.** Suppliers no disponible → 503 · integración sin configurar → 501 ·
producto inexistente o desactivado → 404. Los detalles internos (direcciones, motivos de
rechazo de credenciales) no llegan al cliente; quedan en el log.

### Probar el flujo completo

```bash
# 1) Suppliers: levantar y cargar el catálogo de demostración (imprime los ids de producto)
cd ../suppliers && docker compose up -d --build
docker compose exec suppliers python scripts/seed_demo.py

# 2) Community Shopping, con SUPPLIERS_JWT_KEY en su .env
cd ../community_shopping && docker compose up -d --build

# 3) El frontend (o curl) lista el catálogo real y arma pedidos con esos ids
curl -s localhost:8000/api/v1/catalog | head -c 600
```

### Variables de entorno

| Variable | Por defecto | Descripción |
|---|---|---|
| `SUPPLIERS_GRPC_TARGET` | `localhost:50051` (`suppliers:50051` en Compose) | Servidor gRPC de Suppliers |
| `SUPPLIERS_JWT_KEY` | — | Clave de firma (misma que `JWT_VERIFICATION_KEY` de Suppliers). Sin ella, 501 |
| `SUPPLIERS_JWT_AUDIENCE` · `SUPPLIERS_JWT_ISSUER` | `suppliers` · vacío | Deben coincidir con Suppliers |
| `SUPPLIERS_TIMEOUT_SECONDS` | `5` | Plazo de cada llamada |
| `SUPPLIERS_TLS_CA_FILE` (+ `_CERT_FILE`, `_KEY_FILE` para mTLS) | vacío | TLS hacia Suppliers (recomendado fuera de local) |
| `SUPPLIERS_VALIDATE_PRODUCTS` | `true` | `false` = modo **transitorio**: `product_id` opaco sin verificar |
| `SERVICE_NAME` | `community_shopping` | Identidad (`sub`) ante Suppliers |

### Contrato gRPC

`app/proto/suppliers.proto` es una **copia**: lo define y versiona Suppliers.
`tests/test_suppliers_contract.py` falla si difiere del original (cuando conviven en el
repositorio) o si el cliente llama a RPCs que no existen o pide menos permisos de los
que Suppliers exige. Para actualizarla: copia el archivo y ejecuta
`python scripts/generate_proto.py`. El código generado no se versiona (depende de la
versión de protobuf); el `Dockerfile` y `pytest` lo generan.
