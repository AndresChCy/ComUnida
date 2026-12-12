# Backend ComUnida

Backend dividido en microservicios detrás de **un único API Gateway**. Cada servicio tiene **su propia
base de datos** y nadie accede a la de otro: se hablan solo por HTTP/gRPC y los ids entre servicios son
referencias lógicas (UUID), sin claves foráneas compartidas.

| Servicio                     | Carpeta                                                       | Responsabilidad                                                                                                       |
| ---------------------------- | ------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| **API Gateway**        | [`services/gateway`](services/gateway)                       | Única entrada pública. Valida el JWT, enruta, compone respuestas y protege la administración de Suppliers          |
| **Users**              | [`services/users`](services/users)                           | Identidad: registro, login, JWT (RS256), datos personales, roles globales y supresión de datos (Ley 21.719)          |
| **Community Shopping** | [`services/community_shopping`](services/community_shopping) | Comunidades y pedidos colectivos; fachada de solo lectura del catálogo y solicitudes de compra de un pedido          |
| **Suppliers**          | [`services/suppliers`](services/suppliers)                   | Proveedores mayoristas, catálogo con lotes y precios, solicitudes de compra (correo al proveedor)                    |
| **Payments**           | [`services/payments`](services/payments)                     | Pagos con Webpay Plus (Transbank, pago inmediato) y su historial; pide a Community el monto y le informa el resultado |

## Arquitectura

```
                      ┌────────────────────────────── red `backend` (interna) ─────────────────────────────┐
 Frontend ──HTTPS──▶  │  API GATEWAY :8000                                                                │
  (JWT Bearer)        │   ├─ /auth /users /roles /privacy ──────────────▶ Users ──▶ users-db              │
                      │   ├─ /communities /orders /catalog /users/{id}/communities                         │
                      │   │                        ▼                                                        │
                      │   │                  Community Shopping ──▶ community-db                           │
                      │   │                        │  ├─ gRPC (JWT 60 s, catalog:read, purchases:*) ──┐    │
                      │   │                        │  └─ REST: ¿usuario activo? (token de servicio)   │    │
                      │   ├─ /payments, /payments/return ───▶ Payments ──▶ payments-db  ──▶ Transbank    │
                      │   │                     └─ REST interno (X-Internal-Token) ──▶ Community        │
                      │   └─ /admin/** (solo superusuarios) ──────────────────────────────▶ Suppliers ┘    │
                      │                                                                  │  └▶ suppliers-db│
                      └──────────────────────────────────────────────────────────────────┼─ SMTP ▶ Mailpit ┘
```

Solo el gateway publica un puerto. Users, Community y Suppliers viven en una red interna sin salida a Internet; Payments además tiene salida a Internet (solo hacia Transbank) pero no publica puertos.

### Qué hace el gateway (y qué no)

| Ruta pública                                                                                     | Destino                                                                             | Acceso               |
| ------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- | -------------------- |
| `POST /api/v1/auth/{register,login,forgot-password,reset-password,request-verify-token,verify}` | Users                                                                               | público             |
| `/api/v1/auth/logout`, `/users/**`, `/roles/**`, `/privacy/**`                            | Users                                                                               | JWT                  |
| `/api/v1/users/{id}/communities`                                                                | Community                                                                           | JWT                  |
| `/api/v1/communities/**`, `/orders/**` (incluye `purchase-requests`)                        | Community                                                                           | JWT                  |
| `/api/v1/catalog/**`                                                                            | Community (fachada de Suppliers)                                                    | JWT                  |
| `POST /api/v1/payments`                                                                         | Payments (inicia el pago de **mi** participación; paga el usuario del token) | JWT                  |
| `GET\|POST /api/v1/payments/return`                                                              | Payments (adonde Transbank devuelve al navegador; redirige al frontend)             | público (sin token) |
| `/api/v1/admin/{suppliers,catalog,products,offers,purchase-requests}/**`                        | Suppliers (`/api/v1/...`)                                                         | JWT + superusuario   |
| `GET /api/v1/me/overview`                                                                       | Users + Community, compuesto                                                        | JWT                  |
| `GET /health` · `GET /health/ready`                                                          | propio / estado de los 4 servicios                                                  | público             |

