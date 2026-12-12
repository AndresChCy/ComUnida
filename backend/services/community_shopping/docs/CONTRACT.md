# Contrato de la API — Community Shopping

| Archivo | Qué define |
|---|---|
| [`openapi.yaml`](openapi.yaml) | La API que **este servicio expone**. Es la fuente de verdad. |
| [`users-service.openapi.yaml`](users-service.openapi.yaml) | Lo que este servicio **exige** del microservicio Users. |

La documentación interactiva del código en ejecución está en
`http://localhost:8000/docs` (Swagger UI) y `/redoc`; el JSON en `/openapi.json`.

## Cómo se hace cumplir

1. Todo cambio de API se **escribe primero** en `openapi.yaml` y después en el código.
2. `tests/test_contract.py` compara el contrato con `app.openapi()` y falla si
   difieren en: operaciones (método + ruta), `operationId`, códigos de estado,
   propiedades y campos obligatorios de cada esquema, y valores de las enumeraciones.
3. Las operaciones con `x-implementation-status: pending` son parte del contrato
   pero aún no existen; el test las admite (presentes o ausentes). Al
   implementarlas, **quita la marca** para que el test las exija. Hoy no queda
   ninguna: todo lo del contrato está implementado.

El test no valida los *cuerpos* de las respuestas contra el esquema, ni las
reglas de negocio (esas las cubren `test_orders.py` y `test_communities.py`).

## Reglas generales

**Versionado.** Todo cuelga de `/api/v1`. Un cambio incompatible exige `/api/v2`.
Son compatibles (no requieren versión nueva): añadir endpoints, añadir campos
opcionales a una petición y añadir campos a una respuesta. Los clientes **deben
ignorar los campos desconocidos**. Son incompatibles: quitar o renombrar campos
o rutas, cambiar un tipo, hacer obligatorio un campo opcional, añadir valores a
una enumeración que los clientes ya manejan, o cambiar el significado de un
código de estado.

**Formatos.**

| Dato | Formato |
|---|---|
| Identificadores | UUID (texto) |
| Fechas | ISO 8601. Las de entrada (`closing_at`) **deben** llevar zona horaria. Las de salida son UTC; si no traen designador de zona (hoy `communities.created_at`), se interpretan como UTC. |
| Cantidades de entrada (`goal_amount`, `quantity`) | Número o texto decimal, > 0, hasta 9 enteros y 3 decimales |
| Referencias de producto (`product_id`) | **UUID de un producto del catálogo de Suppliers** (referencia lógica, sin clave foránea). Se verifica al crear el pedido. Ver «Referencias al catálogo de Suppliers» |
| Cantidades de salida | **Siempre texto con 3 decimales**: `"10.000"`. Nunca como número. |
| Textos | `title` 1–150 caracteres (se recortan espacios), `description` ≤ 2000 |
| Unidades (`unit`) | `UNIT`, `KG`, `G`, `L`, `ML` |

**Errores.** Los de negocio responden `{"detail": "<mensaje>"}`. El mensaje es
informativo: **los clientes deben decidir por el código de estado, no por el texto**.

| Código | Significado |
|---|---|
| 401 | Falta el token, es inválido, expiró, o no fue emitido para este servicio (`aud`). Incluye `WWW-Authenticate: Bearer` |
| 403 | El usuario existe pero no tiene permiso (no es miembro, no es creador/ADMIN) o intenta actuar como otro usuario |
| 404 | El recurso, el usuario o la comunidad no existe (o está inactivo) |
| 409 | Choca con el estado actual: pedido cerrado, participación duplicada, meta superada, transición inválida |
| 422 | Datos inválidos: de esquema (`HTTPValidationError`) o de regla de negocio (`ErrorResponse`) |
| 501 | Integración pendiente: Suppliers sin configurar (`SUPPLIERS_JWT_KEY`). Temporal |
| 503 | Users o Suppliers (de quienes depende la operación) no están disponibles (timeout, red, 5xx, o no se pudo enviar el correo al proveedor). **No** significa que el usuario no exista. Transitorio: reintentar |

**Sin paginación.** Los listados devuelven todo. Se añadirá paginación con
parámetros opcionales (cambio compatible).

