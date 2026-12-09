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
| Referencias de producto (`product_id`) | Texto opaco de 1–100 caracteres; Orders no consulta ni valida Catalog |
| Cantidades de salida | **Siempre texto con 3 decimales**: `"10.000"`. Nunca como número. |
| Textos | `title` 1–150 caracteres (se recortan espacios), `description` ≤ 2000 |
| Unidades (`unit`) | `UNIT`, `KG`, `G`, `L`, `ML` |

**Errores.** Los de negocio responden `{"detail": "<mensaje>"}`. El mensaje es
informativo: **los clientes deben decidir por el código de estado, no por el texto**.

| Código | Significado |
|---|---|
| 403 | El usuario existe pero no tiene permiso (no es miembro, no es creador/ADMIN) |
| 404 | El recurso, el usuario o la comunidad no existe (o está inactivo) |
| 409 | Choca con el estado actual: pedido cerrado, participación duplicada, meta superada, transición inválida |
| 422 | Datos inválidos: de esquema (`HTTPValidationError`) o de regla de negocio (`ErrorResponse`) |
| 501 | Integración con Users pendiente (la operación necesita validar usuarios). Temporal |

**Sin paginación.** Los listados devuelven todo. Se añadirá paginación con
parámetros opcionales (cambio compatible).

**Sin idempotencia.** Repetir un `POST` no es seguro: la duplicidad se detecta
solo donde hay restricción única (participación) y responde 409.

## Productos y pedidos con varias líneas

`OrderCreate.items` permite hasta 50 líneas `{product_id, lots}`. `product_id` referencia a la tabla `products` del módulo catalog (el cliente nunca envía precios: el servidor los lee del catálogo). Al crear el pedido se guarda una copia (snapshot) del nombre, unidades por lote, precio del lote, envío y precio por unidad en `orders.items`, así un cambio posterior del catálogo no altera pedidos existentes. El formato anterior `{product_id, goal_amount, unit}` sigue aceptándose sin precios.

`ParticipantCreate.items` permite enviar `{product_id, quantity}` para uno o más productos del pedido. La API verifica que cada referencia pertenezca al pedido y que la suma de cantidades ACTIVE no supere la meta de esa línea. La respuesta expone esas cantidades en `item_quantities`. Los campos agregados `goal_amount`, `unit` y `quantity` se mantienen para compatibilidad con pedidos anteriores de una sola línea.

El frontend lee el catálogo real con `GET /products` (hook `useCatalogo`) y muestra el costo en vivo con `POST /orders/quote`. `frontend/src/catalogoDemo.js` ya no se usa.

## Catálogo, precios y monto a pagar

**Catálogo.** El módulo `catalog` guarda cada producto en `products` con lo que interesa a quien compra: nombre, marca, descripción, categoría, presentación ("Bolsa de 1 kg"), origen, código de barras, duración, almacenamiento y el **contenido de cada unidad** (`content_amount` entero en `G` o `ML`; 1 kg = 1000 G, 1 L = 1000 ML). El precio no está en el producto sino en sus **lotes** (`product_lots`: `units` y `price` en pesos enteros). Un producto puede tener varios lotes (por ejemplo de 30 y 40 unidades); hoy cada uno tiene uno. `GET /products` (filtros `category` y `q`) y `GET /products/{id}` devuelven el producto con sus lotes, el precio de referencia por unidad sin envío y el contenido total de cada lote. Para ampliar el catálogo se añaden filas a `app/modules/catalog/seed.py` (con `SEED_CATALOG=true` se agregan al arrancar los productos que faltan, sin tocar los existentes). Orders no accede a las tablas del catálogo: pasa por `catalog/public.py`.

**El precio lo pone el servidor.** Una línea de pedido se crea con `product_id`, `lots` y, si el producto tiene varios lotes, `lot_id` (con un solo lote no hace falta; sin `lot_id` y con varios lotes es un 422, y un `lot_id` inexistente un 404). La unidad, las unidades por lote y el precio salen del catálogo. El cliente no envía precios (`goal_amount`/`unit` junto con `lots` es un 422). Las líneas sin `lots` (`goal_amount` + `unit`) son el formato legado, sin precio; un pedido no mezcla líneas con y sin precio.

**Cotización.** `POST /orders/quote` recibe `{items: [{product_id, lot_id?, lots}]}` y devuelve el desglose y el total sin crear nada. Usa el mismo cálculo que `create_order`, así que el costo que se muestra antes de publicar es el que se guarda.

**Cálculo** (`app/modules/orders/pricing.py`, montos en pesos enteros):

```
subtotal        = lotes × precio del lote
envío           = ceil(subtotal × tasa)        # estimación de ejemplo (SHIPPING_RATE_BPS, 1000 = 10 %)
unidades        = lotes × unidades por lote    # es la meta de la línea
precio unitario = ceil((subtotal + envío) / unidades)
monto a pagar   = Σ unidades elegidas × precio unitario de su línea
```

Ejemplo: 2 lotes de 30 unidades a $90.000 → subtotal $180.000, envío $18.000, 60 unidades, **$3.300 por unidad**; quien toma 5 unidades paga $16.500.

El precio unitario, el nombre y los datos del lote se guardan al crear el pedido (instantánea en `orders.items`), así que un cambio posterior del catálogo o de la tasa no altera pedidos existentes. En líneas con precio las cantidades son enteras.

