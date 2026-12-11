# Users Service

Microservicio de **identidad, autenticación y datos personales** de usuarios. Es la fuente de verdad de identidad de la aplicación y el **único** servicio que emite JWT. Los demás microservicios validan esos JWT **localmente, usando solo la clave pública**, sin consultar a Users Service en cada petición.

Stack: Python 3.12 · FastAPI · FastAPI Users 15 · SQLAlchemy 2.0 asíncrono · PostgreSQL (asyncpg) · Alembic · Pydantic v2 · PyJWT (RS256).

---

## 1. Arquitectura

```
                        ┌──────────────────────────────┐
  cliente ── login ───▶ │        Users Service         │ ──▶ PostgreSQL (propia, no compartida)
          ◀─ JWT RS256 ─│  clave PRIVADA (solo aquí)   │
                        └──────────────────────────────┘
     │ Authorization: Bearer <JWT>
     ├──────────▶ Community Service  (clave PÚBLICA, aud=community-service)  ─┐ validación
     └──────────▶ Orders Service     (clave PÚBLICA, aud=orders-service)     ─┘ 100 % local
```

Capas (sin lógica de negocio en los endpoints):

| Capa | Responsabilidad |
|---|---|
| `api/` | HTTP: routers, códigos de estado, esquemas de entrada/salida |
| `services/` | Casos de uso (`UserService`, `RoleService`), reglas de negocio |
| `repositories/` | Consultas SQLAlchemy |
| `auth/` | FastAPI Users: `UserManager`, backend, estrategia JWT RS256, dependencias |
| `core/` | Configuración, claves, RUT, **validador JWT reutilizable**, errores, rate limit |
| `models/`, `db/` | Modelos SQLAlchemy, engine/sesión asíncronos |

Decisiones relevantes:

* **Qué hace FastAPI Users y qué no.** Registro, login/logout, reset de contraseña, verificación, hash (Argon2) y dependencias de usuario actual vienen de FastAPI Users. Se extendió solo lo que no cubre: `JWTStrategy` de FastAPI Users escribe únicamente `sub`/`aud`/`exp` y **no emite ni valida `iss` ni `iat`**, por lo que `RS256JWTStrategy` (`auth/strategies.py`) los añade (más `jti` y `kid`). El router de usuarios propio (`api/v1/users.py`) reemplaza al incluido en FastAPI Users porque este hace *borrado físico*, no tiene listado y usa un único esquema para `/me` y `/{id}`.
* **Administrador = superusuario** (`is_superuser`). Los **roles globales** (`roles`/`user_roles`) son etiquetas de plataforma administradas por administradores; la dependencia `require_roles(...)` permite usarlas en endpoints futuros. **Los permisos de dominio (admin de comunidad, pedidos, pagos) NO viven aquí.**
* **Datos personales.** El RUT se guarda normalizado (`12345678-5`), no está en el JWT y no se devuelve en el registro (endpoint público). Solo lo ven el propio usuario y administradores.
* Los timestamps son `TIMESTAMP WITH TIME ZONE` (UTC).

## 2. Estructura de directorios

```
users_service/
├── app/
│   ├── main.py                 # create_app() (factory)
│   ├── cli.py                  # generate-keys, create-superuser
│   ├── core/  config.py security.py keys.py rut.py exceptions.py rate_limit.py
│   ├── db/    database.py base.py
│   ├── models/  user.py role.py
│   ├── schemas/ user.py role.py
│   ├── repositories/ user_repository.py role_repository.py
│   ├── services/  user_service.py role_service.py erasure_service.py notifier.py
│   ├── auth/  manager.py backend.py strategies.py dependencies.py
│   ├── api/   router.py v1/{auth,users,roles}.py
│   └── dependencies/ permissions.py services.py
├── migrations/                 # Alembic (env asíncrono) + 0001 esquema inicial
├── tests/                      # 195 pruebas
├── examples/                   # Community / Orders consumiendo el JWT
├── Dockerfile  docker-compose.yml  alembic.ini  pyproject.toml  .env.example
```

Se añadieron respecto a la estructura propuesta: `role_repository.py` (simetría), `services/notifier.py` (puerto de correo), `core/{keys,rut,rate_limit,privacy}.py`, `cli.py`, `dependencies/services.py`.

