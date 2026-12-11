# API Gateway

Único punto de entrada público de ComUnida. FastAPI + httpx2, sin base de datos ni reglas de negocio.
Para la arquitectura completa y la tabla de rutas ver [`../../README.md`](../../README.md).

## Documentación de la API (para quien la consume)

| Archivo | Contenido |
|---|---|
| [`docs/GUIA.md`](docs/GUIA.md) | Guía de uso: autenticación, formatos, recorrido completo (cuenta → comunidad → pedido → pago → solicitud de compra), qué hace cada función, estados, errores y reintentos. |
| [`docs/openapi.yaml`](docs/openapi.yaml) | Referencia OpenAPI 3.1 de **toda** la API pública (68 operaciones), escrita en términos del gateway: sin nombrar servicios internos. |

Un ingeniero que solo quiera usar el backend lee estos dos archivos y nada más. **Si cambia una ruta o su
acceso en `app/routing.py`, actualice `openapi.yaml`:** `tests/test_openapi_docs.py` falla si una ruta
documentada ya no resuelve, si cambia su nivel de acceso (público / usuario / administrador), si hay
`operationId` repetidos, referencias rotas o si se documenta una ruta interna. La coherencia del
*contenido* de cada operación (campos, reglas) sigue siendo responsabilidad de quien cambia el servicio.

## Qué hace

1. **Valida el JWT RS256 de Users localmente** (clave pública, `iss = users-service`, `aud = api-gateway`) y rechaza con `401` antes de tocar ningún servicio.
2. **Enruta** (`app/routing.py`, función pura y probada) a Users, Community Shopping, Suppliers o Payments (`POST /api/v1/payments` con JWT; `/api/v1/payments/return`, adonde vuelve Transbank, es público). Lo que no está en la tabla da `404`; `/auth/service-token` e `/internal/**` nunca salen. `/communities` y `/communities/` se normalizan a la forma con barra final que declara Community (sin esto, Community respondería `307` hacia su host interno y la redirección llegaría al cliente).
3. **Administración de Suppliers** (`/api/v1/admin/**`): comprueba con Users que el solicitante sea superusuario activo y acuña un token de 60 s con los scopes de Suppliers (`app/admin.py`). El «sí» se recuerda `ADMIN_CACHE_TTL_SECONDS` (30 s); un «no» nunca se cachea. Users caído → `503`, no `403`.
4. **Compone** `GET /api/v1/me/overview` (perfil + comunidades en paralelo). Si Community falla devuelve el perfil con `degraded: ["community"]`.
5. **Higiene del proxy:** ignora `X-Forwarded-*` del cliente y pone los suyos, propaga `X-Request-ID`, quita cabeceras *hop-by-hop*, rechaza `%2f`/`%2e`/`..` en la ruta, limita el cuerpo (`MAX_BODY_BYTES`, 413), no sigue redirecciones y mapea fallos: `502` servicio inalcanzable, `504` timeout.
6. **CORS** solo para `CORS_ALLOWED_ORIGINS` (los servicios internos no se exponen al navegador).

Errores propios: `{"detail": "<CODIGO>"}` — `MISSING_TOKEN`, `INVALID_TOKEN`, `ADMIN_REQUIRED`, `ADMIN_NOT_CONFIGURED` (501), `USERS_UNAVAILABLE`, `UPSTREAM_UNAVAILABLE`, `UPSTREAM_TIMEOUT`, `PAYLOAD_TOO_LARGE`, `NOT_FOUND`. Los errores de los servicios pasan sin cambios.

## Configuración

Ver [`.env.example`](.env.example). Imprescindibles: `USERS_URL`, `COMMUNITY_URL`, `SUPPLIERS_URL`, `PAYMENTS_URL`, `JWT_PUBLIC_KEY` o `JWT_PUBLIC_KEY_PATH`. El arranque **falla** si falta alguna, si se le entrega una clave privada, si `SUPPLIERS_JWT_KEY` (HS256) tiene < 32 caracteres, o si hay CORS `*` con `ENVIRONMENT=production`. Sin `SUPPLIERS_JWT_KEY`, `/admin/**` responde `501`.

**Users debe incluir `api-gateway` en `JWT_AUDIENCES`** (el compose raíz ya lo hace); si no, todo token será rechazado con 401.

## Pruebas

```bash
pip install -r requirements-dev.txt && pytest        # 79 pruebas; los microservicios se simulan con MockTransport. Para validar el OpenAPI necesita pyyaml y openapi-spec-validator (en requirements-dev.txt)
```

## Límites conocidos

* **Sin rate limiting propio**: Users limita login/registro en memoria por proceso. Con varias réplicas, añádalo en el gateway o en el proxy HTTPS de delante (Redis).
* **JWT stateless**: un usuario desactivado conserva su token hasta `exp` (≤ 30 min) en las rutas que no consultan a Users; las escrituras de Community sí lo comprueban. Para `/admin/**` el máximo es `ADMIN_CACHE_TTL_SECONDS`.
* **El cuerpo se lee completo** (hasta `MAX_BODY_BYTES`) antes de reenviar; no hay *streaming* de subidas grandes.
* **Sin TLS propio**: ponga un proxy HTTPS delante y fije `FORWARDED_ALLOW_IPS` si usa `--proxy-headers`.