**Duración.** Un pedido con precio dura como máximo `ORDER_DURATION_DAYS` (7 por defecto): si no se indica `closing_at` se usa ese plazo, y uno más lejano es un 422. Debe ser igual o menor a la vigencia de la autorización del pago; confirmar el valor real con Transbank.

## Pagos (Webpay Plus, pago inmediato)

`ParticipantResponse.payment_status` (`PENDING`, `AUTHORIZED`, `CAPTURED`, `RELEASED`, `EXPIRED`, `FAILED`) acompaña a `status` (`ACTIVE` / `WITHDRAWN`). El pago es **inmediato**: se cobra al pagar y pasa a `CAPTURED`. `AUTHORIZED` y `RELEASED` son de la captura diferida y hoy no se usan.

**Flujo.** `POST /payments` (`start_payment`) crea la transacción en el entorno de integración de Transbank y devuelve `url` y `token`; el navegador envía `token_ws` a esa `url` por POST y la persona paga allí. Transbank devuelve al navegador a `GET|POST /api/v1/payments/return` (ruta fuera del contrato JSON: confirma el pago y redirige al frontend con `?pago=aprobado|rechazado|cancelado|expirado|error&pedido=<id>`). El retorno es idempotente.

**Qué se cobra.** Lo que falta pagar: `amount_due` + `pending_amount` − `amount_paid`. Quien aún no pagó paga el total de sus unidades. Quien ya pagó y suma unidades (`PATCH` de la participación) deja esas unidades **apartadas** en `pending_items` y paga solo la diferencia en un segundo pago; las unidades no se incorporan hasta que ese pago se apruebe. Si falla, se cancela o vence, se liberan.

**Reserva.** Ocupan unidades las participaciones `ACTIVE` con pago `AUTHORIZED`/`CAPTURED` (no vencen), las `PENDING` cuya reserva (`reserved_until`) sigue vigente y las unidades extra apartadas vigentes. Al iniciar un pago se apartan por `PAYMENT_HOLD_MINUTES` (10 por defecto); `RESERVATION_MINUTES` rige desde que la persona se une (en Docker Compose, 10). Una reserva vencida libera las unidades y la persona puede volver a participar. Una participación pagada no puede retirarse (409).

**Concurrencia.** Unirse, sumar unidades, iniciar un pago y registrar su resultado bloquean la fila del pedido (`SELECT ... FOR UPDATE`): si otra persona lo está modificando, la solicitud espera su turno y después recalcula lo que queda.

**Pedido vencido.** Con pago inmediato no hay liberación ni reembolso automáticos: si el pedido vence sin completarse solo se muestra su estado. Las unidades pagadas siguen siendo de quien las pagó hasta que se cancele la compra.

**Entorno.** Por defecto usa el entorno de integración de Transbank (`TRANSBANK_BASE_URL`, `TRANSBANK_COMMERCE_CODE`, `TRANSBANK_API_SECRET`, con las credenciales públicas de prueba), `PUBLIC_API_URL` (adonde Transbank devuelve al navegador) y `FRONTEND_URL` (adonde se lo redirige). Si Transbank no responde, `POST /payments` da 502.

## Reglas de negocio que el contrato garantiza

1. Un pedido solo lo crea un miembro activo de su comunidad.
2. Solo los miembros de la comunidad participan en sus pedidos.
3. Un usuario tiene **una sola** participación por pedido (restricción única en BD).
4. No se participa ni se retira en un pedido cerrado: estado distinto de `OPEN`
   o `closing_at` vencida. El estado no cambia solo al vencer la fecha; la
   fecha se evalúa en cada operación.
5. **Meta:** en pedidos legados, la suma de `quantity` de los participantes `ACTIVE` nunca supera `goal_amount`. En pedidos con líneas, la suma de `item_quantities.quantity` por `product_id` nunca supera la meta de esa línea. Se puede igualar. Los `WITHDRAWN` no cuentan. La comprobación se hace con el pedido bloqueado, así que es segura ante peticiones simultáneas.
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

* **Autenticación.** Hoy `created_by`, `user_id` y `acting_user_id` los envía el
  cliente sin verificar: cualquiera puede actuar como cualquiera. Debe
  resolverse antes de exponer la API; al pasar a un token, estos campos
  desaparecerán del cuerpo (cambio incompatible → `/api/v2`, o tratarlos como
  opcionales y deprecados).
* **Integración con Users.** `RemoteUsersClient` no está implementado, así que
  `create_community`, `add_member`, `list_user_communities`, `create_order`,
  `join_order` y `change_order_status` responden 501 con la composición real
  (con Users simulado, como en los tests, funcionan). Falta decidir cómo se
  responde si Users no está disponible (propuesta: 503).
* **Gestión de membresías.** Aún no hay endpoints para cambiar el rol, retirar
  a un miembro (`REMOVED`) ni aprobar solicitudes (`PENDING`); esos estados
  existen en el modelo pero hoy solo se crea `ACTIVE`.
* **Zonas horarias.** `communities.created_at` se emite sin designador (UTC);
  `updated_at` y las fechas de `orders` sí llevan zona.
* **Paginación y filtros** en los listados.