## 3. Instalación

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"        # dependencias con versiones fijadas en pyproject.toml
```

## 4. Variables de entorno

Todas están documentadas en [`.env.example`](.env.example). Las imprescindibles: `DATABASE_URL`, `JWT_PRIVATE_KEY` **o** `JWT_PRIVATE_KEY_PATH`, `RESET_PASSWORD_TOKEN_SECRET`, `VERIFICATION_TOKEN_SECRET`.

* Con `ENVIRONMENT=production` el arranque **falla** si los secretos son de ejemplo/cortos o si CORS es `*`.
* Si la clave privada no es RSA ≥ 2048 bits válido, o la pública no corresponde a la privada, el servicio **no arranca**.
* CORS está **deshabilitado por defecto**; se habilita solo para los orígenes listados en `CORS_ALLOWED_ORIGINS`.

## 5. Generación de claves RSA

```bash
python -m app.cli generate-keys --out ./keys        # RSA 3072, la privada con permisos 0600
# equivalente manual:
# openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out jwt_private.pem
# openssl rsa -in jwt_private.pem -pubout -out jwt_public.pem
```

* `jwt_private.pem` → **solo Users Service** (variable de entorno o secreto montado). `keys/` y `*.pem` están en `.gitignore`.
* `jwt_public.pem` → se distribuye a Community, Orders, etc. **No es un secreto.**

## 6. Ejecución local

```bash
cp .env.example .env            # y complete valores
alembic upgrade head            # crea el esquema (NO se usa create_all en producción)
python -m app.cli create-superuser --email admin@example.com --rut 12.345.678-5 \
       --first-name Admin --last-name Root      # pide la contraseña por prompt
uvicorn app.main:create_app --factory --reload
# docs interactivas: http://localhost:8000/docs
```

## 7. Migraciones Alembic

```bash
alembic upgrade head
alembic revision --autogenerate -m "descripcion"   # revise siempre el archivo generado
alembic downgrade -1
```

Una prueba (`tests/test_migrations.py`) verifica que `upgrade head` produce **exactamente** el esquema de los modelos y que `downgrade base` funciona.

## 8. Docker

```bash
python -m app.cli generate-keys --out ./keys
cp .env.example .env            # defina POSTGRES_PASSWORD y los secretos
docker compose up --build       # users-db -> migrate (alembic) -> users-service
```

* PostgreSQL vive en una red `internal` y **no publica puertos**.
* La clave privada se monta como *secret* en `/run/secrets/jwt_private_key`. El contenedor corre como UID 10001: el archivo debe ser legible por ese usuario (o use `JWT_PRIVATE_KEY`).
* Detrás de un reverse proxy HTTPS, fije `FORWARDED_ALLOW_IPS` a la IP del proxy para que el rate limiting vea la IP real del cliente.

## 9. Endpoints (`/api/v1`)

**Auth** (`/auth`, limitado por intentos)

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/register` | Registro (respuesta pública: sin RUT ni teléfono) |
| POST | `/login` | `application/x-www-form-urlencoded` (`username`=email, `password`) → `{access_token, token_type}` |
| POST | `/logout` | 204. **No invalida el JWT** (ver §10) |
| POST | `/forgot-password` · `/reset-password` | Recuperación (siempre 202, no revela si el correo existe) |
| POST | `/request-verify-token` · `/verify` | Verificación de correo |

**Usuarios** (`/users`)

| Método | Ruta | Acceso |
|---|---|---|
| GET / PATCH | `/me` | Propio. PATCH solo: `email, password, first_name, last_name, phone`. Campos privilegiados/`rut` → **422** |
| GET | `/{user_id}` | Propio o administrador (otro: 403) |
| PATCH | `/{user_id}` | Administrador (`rut`, `is_active`, `is_verified`, `is_superuser`…) |
| DELETE | `/{user_id}` | Administrador. **Baja lógica** (`is_active=false`), 204 |
| GET | `/` | Administrador. `?limit&offset&is_active&q` |

Un administrador no puede desactivarse ni quitarse el rol de administrador a sí mismo (evita bloqueos).

**Roles globales** (`/roles`, solo administradores; la supresión de datos está en §12): `GET /`, `POST /`, `PATCH /{role_id}`, `POST|DELETE /{role_id}/users/{user_id}` (asignar/retirar, idempotentes). Los roles aparecen en `roles` del usuario.

Errores: `{"detail": "<CODIGO_ESTABLE>"}` (los de validación 422 no devuelven el valor enviado).