* **No se exponen** `/auth/service-token` ni `/internal/**` (credenciales y rutas de máquina, incluida la API interna de pedidos que usa Payments): responden 404. De `/payments` solo salen las dos rutas de la tabla.
* **El JWT se valida en el gateway** (clave pública, `aud = api-gateway`) **y de nuevo en cada servicio** (su propia `aud`): defensa en profundidad. El token del usuario se reenvía tal cual a Users y Community.
* **Administración de Suppliers.** Suppliers no conoce personas, solo valida un JWT propio con *scopes*, y el JWT de Users no trae roles. Por eso, para `/admin/**` el gateway (1) pregunta a Users con el token del usuario si es superusuario activo (recuerda el «sí» 30 s), y (2) acuña un token de 60 s con los scopes de Suppliers. **El token del usuario nunca llega a Suppliers.**
* Reglas de negocio y permisos de dominio (admin de comunidad, dueño del pedido…) siguen en cada servicio.

## Pagos: flujo completo

1. La persona se une al pedido (`POST /orders/{id}/participants`). Community calcula **lo que debe** (`amount_due`, pesos enteros) con el precio por unidad que guardó al crear el pedido: `(precio del lote + envío estimado) ÷ contenido del lote`, de la oferta de Suppliers de menor precio por unidad que se pueda cobrar en CLP (`SHIPPING_RATE_BPS`, 10 % por defecto). Si ninguna oferta del producto sirve, la línea queda sin precio y ese pedido no se puede pagar (`422`).
2. `POST /api/v1/payments` `{ "order_id": "…" }` con el JWT → Payments pide el monto a Community, crea la transacción en Transbank y devuelve `{ token, url, amount, … }`. El frontend envía el navegador a `url` con el campo de formulario `token_ws` (POST).
3. Transbank devuelve al navegador a `PUBLIC_API_URL/api/v1/payments/return` (**el gateway**); Payments confirma el cobro, informa a Community y redirige al frontend con `?pago=aprobado|rechazado|cancelado|expirado|error&pedido=<id>`.
4. La participación pasa a `payment_status = CAPTURED` cuando `amount_paid ≥ amount_due`. Una participación pagada no puede retirarse.

Las unidades se reservan al unirse (`RESERVATION_MINUTES`, 0 = sin vencimiento) y se vuelven a apartar `PAYMENT_HOLD_MINUTES` al iniciar un pago. Una reserva vencida y sin pagar deja de ocupar cupo.

## Cómo se hablan los servicios

1. **Identidad → JWT validado localmente.** Users firma (RS256, clave privada solo en Users); el gateway y los servicios validan con la clave **pública** (`iss`, `aud`, `exp`). La identidad es siempre el `sub` del token, nunca un campo del cuerpo.
2. **Estado del usuario → servicio-a-servicio.** Un JWT sigue válido minutos tras desactivar al usuario; antes de **escribir**, Community pregunta a Users si sigue activo con credenciales de máquina (OAuth2 *client credentials*). Si Users falla → `503`.
3. **Community → Suppliers (gRPC).** Verifica `product_id` al crear un pedido y gestiona las solicitudes de compra. Cada llamada lleva un JWT HS256 de 60 s firmado con `SUPPLIERS_JWT_KEY`, con solo los permisos que necesita (nunca `catalog:write`).
4. **Payments ↔ Community (REST interno).** Payments no conoce la base de pedidos. Al iniciar un pago llama a `POST /internal/v1/orders/{id}/payments/prepare` (Community valida que la persona sea miembro y participe, aparta sus unidades y devuelve el monto en pesos); al volver de Transbank informa el resultado con `.../payments/settle`. Ambas llevan `X-Internal-Token: $INTERNAL_API_TOKEN` (secreto compartido, generado por `bootstrap.sh`). Si Community cae justo después de cobrar, el pago queda `CAPTURED` con `settled_at = NULL` y se reintenta informar cuando la persona vuelva a pasar por `/payments/return`.
5. **Supresión de datos (Ley 21.719).** Users publica un *feed*; `community-privacy-sync` lo consume y desvincula al usuario en Community. Suppliers no guarda datos de personas (solo `source_order_id`).