**Sin idempotencia.** Repetir un `POST` no es seguro: la duplicidad se detecta
solo donde hay restricción única (participación) y responde 409.

## Productos y pedidos con varias líneas

`OrderCreate.items` permite enviar hasta 50 líneas `{product_id, goal_amount, unit}`.

Cada línea puede indicar `lot_offer_id`: el lote de Suppliers elegido como **meta prefijada**. Con él, `goal_amount` debe ser exactamente lo que trae ese lote (`quantity` × contenido, en la unidad de la línea) y el precio por unidad se calcula con ese lote (aunque no sea el más barato por unidad). Sin él, se mantiene el comportamiento anterior: meta libre y oferta de menor precio por unidad. Errores: lote inexistente para el producto → 404; meta distinta del lote o lote no cobrable en CLP → 422.

`ParticipantCreate.items` permite enviar `{product_id, quantity}` para uno o más productos del pedido. La API verifica que cada referencia pertenezca al pedido y que la suma de cantidades ACTIVE no supere la meta de esa línea. La respuesta expone esas cantidades en `item_quantities`. Los campos agregados `goal_amount`, `unit` y `quantity` se mantienen para compatibilidad con pedidos anteriores de una sola línea.


## Referencias al catálogo de Suppliers

El catálogo (proveedores, productos, lotes y precios) lo administra el microservicio
**Suppliers**, con su propia base de datos. Este servicio no guarda nada de él y no hay
claves foráneas hacia sus tablas: los `product_id` son **referencias lógicas** (el UUID
de un `CatalogProduct`), y las partes asociadas a productos son `Order.items` y
`OrderParticipant.item_quantities` (columnas JSON, sin cambios de esquema).

* **Al crear un pedido con `items`** se consulta a Suppliers por gRPC (`GetProduct`):
  si `product_id` no es un UUID → 422; si el producto no existe o no está disponible
  (producto o proveedor desactivado) → 404; si Suppliers no responde → 503; si la
  integración no está configurada → 501. Las reglas locales (usuario, membresía,
  `closing_at`) se validan **antes**, sin tocar la red.
* **Snapshot.** Se guarda en cada línea `supplier_id` y `product_name` para mostrar y
  agrupar sin consultar a Suppliers en cada lectura. Leer pedidos nunca llama a Suppliers.
  No se guardan precios: son de Suppliers y cambian.
* **Pedidos de una sola meta** (sin `items`) y los anteriores a la integración no
  consultan a Suppliers; sus líneas no traen snapshot (`supplier_id` y `product_name`
  nulos).
* **Unirse a un pedido** no consulta a Suppliers: solo se verifica que el producto
  pertenezca a las líneas del pedido.
* **Modo transitorio.** Con `SUPPLIERS_VALIDATE_PRODUCTS=false`, `product_id` vuelve a ser
  un texto opaco de 1–100 caracteres que no se verifica (para desarrollar sin Suppliers o
  con el catálogo ficticio del frontend). Es un puente de migración, no un modo de
  producción: sin verificación no hay snapshot ni se pueden generar solicitudes de compra.

**Catálogo para el frontend.** El frontend solo habla con este servicio y la API de
Suppliers es privada, así que `GET /catalog` y `GET /catalog/{product_id}` son una
fachada de **solo lectura** que consulta a Suppliers. Los `id` que devuelven son los
que se usan en `items[].product_id`. Solo muestra lo comprable. El catálogo ficticio
`frontend/src/catalogoDemo.js` debe sustituirse por esta fachada; sus ids no son válidos
con la verificación activa.

## Solicitudes de compra

Cuando un pedido está `CLOSED`, quien lo creó (o un admin de la comunidad) puede pedir a
Suppliers que compre lotes de sus productos:

| Operación | Descripción |
|---|---|
| `POST /orders/{id}/purchase-requests` | Crea la solicitud (estado `DRAFT`) |
| `GET /orders/{id}/purchase-requests` | Lista las solicitudes del pedido |
| `POST /orders/{id}/purchase-requests/{request_id}/send` | La envía al proveedor por correo |