## 10. Flujo de autenticación

1. `POST /auth/register` → se envía el token de verificación mediante el `UserNotifier`.
2. `POST /auth/login` → access token **RS256**, 30 min (`JWT_ACCESS_TOKEN_LIFETIME_SECONDS`).
3. El cliente envía `Authorization: Bearer <token>` a cualquier microservicio.

Claims y header emitidos (nada de RUT, correo ni datos personales):

```json
{"alg": "RS256", "typ": "JWT", "kid": "users-service-key-1"}
{"iss": "users-service", "sub": "<uuid>", "aud": ["users-service","community-service","orders-service"],
 "iat": 1767225600, "exp": 1767227400, "jti": "<hex>"}
```

**Audiencias.** Cada token lleva la lista de audiencias de `JWT_AUDIENCES` y **cada servicio exige solo la suya**. Consecuencia: un token válido para Community también lo es, criptográficamente, para Orders (es el mismo usuario). Si necesita aislamiento estricto entre servicios, la evolución natural es un endpoint de *token exchange* que emita tokens de una sola audiencia.

**Limitaciones conocidas (por diseño del JWT stateless):**

* **El logout no revoca el token**: sigue siendo válido hasta `exp` (hay una prueba que lo documenta). Mitigación: vida corta (30 min).
* **Usuario desactivado**: Users Service lo rechaza de inmediato (consulta el estado). Los *otros* microservicios, al validar localmente, aceptarán su token hasta que expire (≤ 30 min). Para corte inmediato se requieren refresh tokens + lista de revocación por `jti` o consultar el estado en operaciones sensibles.
* **Envío de correos**: Users Service define el puerto `UserNotifier` pero **no incluye un SMTP**. Por defecto solo registra el evento (sin el token). Sin una implementación real, el reset de contraseña y la verificación de correo no llegan al usuario; por eso `REQUIRE_EMAIL_VERIFICATION` es `false` por defecto. Implemente el protocolo (SMTP/SES/cola) y regístrelo con `set_notifier(...)` al arrancar.
* **Rate limiting** en memoria y por proceso (por IP y por cuenta en login). Con varias réplicas, complemente en el gateway/proxy o con Redis.
* **Enumeración de cuentas**: el registro revela si un correo/RUT ya existe (comportamiento estándar de FastAPI Users).

## 11. Cómo otros microservicios validan el JWT (solo clave pública)

Cada consumidor necesita: la **clave pública**, el emisor (`users-service`) y **su audiencia**. El validador se comprueba en este orden: algoritmo == RS256 (rechaza `none`, HS256 y otros RS*) → firma → `exp` → `iss` → `aud` → presencia de `sub`, `iat`, `exp`, `iss`, `aud` → `sub` es UUID. Cualquier fallo ⇒ **401** con `WWW-Authenticate: Bearer`.

`app/core/security.py` es **autocontenido** (solo PyJWT y FastAPI): cópielo tal cual a cada servicio.

```python
from security import JWTValidator, TokenClaims, build_bearer_dependency

validator = JWTValidator(PUBLIC_KEY_PEM, issuer="users-service", audience="community-service")
current_claims = build_bearer_dependency(validator)

@app.get("/communities/mine")
async def mine(claims: TokenClaims = Depends(current_claims)):
    return await repo.list_for_user(claims.user_id)      # UUID como referencia lógica
```

El constructor rechaza cualquier PEM que contenga `PRIVATE KEY`: un consumidor nunca debe tenerla.

**Ejemplos completos:** [`examples/community_service_example.py`](examples/community_service_example.py) (incluye la regla de negocio *"¿es admin de esta comunidad?"* resuelta con la BD de Community, no con Users Service) y [`examples/orders_service_example.py`](examples/orders_service_example.py).

**Rotación de claves (futuro).** El header ya incluye `kid`. El paso siguiente es publicar un endpoint JWKS y que los consumidores elijan la clave por `kid`, aceptando temporalmente dos claves públicas durante la rotación.

## 12. Supresión de datos personales (Ley 21.719)

