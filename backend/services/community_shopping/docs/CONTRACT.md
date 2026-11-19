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

`OrderCreate.items` permite enviar hasta 50 líneas `{product_id, goal_amount, unit}`. `product_id` es una referencia opaca al futuro microservicio Catalog: puede ser un ID ficticio durante desarrollo y no tiene clave foránea. El servicio Orders persiste la referencia, la meta y la unidad; no persiste nombre, marca ni precio del catálogo.

`ParticipantCreate.items` permite enviar `{product_id, quantity}` para uno o más productos del pedido. La API verifica que cada referencia pertenezca al pedido y que la suma de cantidades ACTIVE no supere la meta de esa línea. La respuesta expone esas cantidades en `item_quantities`. Los campos agregados `goal_amount`, `unit` y `quantity` se mantienen para compatibilidad con pedidos anteriores de una sola línea.

El catálogo ficticio visual está en `frontend/src/catalogoDemo.js`; sus precios son referenciales inventados y no se usan en cálculos del backend.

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