* **Referencia lógica en ambos sentidos.** La solicitud lleva `source_order_id` = id del
  pedido; el pedido no guarda nada de la solicitud: se consulta a Suppliers por ese id.
  Suppliers es la fuente de verdad del estado, los precios y el total.
* Cada línea indica `product_id` (del pedido), `lot_offer_id` (un lote vigente de ese
  producto) y `number_of_lots`. **No acepta precios** (422): Suppliers calcula el total
  con los precios vigentes. Una solicitud va a UN proveedor; un pedido con productos de
  varios proveedores genera una solicitud por proveedor (mezclarlos → 422).
* **Sin duplicados:** si ya hay una solicitud vigente (`DRAFT`, `PENDING_SEND`, `SENT`,
  `CONFIRMED` o `FAILED`) de ese pedido al mismo proveedor → 409. `CANCELLED` y `REJECTED`
  liberan el pedido. La comprobación se hace con el pedido bloqueado.
* **Enviar es idempotente:** si ya está `SENT` no se reenvía. `SENT` significa que el correo
  salió, **no** que el proveedor aceptó la compra; la confirmación o el rechazo los registra
  Suppliers. Si el envío falla → 503, la solicitud queda `FAILED` en Suppliers y se reintenta
  repitiendo `send`.
* La solicitud debe pertenecer al pedido de la URL (si no, 404) y el pedido no puede estar
  `CANCELLED` (409).
* El estado (`status`) es texto: `DRAFT`, `PENDING_SEND`, `SENT`, `CONFIRMED`, `REJECTED`,
  `CANCELLED`, `FAILED`. **Los clientes deben tolerar valores nuevos.**
* Importes de salida como texto con 2 decimales (`"8000.00"`), igual que Suppliers.

La integración usa la interfaz gRPC de Suppliers; ver `docs/suppliers-service.md`.

## Autenticación y el servicio Users

Todo `/api/v1` exige `Authorization: Bearer <JWT>` emitido por Users (RS256).

* **Validación local.** Este servicio comprueba firma (clave pública), `iss = users-service`,
  `aud` que incluya `community-service`, `exp` y que `sub` sea UUID, **sin llamar a Users**.
  Rechaza `alg=none`, HS256 y cualquier otro algoritmo. Nunca tiene la clave privada
  (se niega a arrancar si se le entrega).
* **La identidad sale del token.** `created_by`, `acting_user_id` y `user_id` de los cuerpos (incluidos los de las solicitudes de compra)
  están **deprecados y son opcionales**; si se envían deben coincidir con el token (si no,
  `403`). Es un cambio **compatible** (hacer opcional lo que era obligatorio), conforme a las
  reglas de versionado de este documento. Cada usuario solo puede retirarse a sí mismo
  (`DELETE /orders/{id}/participants/{user_id}`) y consultar sus propias comunidades
  (`GET /users/{user_id}/communities`).
* **Un JWT sigue válido tras desactivar al usuario** (no se revocan; vida de 30 min). Por eso
  las operaciones que escriben vuelven a preguntar a Users si el usuario (y quien invita)
  sigue activo: un usuario desactivado recibe `404 User not found` aunque su token no haya
  expirado. Las lecturas no consultan a Users y siguen funcionando con un JWT válido aunque
  Users esté caído.
* **Llamadas a Users con credenciales de máquina** (OAuth2 client credentials, scope mínimo,
  token de vida corta renovado automáticamente). Detalle y reglas en
  [`users-service.openapi.yaml`](users-service.openapi.yaml).
* **Si Users falla** → `503`, nunca "usuario inexistente". Solo un `404` con
  `{"detail": "USER_NOT_FOUND"}` significa que no existe.
* **Modo demostración** (`DEMO_USERS=true`, solo desarrollo): sin JWT, la identidad la declara
  el cliente en el cuerpo y Users se sustituye por un directorio ficticio. El servicio **se
  niega a arrancar** con `ENVIRONMENT=production`.

## Supresión de datos personales (Ley 21.719)

Este servicio no guarda nombre, correo ni RUT, solo el UUID del usuario como referencia a
Users. Cuando Users suprime a un usuario, el proceso `privacy-sync` consume su feed y
**desvincula** al usuario aquí (idempotente, con registro de auditoría sin el id del usuario):