La Ley 21.719 rige desde el **1 de diciembre de 2026**. Este servicio implementa el **derecho de supresión** (art. 7) como un **flujo con registro de auditoría**, no como un `DELETE` suelto: la ley no permite un borrado automático e indiscriminado (el art. 7 enumera causales y excepciones, p. ej. obligación legal o contractual, defensa de reclamaciones, fines históricos/estadísticos/científicos, salud pública, función pública, libertad de información) ni permite ignorar plazos (art. 11: acusar recibo y responder en **30 días corridos**, prorrogables **una vez** hasta 30 más; una denegación debe ser fundada e informar el reclamo ante la Agencia en **30 días hábiles**).

> Este módulo es una herramienta técnica, **no asesoría legal**. Los textos de la ley se contrastaron con el sitio de la BCN y fuentes secundarias; valide con su asesor legal el alcance, las excepciones aplicables y la política de retención de su organización.

### Quién puede qué

| Actor | Puede | No puede |
|---|---|---|
| **Titular** (usuario autenticado) | **Solicitar** la supresión de **su** cuenta (exige contraseña) y ver el estado | Ejecutar ningún borrado |
| **Oficial de protección de datos** (rol global `data-protection-officer`) | Registrar solicitudes, prorrogar, rechazar con fundamento y **ejecutar** | Decidir sobre su **propia** solicitud |
| **Superusuario sin ese rol** | Administrar usuarios y roles | **Nada** del flujo de supresión (separación de funciones) |
| **Cuenta de servicio** (rol `erasure-feed-reader`) | Leer el *feed* de usuarios suprimidos | Gestionar ni ejecutar solicitudes |

Los dos roles se crean en la migración `0002`. Para designar al primer oficial:

```bash
python -m app.cli grant-role --email dpo@empresa.cl --role data-protection-officer
```

### Endpoints

| Método | Ruta | Acceso |
|---|---|---|
| POST / GET | `/users/me/erasure-requests` | Titular. `{"password","note?"}` → 202. Acuse de recibo automático |
| POST | `/privacy/erasure-requests` | Oficial. Registra una solicitud recibida por otro canal (`identity_verified: true` obligatorio) |
| GET | `/privacy/erasure-requests` · `/{id}` | Oficial. Filtros `status`, `overdue=true` |
| POST | `/privacy/erasure-requests/{id}/extend` | Oficial. **Una sola vez**, ≤ 30 días más, con motivo |
| POST | `/privacy/erasure-requests/{id}/reject` | Oficial. Causal (`RejectionGround`) + fundamento; se notifica al titular con el aviso del reclamo ante la Agencia |
| POST | `/privacy/erasure-requests/{id}/execute` | Oficial. **Irreversible** |
| GET | `/privacy/erasures?since=` | Oficial o `erasure-feed-reader` |

### Salvaguardas de la ejecución

`execute` exige: rol de oficial · **re-autenticación** con la contraseña del oficial (un token robado no basta; con límite de intentos) · `confirm_user_id` igual al titular · `retention_review` (revisión documentada de las excepciones del art. 7) · solicitud en estado `pending` · el oficial no es el titular · el titular no es el **último administrador activo**. Con `PRIVACY_REQUIRE_FOUR_EYES=true`, quien registró la solicitud no puede ejecutarla (dos oficiales distintos). Las decisiones concurrentes sobre una misma solicitud se serializan con `SELECT … FOR UPDATE` (probado en PostgreSQL: de tres decisiones simultáneas prospera exactamente una).

### Qué se elimina y qué se conserva

* **Se elimina** la fila de `users` (correo, RUT, nombre, teléfono, hash de contraseña) y sus asignaciones de rol. El correo y el RUT quedan libres (la persona puede volver a registrarse: será una cuenta nueva con otro UUID). Sus tokens dejan de funcionar en Users Service de inmediato.
* **Se conserva** el libro `data_erasure_requests`, **sin datos personales**: UUID opacos, estado, fechas, quién decidió y la revisión del oficial. Sirve para demostrar el cumplimiento de plazos y decisiones. El texto libre de la solicitud se **borra** al completarse. No escriba datos personales en `note`, `justification` ni `retention_review`.
* El libro no tiene clave foránea a `users` a propósito, para sobrevivir al borrado.

### Lo que NO cubre (importante)

