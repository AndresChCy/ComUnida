# ComUnida — Guía de uso del API Gateway

Esta guía enseña a usar el backend de ComUnida **leyendo solo esto**. Todo el backend (cuentas,
comunidades, pedidos grupales, catálogo de proveedores y pagos) se usa a través de **una única
dirección**: el API Gateway. No necesita conocer, ni llamar, ni desplegar nada más.

| Documento | Para qué |
|---|---|
| **Esta guía** (`GUIA.md`) | Aprender los conceptos y el flujo completo, con ejemplos. |
| [`openapi.yaml`](openapi.yaml) | Referencia exacta de cada endpoint: campos, validaciones y errores. Ábralo con Swagger UI, Redoc, Postman o genere un cliente con él. |

> **Nota.** El gateway también publica un `/docs` propio en desarrollo, pero solo describe sus tres
> rutas internas de composición y salud. La referencia completa y fiel es `openapi.yaml`.

## Contenido

1. [Qué es y para qué sirve](#1-qué-es-y-para-qué-sirve)
2. [Empezar en 5 minutos](#2-empezar-en-5-minutos)
3. [Reglas que valen para todas las llamadas](#3-reglas-que-valen-para-todas-las-llamadas)
4. [Recorrido completo: de la cuenta al pago](#4-recorrido-completo-de-la-cuenta-al-pago)
5. [Qué hace cada función](#5-qué-hace-cada-función)
6. [Estados y reglas de negocio](#6-estados-y-reglas-de-negocio)
7. [Errores y reintentos](#7-errores-y-reintentos)
8. [Cómo integrar el frontend](#8-cómo-integrar-el-frontend)
9. [Preguntas frecuentes](#9-preguntas-frecuentes)

---

## 1. Qué es y para qué sirve

ComUnida permite que un grupo de personas (una **comunidad**) compre junto a proveedores
mayoristas: alguien abre un **pedido grupal**, los miembros se **unen** indicando cuánto quieren,
**pagan** su parte con Webpay y, cuando el pedido se cierra, se le pide la compra al proveedor.

```
                 ┌───────────────────────────────────────────┐
  Su aplicación  │              API GATEWAY                  │
  (web, móvil,   │   http://localhost:8000   (desarrollo)    │
  scripts)  ───► │                                           │
                 │  • valida su sesión (JWT)                 │
                 │  • decide quién puede llamar a qué        │
                 │  • reenvía y le devuelve la respuesta     │
                 └───────────────────────────────────────────┘
```

Lo que **hace** el gateway por usted:

* **Un solo punto de entrada.** Una URL base, un formato de errores, una forma de autenticarse.
* **Autenticación.** Comprueba su token antes de dejar pasar la petición. Sin token válido no se
  llega a ninguna operación privada.
* **Control de acceso.** Separa lo público, lo que exige sesión y lo que es solo para
  administradores. Todo lo que no está documentado aquí responde `404`.
* **Composición.** Ofrece `GET /api/v1/me/overview`: su perfil y sus comunidades en una llamada.
* **Salud.** `GET /health` y `GET /health/ready` para monitorear.

Lo que **no hace**: no inventa reglas de negocio. Las reglas (quién puede cerrar un pedido, cuánto
se paga, qué estados existen) están descritas en `openapi.yaml` y en la sección 6.

---

## 2. Empezar en 5 minutos

### 2.1 Dirección base

| Entorno | URL base |
|---|---|
| Desarrollo local (Docker Compose) | `http://localhost:8000` |
| Producción | La que le entregue el equipo de operación. Siempre `https`. |

Todas las rutas de negocio cuelgan de **`/api/v1`**.

### 2.2 Su primera sesión (3 llamadas)

```bash
BASE=http://localhost:8000/api/v1

# 1) Crear una cuenta (público)
curl -s -X POST $BASE/auth/register -H 'Content-Type: application/json' -d '{
  "email": "ana@example.cl",
  "password": "una-clave-larga-123",
  "rut": "12.345.678-5",
  "first_name": "Ana",
  "last_name": "Pérez",
  "phone": "+56912345678"
}'

# 2) Iniciar sesión (público). OJO: es un FORMULARIO, no JSON; "username" es el correo.
TOKEN=$(curl -s -X POST $BASE/auth/login \
  -d 'username=ana@example.cl' -d 'password=una-clave-larga-123' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# 3) Llamar a algo privado enviando el token
curl -s $BASE/me/overview -H "Authorization: Bearer $TOKEN"
```

La respuesta del paso 3 trae su perfil y sus comunidades:

```json
{
  "user": { "id": "…", "email": "ana@example.cl", "first_name": "Ana", "roles": [], "…": "…" },
  "communities": [],
  "degraded": []
}
```

Si ve eso, ya está usando todo el backend.

---

## 3. Reglas que valen para todas las llamadas

### 3.1 Autenticación

* Solo son **públicos**: registro, inicio de sesión, recuperación de contraseña, verificación de
  correo, el retorno de Webpay (lo llama Transbank, no usted) y `/health`.
* Todo lo demás exige la cabecera `Authorization: Bearer <access_token>`.
* El token dura **30 minutos** por defecto y **no se renueva**: cuando una llamada responde `401`,
  vuelva a iniciar sesión. Conserve el momento de inicio de sesión (o lea el `exp` del JWT) para
  anticiparse.
* **Cerrar sesión** (`POST /auth/logout`) no invalida el token en el servidor: el cierre real es
  que su aplicación lo **descarte**.
* Un token sigue siendo válido hasta vencer aunque la cuenta se desactive, pero las operaciones
  que escriben comprueban que la cuenta siga activa.

### 3.2 «Quién soy» sale del token

Ningún endpoint le pide su propio id. Cuando crea una comunidad, un pedido, se une o paga, el
sistema sabe quién es por el token. Los campos `created_by`, `user_id` y `acting_user_id` que
aparecen en algunos cuerpos están **deprecados**: **no los envíe**. Si los envía, deben coincidir
con su token; si no, `403`.

### 3.3 Formatos

| Dato | Formato |
|---|---|
| Identificadores | UUID (texto). |
| Fechas | ISO 8601. Las que **usted envía** (p. ej. `closing_at`) **deben** llevar zona horaria: `2026-12-20T18:00:00-03:00`. |
| Cantidades que usted envía (`goal_amount`, `quantity`) | Número o texto decimal mayor que 0, hasta 9 enteros y 3 decimales: `10`, `"2.5"`. |
| Cantidades que recibe | **Siempre texto con 3 decimales**: `"10.000"`. Nunca número. |
| Importes de proveedor (catálogo, solicitudes de compra) | Texto con 2 decimales: `"8000.00"`. |
| Lo que paga una persona (`amount`, `amount_due`, `amount_paid`, `unit_price`) | **Enteros en pesos chilenos (CLP)**. |
| Unidades (`unit`) | `UNIT`, `KG`, `G`, `L`, `ML`. |
| Cuerpos | `application/json`, salvo el inicio de sesión (formulario). Máximo **1 MiB**. |

### 3.4 Otras convenciones

* **Barra final.** `/communities` y `/communities/` son equivalentes; en el resto de rutas no use barra final.
* **Sin paginación**, salvo donde existe `limit`/`offset` (usuarios, solicitudes de supresión,
  catálogo y solicitudes de compra de administración).
* **Tolere lo nuevo.** Ignore los campos desconocidos de las respuestas y no se rompa ante valores
  nuevos de un `status`: se pueden añadir sin cambiar de versión.
* **`X-Request-ID`.** Cada respuesta trae esta cabecera. Puede enviar la suya (8–64 caracteres
  alfanuméricos o `-`); si no, se genera. **Indíquela siempre al reportar un problema.**
* **CORS.** Solo los orígenes autorizados en el despliegue pueden llamar desde un navegador. Si el
  navegador bloquea sus llamadas, pida que autoricen el origen de su frontend.
* **Reintentos.** Las escrituras (`POST`) **no son idempotentes**. Ver la sección 7.

---

## 4. Recorrido completo: de la cuenta al pago

Este recorrido usa todo el negocio de principio a fin. Supone `BASE` y `TOKEN` como en la sección 2.
Los ids (`$COMMUNITY`, `$ORDER`, …) salen de las respuestas anteriores.

### Paso 1 · Descubrir qué se puede comprar

```bash
curl -s "$BASE/catalog?name=arroz" -H "Authorization: Bearer $TOKEN"
```

Devuelve productos comprables, cada uno con su proveedor y sus **ofertas de lote** (cuántas
unidades trae el lote y cuánto cuesta en total). Guarde el `id` del producto: es el `product_id`
que se usa al crear un pedido.

```json
[{
  "id": "6d2f…", "name": "Arroz grado 1", "brand": "Don Pepe", "category": "Abarrotes",
  "supplier": { "id": "9a1c…", "name": "Mayorista Sur" },
  "offers": [{ "id": "b7e0…", "quantity": 20, "unit_of_measure": "bolsa",
               "unit_content": "1.000", "content_unit": "kg",
               "total_price": "24000.00", "currency": "CLP" }]
}]
```

> Solo aparece lo **comprable**: producto activo, de un proveedor activo y con al menos un lote
> activo. Si el catálogo responde `501`, la conexión con proveedores no está configurada en ese despliegue.

### Paso 2 · Crear o elegir una comunidad

```bash
# Crear: usted queda como su administrador (ADMIN)
curl -s -X POST $BASE/communities -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Junta de vecinos Los Aromos","description":"Compras del barrio","location":"Los Aromos 123, Concepción"}'
```

* `GET /communities` lista las comunidades activas.
* El **administrador** de la comunidad incorpora gente: `POST /communities/{id}/members` con
  `{"user_id": "<uuid de la persona>", "role": "MEMBER"}`. Una persona no puede tener dos membresías
  en la misma comunidad (`409`).
* `GET /communities/{id}/members` lista las membresías.

### Paso 3 · Crear un pedido grupal

Solo un **miembro activo** de la comunidad puede crear pedidos.

```bash
curl -s -X POST $BASE/orders -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{
  "community_id": "'$COMMUNITY'",
  "title": "Arroz para diciembre",
  "description": "Compra mayorista",
  "items": [ { "product_id": "'$PRODUCT'", "goal_amount": "100", "unit": "KG" } ],
  "closing_at": "2026-12-20T18:00:00-03:00"
}'
```

* `items` admite hasta 50 líneas. `goal_amount` es la **meta** de esa línea: lo que el grupo quiere
  juntar. `unit` es la unidad en que se pide.
* El pedido nace `OPEN`. Quien lo crea **no queda inscrito** como participante: debe unirse como cualquiera.
* En la respuesta cada línea trae `unit_price`: el **precio por unidad** en pesos enteros, calculado
  con el precio del lote más un envío estimado, redondeado hacia arriba. Si es `null`, ese producto
  no tiene una oferta cobrable en CLP y el pedido **no se podrá pagar**.

> Los campos `goal_amount` y `unit` a nivel de pedido (sin `items`) son una forma antigua para
> pedidos de un solo producto. Para pedidos nuevos use `items`.

### Paso 4 · Unirse al pedido

```bash
curl -s -X POST $BASE/orders/$ORDER/participants -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":"'$PRODUCT'","quantity":"5"}]}'
```

Reglas: debe ser miembro de la comunidad; el pedido debe estar `OPEN` y dentro de `closing_at`; no
puede tener ya una participación activa; y la suma de lo pedido por todos **no puede superar la meta**
de la línea (igualarla sí se puede). Si la meta se supera → `409`.

La respuesta es su **participación**, con lo que debe pagar:

```json
{ "id": "…", "status": "ACTIVE", "payment_status": "PENDING",
  "item_quantities": [{ "product_id": "…", "quantity": "5.000" }],
  "amount_due": 6600, "amount_paid": 0, "reserved_until": null }
```

* `GET /orders/{id}/participants` lista a todos (incluye quienes se retiraron, `WITHDRAWN`).
* `DELETE /orders/{id}/participants/{user_id}` para **retirarse** (solo usted mismo, y solo con el
  pedido abierto). La fila se conserva como historial y su cantidad deja de contar para la meta.
  Si vuelve a unirse, se reutiliza la misma participación.

### Paso 5 · Pagar con Webpay

El pago es **inmediato** y se hace por lo que a usted **le falta pagar** en ese pedido.

```bash
curl -s -X POST $BASE/payments -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"order_id":"'$ORDER'"}'
```

```json
{ "id": "…", "order_id": "…", "amount": 6600, "status": "CREATED",
  "token": "01ab…", "url": "https://webpay3gint.transbank.cl/webpayserver/initTransaction" }
```

Ahora **su frontend envía el navegador de la persona a Webpay**:

```html
<form method="POST" action="{url de la respuesta}">
  <input type="hidden" name="token_ws" value="{token de la respuesta}">
</form>
<script>document.forms[0].submit()</script>
```

La persona paga (o abandona) en el sitio de Transbank, y **Transbank devuelve su navegador al
gateway** (`/api/v1/payments/return`). El gateway confirma el cobro, lo registra en su participación
y la **redirige a su frontend**:

```
{FRONTEND_URL}/?pago=<resultado>&pedido=<id del pedido>
```

| `pago` | Significa |
|---|---|
| `aprobado` | Cobro confirmado. Se suma a `amount_paid`. |
| `rechazado` | El medio de pago fue rechazado. |
| `cancelado` | La persona anuló el pago en el sitio de Transbank. |
| `expirado` | Se agotó el tiempo para pagar. |
| `error` | Falló algo al confirmar. (`pedido` puede faltar si no se pudo identificar el pago.) |

**Su frontend solo debe leer `pago` y `pedido`** de esa dirección y luego consultar
`GET /orders/{pedido}/participants` para mostrar el estado actualizado. No llame usted a
`/payments/return`.

Detalles que importa conocer:

* Al iniciar el pago se **aparta** su cantidad durante 10 minutos (`reserved_until`). Si vence sin
  pagar, la reserva se libera y habrá que iniciar otro pago (puede responder `409`).
* Iniciar un pago nuevo deja sin efecto el anterior no completado.
* Un pago aprobado **no se reembolsa ni se libera automáticamente**.
* Si no hay nada que pagar o el pedido está cerrado → `409`. Pedido sin precios → `422`.

### Paso 6 · Cerrar el pedido

El **creador del pedido** o un **administrador de la comunidad** cambia el estado:

```bash
curl -s -X PATCH $BASE/orders/$ORDER/status -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"status":"CLOSED"}'
```

`OPEN → CLOSED | CANCELLED` y `CLOSED → COMPLETED | CANCELLED`. `COMPLETED` y `CANCELLED` son finales.
Cualquier otra transición es `409`.

> El estado **no cambia solo** cuando llega `closing_at`: la fecha se comprueba en cada operación
> (unirse, retirarse, pagar), pero alguien debe cerrar el pedido explícitamente.

### Paso 7 · Pedir la compra al proveedor

Con el pedido `CLOSED`, el creador o un administrador de la comunidad pide la compra:

```bash
# 1) Crear la solicitud (queda en DRAFT). Se indica el lote y cuántos lotes; NO se envían precios.
curl -s -X POST $BASE/orders/$ORDER/purchase-requests -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{
  "delivery_address": "Los Aromos 123, Concepción",
  "contact_email": "ana@example.cl",
  "items": [ { "product_id": "'$PRODUCT'", "lot_offer_id": "'$OFFER'", "number_of_lots": 5 } ]
}'

# 2) Enviarla al proveedor por correo
curl -s -X POST $BASE/orders/$ORDER/purchase-requests/$REQUEST/send -H "Authorization: Bearer $TOKEN"
```

* Una solicitud va a **un solo proveedor**. Si el pedido mezcla productos de varios, cree una
  solicitud por proveedor (mezclarlos en una → `422`).
* Los precios y el total los **calcula el sistema**; si envía precios → `422`.
* No puede haber dos solicitudes vigentes (`DRAFT`, `PENDING_SEND`, `SENT`, `CONFIRMED`, `FAILED`)
  del mismo pedido al mismo proveedor (`409`). Una `CANCELLED` o `REJECTED` libera el pedido.
* **Enviar es seguro ante reintentos**: si ya está `SENT` no se reenvía. `SENT` solo significa que el
  correo salió, **no** que el proveedor aceptó. Si el envío falla (`503`) la solicitud queda `FAILED`;
  repita `send`.
* `GET /orders/{id}/purchase-requests` lista las solicitudes del pedido.


### Anexo A · Cargar el catálogo (solo administradores)

Las personas ven el catálogo (paso 1), pero **un administrador de la plataforma** lo carga bajo
`/admin`. Cada llamada exige que su cuenta sea administradora activa (si no, `403 ADMIN_REQUIRED`).

```bash
ADMIN=$BASE/admin

# 1) Registrar un proveedor (su email es donde llegan las solicitudes de compra)
curl -s -X POST $ADMIN/suppliers -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Mayorista Sur","email":"ventas@mayoristasur.cl","phone":"+5641123456"}'

# 2) Registrar un producto de ese proveedor (su "id" será el product_id de los pedidos)
curl -s -X POST $ADMIN/suppliers/$SUPPLIER/products -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Arroz grado 1","brand":"Don Pepe","category":"Abarrotes"}'

# 3) Crear una oferta de lote: 20 bolsas de 1 kg por $24.000 el lote completo
curl -s -X POST $ADMIN/products/$PRODUCT/offers -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"quantity":20,"unit_of_measure":"bolsa","unit_content":"1","content_unit":"kg","total_price":"24000","currency":"CLP"}'
```

* `total_price` es el precio de **todo el lote**, no de una unidad. De ahí sale el precio por unidad
  que pagan las personas (sección 6). Solo se cobran ofertas en `CLP`.
* Un producto puede tener varias ofertas. Editar una oferta **no altera** las solicitudes ya creadas.
* Nada se borra: `DELETE` **desactiva** (proveedor, producto, oferta), es idempotente y conserva el historial.
  Para reactivar un proveedor o un producto use `PATCH` con `{"is_active": true}`.
* Los `PATCH` son parciales. En proveedores, enviar un opcional como `null` lo borra; los campos
  desconocidos se rechazan con `422`.
* `GET /admin/catalog?include_inactive=true` muestra también lo que las personas no ven.

Las **solicitudes de compra** también se pueden gestionar a mano: `POST /admin/purchase-requests`
(se indican oferta y número de lotes, nunca precios), `GET /admin/purchase-requests` (filtros
`supplier_id`, `status`, `source_order_id`), `PATCH /admin/purchase-requests/{id}/status` para
registrar la respuesta del proveedor (`CONFIRMED` o `REJECTED`) o cancelar, y
`POST /admin/purchase-requests/{id}/send` para enviarla por correo. `SENT` y `FAILED` **no se pueden fijar
a mano**: solo los deja la operación de envío.

### Anexo B · Pedir que se borren mis datos (Ley 21.719)

Cualquier persona puede ejercer su derecho de supresión desde la API:

```bash
# La persona abre la solicitud (pide su contraseña para confirmar que es ella). No borra nada todavía.
curl -s -X POST $BASE/users/me/erasure-requests -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"password":"una-clave-larga-123","note":"Quiero cerrar mi cuenta"}'
# → 202 con la solicitud, su estado y su plazo (30 días corridos)

# Seguimiento
curl -s $BASE/users/me/erasure-requests -H "Authorization: Bearer $TOKEN"
```

La resuelve el **oficial de protección de datos** (usuario con el rol `data-protection-officer`; ser
administrador **no** basta) con `/privacy/erasure-requests`: listar (filtros `status` y `overdue`),
ver, **prorrogar** una sola vez (hasta 30 días más, con razón), **rechazar** con causal legal y
justificación, o **ejecutar**. Ejecutar es **irreversible**: exige confirmar el id del titular
(`confirm_user_id`), la contraseña de quien ejecuta y la revisión de retención; no se puede ejecutar la
propia solicitud ni suprimir al último administrador. Al ejecutarse, los datos de la persona se
eliminan o anonimizan en toda la plataforma.

---

## 5. Qué hace cada función

Cada tabla sale directamente de `openapi.yaml`. **Acceso**: *Pública* = sin token; *Sesión* =
cualquier persona con token válido (el negocio puede exigir además ser miembro, creador, etc.);
*Administrador* = solo administradores de la plataforma; *Oficial de datos* = rol
`data-protection-officer`.

_Las rutas se muestran relativas a `/api/v1`, salvo `/health`._

### Autenticación

Registro, inicio de sesión, recuperación de contraseña y verificación de correo. Casi todo es público.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `POST /auth/register` | Crear una cuenta | Pública |
| `POST /auth/login` | Iniciar sesión y obtener el token | Pública |
| `POST /auth/logout` | Cerrar sesión | Sesión |
| `POST /auth/forgot-password` | Pedir un correo para restablecer la contraseña | Pública |
| `POST /auth/reset-password` | Fijar una contraseña nueva con el token del correo | Pública |
| `POST /auth/request-verify-token` | Pedir un correo para verificar la cuenta | Pública |
| `POST /auth/verify` | Verificar el correo con el token recibido | Pública |

### Mi cuenta

Perfil de la persona autenticada y su solicitud de supresión de datos.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /users/me` | Ver mi perfil | Sesión |
| `PATCH /users/me` | Editar mi perfil | Sesión |
| `GET /users/me/erasure-requests` | Ver mis solicitudes de supresión de datos | Sesión |
| `POST /users/me/erasure-requests` | Solicitar la supresión de mi cuenta y mis datos | Sesión |

### Comunidades

Grupos de personas que compran juntas. Quien crea una comunidad queda como su administrador.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /communities` | Listar las comunidades activas | Sesión |
| `POST /communities` | Crear una comunidad | Sesión |
| `GET /communities/{community_id}` | Obtener una comunidad | Sesión |
| `GET /communities/{community_id}/members` | Listar los miembros de una comunidad | Sesión |
| `POST /communities/{community_id}/members` | Incorporar un miembro | Sesión |
| `GET /users/{user_id}/communities` | Listar las comunidades de un usuario | Sesión |

### Pedidos

Pedidos grupales dentro de una comunidad: participantes, cantidades, estados y solicitudes de compra al proveedor.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `POST /orders` | Crear un pedido grupal | Sesión |
| `GET /orders/{order_id}` | Obtener un pedido | Sesión |
| `PATCH /orders/{order_id}/status` | Cambiar el estado de un pedido | Sesión |
| `GET /communities/{community_id}/orders` | Listar los pedidos de una comunidad | Sesión |
| `GET /orders/{order_id}/participants` | Listar los participantes de un pedido | Sesión |
| `POST /orders/{order_id}/participants` | Participar en un pedido | Sesión |
| `DELETE /orders/{order_id}/participants/{user_id}` | Retirarse de un pedido | Sesión |
| `GET /orders/{order_id}/purchase-requests` | Listar las solicitudes de compra de un pedido | Sesión |
| `POST /orders/{order_id}/purchase-requests` | Crear una solicitud de compra al proveedor para un pedido cerrado | Sesión |
| `POST /orders/{order_id}/purchase-requests/{request_id}/send` | Enviar al proveedor una solicitud de compra del pedido | Sesión |

### Catálogo

Productos comprables, con su proveedor y sus lotes (solo lectura). Los `id` se usan al crear pedidos.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /catalog` | Catálogo de productos de los proveedores | Sesión |
| `GET /catalog/{product_id}` | Obtener un producto del catálogo con sus lotes | Sesión |

### Pagos

Pago de la participación de una persona en un pedido con Webpay Plus.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `POST /payments` | Iniciar el pago de mi participación | Sesión |
| `GET /payments/return` | Retorno de Webpay (GET) — lo llama Transbank, no el frontend | Pública |
| `POST /payments/return` | Retorno de Webpay (POST) — lo llama Transbank, no el frontend | Pública |

### Composición

Respuestas que reúnen varios datos en una sola llamada.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /me/overview` | Mi perfil y mis comunidades en una sola llamada | Sesión |

### Administración de usuarios

Solo administradores: usuarios y roles de la plataforma.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /users` | Listar usuarios | Administrador |
| `GET /users/{user_id}` | Ver un usuario | Usted o administrador |
| `PATCH /users/{user_id}` | Editar un usuario (administrador) | Administrador |
| `DELETE /users/{user_id}` | Desactivar un usuario (administrador) | Administrador |
| `GET /roles` | Listar roles | Administrador |
| `POST /roles` | Crear un rol | Administrador |
| `PATCH /roles/{role_id}` | Editar un rol | Administrador |
| `POST /roles/{role_id}/users/{user_id}` | Asignar un rol a un usuario | Administrador |
| `DELETE /roles/{role_id}/users/{user_id}` | Quitar un rol a un usuario | Administrador |

### Protección de datos

Solo quien tenga el rol `data-protection-officer` (ser administrador no basta): gestión de las solicitudes de supresión de datos (Ley 21.719).

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /privacy/erasure-requests` | Listar solicitudes de supresión | Oficial de datos |
| `POST /privacy/erasure-requests` | Registrar una solicitud de supresión en nombre de un titular | Oficial de datos |
| `GET /privacy/erasure-requests/{request_id}` | Ver una solicitud de supresión | Oficial de datos |
| `POST /privacy/erasure-requests/{request_id}/extend` | Prorrogar el plazo de una solicitud | Oficial de datos |
| `POST /privacy/erasure-requests/{request_id}/reject` | Rechazar una solicitud con fundamento legal | Oficial de datos |
| `POST /privacy/erasure-requests/{request_id}/execute` | Ejecutar la supresión (IRREVERSIBLE) | Oficial de datos |

### Admin: proveedores

Solo administradores: alta y mantenimiento de proveedores mayoristas.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /admin/suppliers` | Listar proveedores | Administrador |
| `POST /admin/suppliers` | Registrar un proveedor | Administrador |
| `GET /admin/suppliers/{supplier_id}` | Consultar un proveedor | Administrador |
| `PATCH /admin/suppliers/{supplier_id}` | Editar un proveedor (parcial) | Administrador |
| `DELETE /admin/suppliers/{supplier_id}` | Desactivar un proveedor | Administrador |

### Admin: catálogo

Solo administradores: productos de cada proveedor y sus ofertas de lote (cantidad y precio).

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /admin/catalog` | Catálogo de todos los proveedores | Administrador |
| `GET /admin/catalog/{product_id}` | Consultar un producto con sus ofertas | Administrador |
| `POST /admin/suppliers/{supplier_id}/products` | Registrar un producto de un proveedor | Administrador |
| `PATCH /admin/products/{product_id}` | Editar un producto (parcial) | Administrador |
| `DELETE /admin/products/{product_id}` | Desactivar un producto | Administrador |
| `POST /admin/products/{product_id}/offers` | Crear una oferta de lote para un producto | Administrador |
| `PATCH /admin/offers/{offer_id}` | Editar una oferta (parcial) | Administrador |
| `DELETE /admin/offers/{offer_id}` | Desactivar una oferta | Administrador |

### Admin: solicitudes de compra

Solo administradores: solicitudes de compra a proveedores y su envío por correo.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /admin/purchase-requests` | Listar solicitudes de compra | Administrador |
| `POST /admin/purchase-requests` | Crear una solicitud de compra a un proveedor | Administrador |
| `GET /admin/purchase-requests/{request_id}` | Consultar una solicitud y sus detalles | Administrador |
| `PATCH /admin/purchase-requests/{request_id}/status` | Actualizar el estado de una solicitud | Administrador |
| `POST /admin/purchase-requests/{request_id}/send` | Enviar la solicitud al proveedor por correo | Administrador |

### Salud

Estado del servicio. Públicos.

| Operación | Para qué sirve | Acceso |
|---|---|---|
| `GET /health` | ¿Está vivo el gateway? | Pública |
| `GET /health/ready` | ¿Está lista toda la plataforma? | Pública |

---

## 6. Estados y reglas de negocio

### Comunidad

| Dato | Valores |
|---|---|
| Rol de miembro (`role`) | `ADMIN` (administra la comunidad, incorpora gente, cierra pedidos) · `MEMBER` |
| Estado de membresía (`status`) | `ACTIVE` · `PENDING` · `REMOVED` |

Una comunidad desactivada se trata como inexistente (`404`).

### Pedido (`status`)

| Estado | Pasa a | Qué se puede hacer |
|---|---|---|
| `OPEN` | `CLOSED`, `CANCELLED` | Unirse, retirarse, pagar. |
| `CLOSED` | `COMPLETED`, `CANCELLED` | Pedir la compra al proveedor. Ya no se une ni se retira nadie. |
| `COMPLETED` | — | Final. |
| `CANCELLED` | — | Final. |

Solo cambian el estado el **creador** del pedido o un **administrador de la comunidad**.

### Participación

| Campo | Valores / significado |
|---|---|
| `status` | `ACTIVE` · `WITHDRAWN` (se retiró; se conserva como historial) |
| `payment_status` | `PENDING` · `AUTHORIZED` · `CAPTURED` (pagado) · `RELEASED` · `EXPIRED` · `FAILED` |
| `amount_due` | Pesos enteros que debe pagar. `null` si el pedido no tiene precio. |
| `amount_paid` | Pesos enteros ya pagados (suma de sus pagos aprobados). |
| `reserved_until` | Hasta cuándo se le apartan las unidades mientras paga. `null` = sin vencimiento. |

### Pago (`status`)

`CREATED` (esperando que la persona pague en Webpay) · `CAPTURED` (aprobado y cobrado) ·
`FAILED` (rechazado, cancelado, vencido o con error). `AUTHORIZED` y `RELEASED` existen pero hoy no se usan.

### Solicitud de compra (`status`)

Nace en `DRAFT`. Al **enviarla** pasa a `SENT` (el correo salió) y después el proveedor la deja
`CONFIRMED` o `REJECTED`. Si el envío falla queda `FAILED` y se reintenta repitiendo `send`.
`PENDING_SEND` es «lista para enviarse». Se puede pasar a `CANCELLED` desde `DRAFT`, `PENDING_SEND`,
`FAILED` y `SENT` (en este último caso solo deja constancia: no avisa al proveedor). `CONFIRMED`,
`REJECTED` y `CANCELLED` son finales. **Los clientes deben tolerar valores nuevos.**

### Reglas que se cumplen siempre

1. Un pedido solo lo crea un miembro activo de su comunidad.
2. Solo los miembros de la comunidad participan en sus pedidos.
3. Una persona tiene **una sola** participación por pedido.
4. No se participa ni se retira en un pedido que no esté `OPEN` o cuya `closing_at` haya vencido.
5. **Meta:** la suma de lo pedido por los participantes `ACTIVE` nunca supera la meta de cada línea
   (se puede igualar). Se comprueba de forma segura ante peticiones simultáneas.
6. Precio por unidad = (precio del lote + envío estimado) ÷ contenido del lote, redondeado **hacia arriba**.
   Se cobra solo en CLP.

---

## 7. Errores y reintentos

Los errores de negocio responden `{"detail": "<texto>"}`. **Decida por el código HTTP, no por el texto**
(salvo los códigos en MAYÚSCULAS, que son estables).

| Código | Cuándo | Qué hacer |
|---|---|---|
| `400` | Solo en cuenta/autenticación. `detail` es un código (`LOGIN_BAD_CREDENTIALS`, `REGISTER_USER_ALREADY_EXISTS`, …) o `{code, reason}`. | Corregir los datos. Muestre un mensaje propio según el código. |
| `401` | `MISSING_TOKEN` (sin cabecera) o `INVALID_TOKEN` (firma, vencimiento o cuenta desactivada). | Iniciar sesión de nuevo. |
| `403` | Permiso de negocio (no es miembro, no es el creador…) o `ADMIN_REQUIRED` en `/admin`. | No reintentar: falta permiso. |
| `404` | No existe o está inactivo; también rutas que no existen en esta API (`NOT_FOUND`). | Revisar el id. |
| `409` | Choca con el estado actual: pedido cerrado, participación duplicada, meta superada, transición inválida. | Consultar el estado y decidir. |
| `413` | `PAYLOAD_TOO_LARGE`: cuerpo mayor a 1 MiB. | Reducir el cuerpo. |
| `422` | Cuerpo inválido (`detail` es una lista `{loc, msg, type}`) o regla de negocio (`detail` es texto). | Corregir y reenviar. |
| `429` | Demasiados intentos en login, registro o recuperación. | Esperar los segundos de `Retry-After`. |
| `501` | Función no configurada en el despliegue (`ADMIN_NOT_CONFIGURED`, catálogo sin conectar). | Avisar a operación. |
| `502` / `504` | `UPSTREAM_UNAVAILABLE` / `UPSTREAM_TIMEOUT`: un componente interno no respondió (tope 10 s). | Reintentar, con cuidado en escrituras (abajo). |
| `503` | Un componente del que depende la operación no está disponible (`USERS_UNAVAILABLE`…). **No** significa que el recurso no exista. | Reintentar con espera creciente. |

### Reintentar escrituras sin duplicar

Los `POST` **no son idempotentes**. Si un `POST` falla con `502`/`503`/`504`, **la operación pudo haberse
ejecutado**. Antes de reintentar, consulte el estado:

| Operación que falló | Cómo comprobar |
|---|---|
| Crear comunidad / pedido | `GET /communities` o `GET /communities/{id}/orders` |
| Unirse a un pedido | `GET /orders/{id}/participants` (si ya está, no repita: daría `409`) |
| Iniciar un pago | Vuelva a iniciar: el nuevo deja sin efecto el anterior no completado |
| Enviar solicitud de compra | Repetir `send` **es seguro** |

---

## 8. Cómo integrar el frontend

* **Guarde el token en memoria** (o donde su política de seguridad lo permita) y envíelo en cada
  llamada. Al recibir `401`, lleve a la pantalla de inicio de sesión.
* **Muestre la pantalla inicial con una sola llamada**: `GET /api/v1/me/overview`. Si `degraded`
  contiene `"community"`, muestre el perfil y un aviso de que las comunidades no cargaron.
* **Tras volver de Webpay**, lea `?pago=…&pedido=…`, **limpie la URL** y consulte el estado real de
  la participación; no confíe solo en el parámetro `pago` para decidir lo que la persona debe ver.
* **Cantidades**: envíe números o texto, pero **trate siempre las respuestas como texto** (`"10.000"`).
  Los pesos (`amount_due`…) son enteros: no los divida ni los redondee.
* **Ids de producto**: salen siempre de `GET /catalog`. Un `product_id` inventado da `422` o `404`.
* **Soporte**: registre el `X-Request-ID` de las respuestas con error; es lo primero que se pedirá.

---

## 9. Preguntas frecuentes

**¿Por qué mi `POST /auth/login` con JSON da `422`?**
El inicio de sesión es un formulario (`application/x-www-form-urlencoded`) con `username` (su correo)
y `password`. Es la única operación que no usa JSON.

**¿Cómo me convierto en administrador de la plataforma?**
No se puede desde la API: el registro ignora los campos de privilegio. Lo asigna otro administrador
(`PATCH /users/{id}` con `is_superuser`) o el equipo de operación al instalar el sistema. No confunda
esto con ser `ADMIN` **de una comunidad**, que es otra cosa y se obtiene al crearla.

**Soy administrador pero `/admin/...` responde `403`.**
`ADMIN_REQUIRED`: su cuenta no es administradora **activa**. Pruebe `GET /users/me` y revise
`is_superuser`. Los cambios de privilegio pueden tardar hasta unos 30 s en notarse.

**`/admin/...` responde `501 ADMIN_NOT_CONFIGURED`.**
El despliegue no tiene configurada la administración de proveedores. Es un tema de operación.

**Un `GET` funciona pero un `POST` responde `404` «usuario no existe».**
Su token sigue vigente pero la cuenta fue desactivada: las escrituras lo comprueban. Hay que volver a
iniciar sesión con otra cuenta o pedir que reactiven la suya.

**¿Puedo renovar el token?**
No hay renovación. Al vencer (`401`), inicie sesión de nuevo.

**¿Por qué el catálogo muestra pocos productos?**
Solo muestra lo comprable (producto, proveedor y al menos un lote activos). Los administradores ven
todo con `GET /admin/catalog?include_inactive=true`.

**¿Cómo pruebo pagos sin cobrar dinero?**
En desarrollo el sistema usa el ambiente de integración de Webpay. Las tarjetas de prueba las publica
Transbank en su documentación para desarrolladores.

**Mi frontend no ve las cabeceras de la respuesta (`X-Request-ID`).**
El gateway las expone por CORS (`Access-Control-Expose-Headers`). Si no las ve, su origen no está
autorizado en `CORS_ALLOWED_ORIGINS`.

---

*Esta guía y `openapi.yaml` describen la API pública tal como la sirve el gateway. Si encuentra una
diferencia entre lo documentado y lo que observa, es un error de la documentación o del sistema:
repórtelo con el `X-Request-ID` de la respuesta.*
