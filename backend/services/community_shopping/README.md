# Community Shopping

Monolito modular (FastAPI + SQLAlchemy 2.0 + PostgreSQL) con dos módulos:
`communities` y `orders`. Requiere Python 3.11 o superior.

**Users es un microservicio aparte** (no implementado aquí): este servicio no
tiene tabla `users` ni claves foráneas hacia ella. Los ids de usuario son UUID
simples y se validan mediante el contrato `UsersClient`
(`app/shared/users_client.py`). El cliente real está pendiente; en pruebas se
usa un mock.

## Levantar con Docker Compose

```bash
cd backend/services/community_shopping
cp .env.example .env          # opcional: ajusta credenciales
docker compose up --build
```

* API: http://localhost:8000 · documentación: http://localhost:8000/docs
* El contenedor `api` ejecuta `alembic upgrade head` antes de arrancar.
* PostgreSQL no se publica al exterior (ver comentario en `docker-compose.yml`).
* Detener conservando datos: `docker compose down` · borrando datos: `docker compose down -v`.

## Datos de demostración

```bash
python -m scripts.seed_demo            # añade lo que falte (idempotente)
python -m scripts.seed_demo --reset    # BORRA todo y vuelve a sembrar
```

Requiere las migraciones aplicadas. Con Docker Compose desde la raíz del
repositorio lo ejecuta el servicio `seed`. Ver el README de la raíz.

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

Usan SQLite en memoria (no requieren PostgreSQL). Para ejecutarlas contra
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

## Pendiente: integración con Users

**Modo de desarrollo:** con `USERS_SERVICE_MODE=stub` se usa `StubUsersClient`,
que da por válido a cualquier UUID, y los endpoints anteriores funcionan sin el
servicio Users. El valor por defecto es `remote`. No usar `stub` en producción.

`RemoteUsersClient` lanza `PendingFeatureError` (501). Hasta implementarlo, los
endpoints de `communities` y `orders` que validan usuarios (crear comunidad,
incorporar miembros, comunidades de un usuario, crear pedido, participar,
cambiar estado) responden 501 con la composición real; con Users simulado, como
en los tests, funcionan.