| Credencial                                  | Scope / permisos                        | Para qué                         | Quién la tiene                 |
| ------------------------------------------- | --------------------------------------- | --------------------------------- | ------------------------------- |
| `community-shopping`                      | `users:read-status`                   | ¿existe/está activo el usuario? | `community-api`               |
| `community-privacy`                       | `erasure:read-feed`                   | feed de supresiones               | `community-privacy-sync`      |
| `SUPPLIERS_JWT_KEY` (HS256)               | `catalog:read`, `purchases:*`       | Community → Suppliers            | `community-api`               |
| `SUPPLIERS_JWT_KEY` (HS256)               | todos (solo admins)                     | Gateway → Suppliers              | `gateway`                     |
| `INTERNAL_API_TOKEN` (secreto compartido) | API interna `/internal/v1` de pedidos | Payments → Community             | `payments`, `community-api` |

> Limitación conocida: con HS256 compartido, quien tenga `SUPPLIERS_JWT_KEY` puede acuñar tokens con cualquier permiso. Para aislar Community del gateway, use una clave por servicio o RS256 (ver `services/suppliers/README.md`).

## Puesta en marcha (Docker Compose)

```bash
cp .env.example .env              # complete contraseñas y secretos
./scripts/bootstrap.sh            # 1ª vez: claves RSA, credenciales de máquina y SUPPLIERS_JWT_KEY
docker compose up --build
docker compose exec suppliers python scripts/seed_demo.py   # catálogo de demostración (opcional)
```

| URL                   | Qué                                                                                                                                                                                                 |
| --------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| http://localhost:8000 | **API Gateway** (único acceso del frontend). Su `/docs` en desarrollo solo muestra sus rutas propias; la referencia completa está en [`openapi.yaml`](services/gateway/docs/openapi.yaml) |
| http://localhost:8025 | Mailpit: correos que «recibe» el proveedor (solo localhost)                                                                                                                                        |

Primer administrador y oficial de protección de datos: las instrucciones se imprimen al final de `bootstrap.sh`.

Flujo de ejemplo: `register` → `login` → `GET /api/v1/catalog` → crear pedido con ids reales → cerrarlo → `POST /orders/{id}/purchase-requests` → `.../send` (revise Mailpit).

> **Compose no se pudo ejecutar al preparar este trabajo** (sin Docker en el entorno). Se validó el YAML y se probaron por separado las suites de Community, Payments y del gateway. **Pruebe `docker compose up` antes de depender de él.**

## Cada servicio por separado

* **Users:** `services/users` (tiene su compose). **Suppliers:** `services/suppliers` (compose propio con Mailpit). **Payments:** `services/payments` (compose propio; ver su README).
* **Community Shopping:** su compose arranca en **modo demostración** (sin JWT, usuarios ficticios, sin Suppliers); se niega con `ENVIRONMENT=production`.
* **Gateway:** `cd services/gateway && pip install -r requirements-dev.txt && pytest`.

## Convenciones entre servicios

* **Contratos.** `community_shopping/docs/users-service.openapi.yaml` (lo que se exige a Users), `docs/openapi.yaml` (API de Community; un test falla si el código se desvía) y `app/proto/suppliers.proto` (copia; lo versiona Suppliers).
* **Validador JWT compartido.** Fuente canónica: `services/users/app/core/security.py`; Community y el gateway guardan una copia idéntica. `python shared/sync_security.py` la actualiza y `--check` falla si hay desvío (úselo en CI).
* **Nuevo servicio que consuma Users** (así se añadió Payments; `payments` ya está en `CONSUMERS`): copiar el validador (`sync_security.py` → `CONSUMERS`), crear su credencial (`create-service-client`), añadir su audiencia a `JWT_AUDIENCES` de Users, añadir su ruta en `services/gateway/app/routing.py` y consumir el feed de supresiones.
* **Secretos.** `secrets/` y `.env` no se versionan. La clave privada JWT solo existe en los contenedores de Users.