1. **Solo borra lo que Users Service posee.** Community, Orders, etc. guardan datos con el UUID del usuario: deben borrarlos ellos. El *feed* `GET /privacy/erasures` existe para eso (consumo por *polling*, idempotente, `since` inclusivo), pero **la propagación no es automática**: cada servicio debe consumirlo. Hasta que lo hagan, la supresión es incompleta.
2. **No toca copias de seguridad, réplicas, logs de infraestructura ni analítica.** Defina su política de rotación/retención. Los logs de la aplicación solo contienen UUID, no correos ni RUT.
3. **Tokens ya emitidos:** los demás microservicios aceptarán el JWT del usuario eliminado hasta que expire (≤ 30 min).
4. **Envío de comunicaciones:** el acuse de recibo, la prórroga y las decisiones se envían mediante `UserNotifier.send_privacy_notice`. La implementación por defecto **solo registra una advertencia**: sin un notificador real, el titular no recibe nada y el plazo legal corre igual.
5. **Bloqueo temporal** (art. 8 ter, respuesta en 2 días hábiles) **no está implementado**.
6. **Quién decide es una persona:** el software no determina si aplica una excepción legal; solo exige que se documente.
7. Un superusuario puede asignarse el rol de oficial mediante la API de roles. Proteja las cuentas de superusuario y considere `PRIVACY_REQUIRE_FOUR_EYES=true`.

## 13. Autenticación servicio-a-servicio (otros microservicios → Users)

Los demás servicios a veces necesitan preguntar algo a Users **sin actuar en nombre de un usuario** (p. ej. "¿este UUID existe y está activo?"). Para eso no se usan usuarios con contraseña: cada servicio tiene un **service client** (credencial de máquina, sin RUT ni datos personales) y canjea sus credenciales por un token de vida corta (OAuth2 *client credentials*).

```bash
python -m app.cli create-service-client --name community-shopping --scope users:read-status
python -m app.cli create-service-client --name community-privacy  --scope erasure:read-feed
python -m app.cli rotate-service-secret  --name community-shopping   # invalida el secreto anterior
python -m app.cli disable-service-client --name community-shopping   # efecto inmediato
```

El secreto se muestra **una sola vez** y se guarda hasheado (Argon2).

```
POST /api/v1/auth/service-token      grant_type=client_credentials&client_id=…&client_secret=…[&scope=…]
GET  /api/v1/internal/users/{id}     scope users:read-status  →  {"id", "is_active"}  | 404 USER_NOT_FOUND
GET  /api/v1/privacy/erasures        scope erasure:read-feed  (también oficial / rol erasure-feed-reader)
```

Garantías (con pruebas):

* El token de servicio lleva `token_use = "service"`, `aud = ["users-service"]` y `scope`. **No sirve** como token de usuario (su `sub` no es un usuario) ni en otros microservicios (audiencia), y un token de **usuario** no sirve en `/internal` ni en el feed por scope.
* El estado del cliente y sus scopes se **revalidan en la BD en cada llamada**: deshabilitarlo o quitarle un scope surte efecto de inmediato aunque tenga un token vigente.
* Credenciales inválidas, cliente inexistente y cliente deshabilitado devuelven la **misma** respuesta (`401 INVALID_CLIENT`), con coste de hash equivalente.
* `/internal/users/{id}` devuelve solo `id` e `is_active`: ninguna información personal.
* Un cliente solo recibe los scopes que tiene concedidos; puede pedir un subconjunto.

Use un cliente por responsabilidad y con el mínimo scope (p. ej. el proceso de sincronización de supresiones no necesita `users:read-status`). La cuenta con rol `erasure-feed-reader` sigue funcionando, pero un *service client* es lo recomendado para máquinas.

## 14. Pruebas

```bash
pytest                                    # SQLite (archivo temporal): sin infraestructura

# Contra PostgreSQL real (la misma suite, incluyendo migraciones):
TEST_DATABASE_URL=postgresql+asyncpg://users:users@localhost:5432/users_test \
MIGRATION_TEST_URL=postgresql+asyncpg://users:users@localhost:5432/users_migration \
pytest
```

Cubren: registro (éxito, email/RUT duplicados, RUT inválido, política de contraseñas), login, recuperación y reset de contraseña, verificación de correo, perfil, protección de endpoints (401/403), JWT (válido, firma alterada, expirado, audiencia/emisor/algoritmo incorrectos, `alg=none`, confusión RS256→HS256, claims ausentes, `sub` no UUID), desactivación, roles, rate limiting, CORS, configuración y migraciones y todo el flujo de supresión (permisos, plazos, rechazo, ejecución, feed, concurrencia en PostgreSQL). `create_all()` se usa **solo** en las pruebas.