| Dato | Qué se hace |
|---|---|
| Membresías (`community_members`) | Se eliminan |
| `communities.created_by` | Pasa a `NULL` |
| `orders.created_by` | Pasa al id nulo `00000000-0000-0000-0000-000000000000` |
| Participaciones en pedidos **abiertos** | Se retiran (`WITHDRAWN`, su cantidad vuelve a estar disponible) y se anonimizan |
| Participaciones en pedidos **cerrados** | Se conservan anonimizadas (otros participantes dependen de ellas) |

Decisiones de negocio abiertas: una comunidad puede quedar **sin ADMIN** si el suprimido era
el único (no se reasigna automáticamente), y se conserva el historial anonimizado de pedidos
cerrados. Valide ambas con su asesor legal y con negocio.

## Reglas de negocio que el contrato garantiza

1. Un pedido solo lo crea un miembro activo de su comunidad.
2. Solo los miembros de la comunidad participan en sus pedidos.
3. Un usuario tiene **una sola** participación por pedido (restricción única en BD).
4. No se participa ni se retira en un pedido cerrado: estado distinto de `OPEN`
   o `closing_at` vencida. El estado no cambia solo al vencer la fecha; la
   fecha se evalúa en cada operación.
5. **Meta:** en pedidos legados, la suma de `quantity` de los participantes `ACTIVE` nunca supera `goal_amount`. En pedidos con líneas, la suma de `item_quantities.quantity` por `product_id` nunca supera la meta de esa línea. Se puede igualar. Los `WITHDRAWN` no cuentan. La comprobación se hace con el pedido bloqueado, así que es segura ante peticiones simultáneas.
   **Cierre automático:** un pedido `OPEN` pasa solo a `CLOSED` cuando la meta de **cada** línea está completa y **todas** las participaciones que ocupan unidades están pagadas (`CAPTURED`). Se evalúa al registrar un pago aprobado. Con la meta llena nadie más puede sumarse, pero el pedido sigue `OPEN` mientras quede un pago pendiente; quien aún no pagó puede retirarse (y entonces la meta deja de estar completa).
6. Transiciones de estado: `OPEN → CLOSED | CANCELLED`, `CLOSED → COMPLETED | CANCELLED`;
   `COMPLETED` y `CANCELLED` son finales. Las cambia el creador del pedido o un
   ADMIN de la comunidad.
7. Retirarse conserva el registro (`WITHDRAWN`). Quien vuelve a participar
   reutiliza su fila (mismo `id`, estado `ACTIVE`, nueva cantidad).
8. Los ids de usuario son referencias lógicas al servicio Users: aquí no hay
   claves foráneas hacia usuarios.
9. Al crear una comunidad, su creador queda como miembro `ACTIVE` con rol
   `ADMIN`, en la misma transacción (o se guardan ambas cosas, o ninguna).
10. Solo un `ADMIN` activo de la comunidad incorpora miembros. Un usuario tiene
    **una sola** membresía por comunidad, en cualquier estado (restricción
    única en BD). Solo las membresías `ACTIVE` cuentan como pertenencia y dan
    permisos.
11. Las comunidades inactivas se tratan como inexistentes (404) y no aparecen
    en listados.

## Pendientes y decisiones abiertas

* **Cliente `UsersClient` sin caché.** Cada escritura consulta a Users (2 s de timeout). Si la
  carga lo exige, añadir una caché de estados con TTL corto (el costo: una desactivación tarda
  ese TTL en notarse).
* **Frontend.** Debe enviar `Authorization: Bearer` (login en Users) y dejar de enviar los
  campos deprecados.
* **Gestión de membresías.** Aún no hay endpoints para cambiar el rol, retirar
  a un miembro (`REMOVED`) ni aprobar solicitudes (`PENDING`); esos estados
  existen en el modelo pero hoy solo se crea `ACTIVE`.
* **Zonas horarias.** `communities.created_at` se emite sin designador (UTC);
  `updated_at` y las fechas de `orders` sí llevan zona.
* **Paginación y filtros** en los listados.
