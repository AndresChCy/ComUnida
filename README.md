
# ComUnida — compras colaborativas para comunidades

ComUnida es una plataforma web para que los residentes de una comunidad (edificio, condominio, junta de vecinos, comunidad universitaria) reúnan su demanda y compren bienes de consumo frecuente en formatos de mayor volumen. Una persona publica una compra con producto, precio y meta de unidades; los vecinos reservan unidades y pagan; y cuando se completa la meta se coordina el pedido con el proveedor.

La plataforma no mantiene inventario propio. Coordina la compra entre la comunidad y el proveedor.

> **Estado del proyecto: entorno de desarrollo.** Los pagos usan el entorno de integración de Transbank (no se cobra dinero real) y la comunicación es solo por HTTP. Ver [Limitaciones conocidas](#limitaciones-conocidas) antes de pensar en producción.

## Arquitectura

Un frontend web, un API Gateway y cuatro microservicios de negocio. Cada microservicio tiene su propia base de datos PostgreSQL y ninguno accede a la de otro. Solo el gateway publica un puerto del backend.

| Componente                   | Carpeta                                                                       | Responsabilidad                                                                                                      |
| ---------------------------- | ----------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| **Frontend**           | [`frontend`](frontend)                                                       | Interfaz web (React 19, Vite 8, Tailwind 4). Habla únicamente con el gateway                                        |
| **API Gateway**        | [`backend/services/gateway`](backend/services/gateway)                       | Única entrada pública. Valida el JWT, enruta, compone respuestas y protege la administración de Suppliers         |
| **Users**              | [`backend/services/users`](backend/services/users)                           | Registro, login, JWT (RS256), datos personales, roles globales y supresión de datos (Ley 21.719). Usa FastAPI Users |
| **Community Shopping** | [`backend/services/community_shopping`](backend/services/community_shopping) | Comunidades, miembros, pedidos y participaciones. Expone el catálogo (solo lectura) y las solicitudes de compra     |
| **Suppliers**          | [`backend/services/suppliers`](backend/services/suppliers)                   | Proveedores, catálogo con lotes y precios, y solicitudes de compra enviadas por correo                              |
| **Payments**           | [`backend/services/payments`](backend/services/payments)                     | Pagos con Webpay Plus (Transbank, pago inmediato) y su historial                                                     |

Detalle de rutas, credenciales entre servicios y flujo de pagos: [`backend/README.md`](backend/README.md).

### Cómo se hablan los servicios

- **Frontend → Gateway:** HTTP con JWT. El token se valida en el gateway y de nuevo en cada servicio.
- **Community → Users:** REST con credenciales de máquina, para saber si un usuario sigue activo antes de escribir.
- **Community → Suppliers:** gRPC con un JWT de 60 segundos, para verificar productos y gestionar solicitudes de compra. El frontend no llama a Suppliers: lee el catálogo a través de Community.
- **Payments ↔ Community:** REST interno con `X-Internal-Token`. Esta API nunca sale por el gateway.
- **Users → Community (supresión de datos):** el contenedor `community-privacy-sync` consume un feed de supresiones.

## Contenedores y puertos

`compose.yaml` (raíz) levanta el frontend y el backend completo, que se define en `backend/docker-compose.yml` y se incluye desde allí.

| Contenedor                                                              | Función                                                         | Acceso local                                                                          |
| ----------------------------------------------------------------------- | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| `frontend`                                                            | React + Vite                                                     | http://localhost:5173                                                                 |
| `gateway`                                                             | API Gateway (único puerto público del backend)                 | http://localhost:8000 · Swagger: `/docs` · Estado: `/health`, `/health/ready` |
| `users-service` · `community-api` · `suppliers` · `payments` | Microservicios                                                   | solo red interna                                                                      |
| `users-db` · `community-db` · `suppliers-db` · `payments-db` | Una PostgreSQL por servicio                                      | solo red interna                                                                      |
| `users-migrate`                                                       | Aplica las migraciones de Users y termina                        | —                                                                                    |
| `community-privacy-sync`                                              | Aplica en Community las supresiones de datos ejecutadas en Users | solo red interna                                                                      |
| `mailpit`                                                             | Captura los correos a proveedores (solo desarrollo)              | http://localhost:8025                                                                 |

## Requisitos

- Docker Desktop o Docker Engine con Docker Compose **v2.20 o superior** (necesario para `include`).
- `openssl` y `bash` para el paso de preparación (en Windows: Git Bash o WSL).
- No hace falta instalar Node, Python ni PostgreSQL en el equipo.

## Levantar el entorno

**Primera vez.** Genera `backend/.env`, `backend/secrets/` (claves RSA y credenciales de servicio) y los secretos compartidos:

```bash
cd backend
cp .env.example .env        # ajuste las contraseñas si quiere
./scripts/bootstrap.sh
cd ..
```

**Siempre**, desde la raíz del repositorio:

```bash
docker compose up --build
```

Sin el paso de preparación, `docker compose up` falla con «secret file not found» o «defina ... en .env». Es lo esperado.

Opcional, catálogo de demostración de Suppliers:

```bash
docker compose exec suppliers python scripts/seed_demo.py
```

Opcional, primer administrador y oficial de protección de datos (las instrucciones también se imprimen al final de `bootstrap.sh`):

```bash
docker compose run --rm -e USERS_SERVICE_ADMIN_PASSWORD='<contraseña-larga>' users-service \
  python -m app.cli create-superuser --email admin@empresa.cl --rut <RUT> --first-name Ana --last-name Pérez
docker compose run --rm users-service \
  python -m app.cli grant-role --email admin@empresa.cl --role data-protection-officer
```

Abre:

- Frontend: http://localhost:5173
- Gateway (Swagger): http://localhost:8000/docs
- Estado de los servicios: http://localhost:8000/health/ready
- Correos a proveedores: http://localhost:8025

Para ver logs: `docker compose logs -f gateway frontend`. Para detener: `docker compose down`. Para borrar también las bases de datos: `docker compose down -v` (después hay que volver a ejecutar `bootstrap.sh`, porque las credenciales de servicio viven en la base de Users).

> Si modifica `compose.yaml`, `backend/docker-compose.yml`, código del backend o dependencias del frontend, use `docker compose up --build`. Si solo modifica código del frontend, el volumen de desarrollo lo refleja y Vite recarga solo.

### Solo el frontend, sin backend

```bash
cd frontend
npm install
npm run mock
```

`npm run mock` levanta un gateway simulado. Cuentas de ejemplo: `ana@example.cl` / `una-clave-larga-123` (administra una comunidad) y `luis@example.cl` / `otra-clave-larga-123`. Más detalle en [`frontend/README.md`](frontend/README.md).

## Cómo funciona una compra

1. **Comunidad.** Una persona crea una comunidad y queda como administradora. Los miembros los agrega un administrador usando el ID de usuario (menú del avatar → copiar ID). No hay unirse por cuenta propia ni invitaciones.
2. **Publicación.** Cualquier miembro puede publicar una compra eligiendo un producto del catálogo y uno de sus lotes. La meta es exactamente el contenido de ese lote. La fecha límite (`closing_at`) es obligatoria y puede estar hasta 7 días en el futuro.
3. **Precio.** El servidor calcula y guarda el precio por unidad al crear el pedido:

   ```
   envío            = ceil(precio del lote × tasa de envío)        (SHIPPING_RATE_BPS, 1000 = 10 %)
   precio por unidad = ceil((precio del lote + envío) ÷ contenido del lote)
   ```

   Cada persona paga unidades × precio por unidad, en pesos chilenos enteros. Si Suppliers cambia sus precios después, los pedidos ya creados no se alteran. El envío es una estimación de ejemplo, no un costo real.
4. **Participación.** Un miembro indica cuántas unidades quiere. El sistema no acepta más de las que faltan: el cupo cuenta unidades pagadas más reservadas vigentes. No hay un máximo por persona.
5. **Reserva.** Las unidades quedan reservadas por `RESERVATION_MINUTES` desde que la persona se suma (0 = sin vencimiento, que es el valor por defecto). Al iniciar un pago se apartan además `PAYMENT_HOLD_MINUTES` (10 por defecto).
6. **Pago.** Se paga con Webpay Plus. Un pago aprobado que cubre el total marca la participación como `CAPTURED`. Una participación pagada no se puede retirar.
7. **Cierre.** El pedido pasa de `OPEN` a `CLOSED` automáticamente cuando cada producto alcanza su meta exacta y todas las participaciones vigentes están pagadas.
8. **Pedido al proveedor.** Con el pedido `CLOSED`, el creador o un administrador de la comunidad crea una solicitud de compra por proveedor y la envía por correo (`POST /orders/{id}/purchase-requests` y `.../send`). Hoy esta operación se hace por API, sin pantalla en el frontend. En desarrollo el correo lo captura Mailpit. Que el correo salga no implica que el proveedor acepte.

### La fecha límite y el estado `OPEN`

El estado guardado de un pedido no cambia por sí solo cuando vence su fecha límite. Un pedido vencido sin completar sigue figurando como `OPEN`, pero el backend lo trata como cerrado: rechaza sumarse, iniciar un pago y retirarse (`Order is closed`). Esa regla vive en el servicio de pedidos y se evalúa en cada operación.

Consecuencias que conviene tener presentes:

- El estado `OPEN` junto con una fecha pasada significa "vencido". El frontend muestra la fecha de cierre, pero no marca el pedido como vencido.
- Un administrador puede cerrar o cancelar a mano un pedido (`OPEN → CLOSED` o `OPEN → CANCELLED`). Cerrarlo a mano permite crear solicitudes de compra aunque la meta no esté completa.
- Un pago que Transbank devuelve después de la fecha límite, pero que se inició antes, igualmente se registra.

### Estados de una participación

En uso: pago `PENDING` (reservada, sin pagar) y `CAPTURED` (pagada); participación `ACTIVE` y `WITHDRAWN`. Una reserva que vence deja de ocupar cupo por su fecha, sin cambiar de estado. Un pago rechazado o cancelado deja a la persona con su reserva hasta que venza, y puede reintentar.

Los estados `AUTHORIZED`, `RELEASED`, `EXPIRED` y `FAILED` de la participación existen en el modelo pero hoy ninguna operación los asigna.

### Meta no alcanzada: comportamiento definido, no implementado

Si una compra vence sin alcanzar su meta, el comportamiento previsto es **devolver el dinero a quienes ya pagaron y avisarles**. Esto **no está codificado**: no hay devolución de pagos, ni cancelación automática al vencer la fecha, ni aviso a los participantes. No se implementó porque no se disponía de tarjetas de prueba que permitieran validar una devolución en el entorno de Transbank. Los estados `AUTHORIZED` y `RELEASED` quedaron reservados para un futuro flujo de captura diferida.

## Hacer una compra de prueba (Webpay)

Los pagos usan el entorno de integración de Transbank (Webpay Plus, pago inmediato) con sus credenciales públicas de prueba. No hay que configurar nada ni se cobra dinero real.

1. Abra un pedido, elija cuántas unidades quiere y pulse **Sumar mi pedido**. Luego pulse **Pagar con Webpay**.
2. En Webpay use la tarjeta `4051 8856 0044 6623`, CVV `123` y cualquier vencimiento futuro. En la autenticación use RUT `11.111.111-1` y clave `123`.
3. Al terminar vuelve al pedido con el resultado (aprobado, rechazado, cancelado, expirado o error).
4. Si el pago fue rechazado o cancelado, las unidades siguen apartadas hasta que se cumpla el plazo y puede reintentar.

## Flujo de prueba sugerido

1. Cree una cuenta e inicie sesión.
2. Cree una comunidad.
3. Cargue el catálogo de demostración (`seed_demo.py`) y publique una compra eligiendo un producto, un lote y una fecha de cierre.
4. Cree una segunda cuenta, copie su ID de usuario y agréguela desde la pestaña **Miembros** de la comunidad.
5. Con la segunda cuenta, súmese al pedido y pague con Webpay.
6. Complete las unidades que faltan con otras participaciones hasta que el pedido pase a `CLOSED`.
7. Con la cuenta administradora, cree y envíe la solicitud de compra por API y revise el correo en Mailpit.

## Catálogo y proveedores

El catálogo vive en **Suppliers** (proveedores, productos y lotes con precio). Community no guarda productos: en cada pedido guarda el identificador del producto, el proveedor, el nombre, el lote elegido y el precio por unidad calculado. El frontend lee el catálogo con `GET /catalog`, que Community resuelve consultando a Suppliers por gRPC.

La administración de proveedores, productos y ofertas está bajo `/api/v1/admin/**` en el gateway y exige ser superusuario. Hoy no tiene pantallas: se usa por API. `seed_demo.py` carga un catálogo de demostración. Los precios son de ejemplo, pero el backend sí los usa para calcular lo que paga cada persona.

No existen acuerdos comerciales con proveedores: su disposición a participar es un supuesto del proyecto.

## Usuarios, roles y datos personales

- La identidad sale del login (`POST /auth/login`) y del JWT. Los tokens se firman con RS256 y no se renuevan: al vencer hay que iniciar sesión otra vez.
- **Roles globales** (Users): superusuario y `data-protection-officer`.
- **Roles de comunidad** (Community): `ADMIN` y `MEMBER`. El creador de una comunidad queda como `ADMIN`.
- Users es el único servicio que guarda datos personales (correo, RUT, nombre, apellido y teléfono). Los demás servicios usan el identificador del usuario. La excepción a vigilar es Suppliers, que guarda el correo de contacto y la dirección de entrega de cada solicitud de compra.
- **Supresión de datos (Ley 21.719):** Users gestiona las solicitudes de supresión, con acuse, prórroga y decisión, y publica un feed que Community consume para desvincular al usuario.

## Variables de entorno

Se definen en `backend/.env` (copiar de `backend/.env.example`). `.env` y `secrets/` no se versionan.

| Variable                                                                       | Para qué                                                                                                |
| ------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------- |
| `ENVIRONMENT`                                                                | `development` o `production`. En producción los secretos deben ser reales y CORS no puede ser `*` |
| `*_DB_PASSWORD`                                                              | Contraseña de cada base de datos (Users, Community, Suppliers, Payments)                                |
| `RESET_PASSWORD_TOKEN_SECRET`, `VERIFICATION_TOKEN_SECRET`, `JWT_KEY_ID` | Tokens de Users y clave JWT                                                                              |
| `CORS_ALLOWED_ORIGINS`                                                       | Orígenes permitidos del frontend                                                                        |
| `SUPPLIERS_JWT_KEY`, `INTERNAL_API_TOKEN`                                  | Secretos compartidos. Los genera `bootstrap.sh`                                                        |
| `MAIL_FROM`                                                                  | Remitente de las solicitudes de compra                                                                   |
| `PUBLIC_API_URL`, `FRONTEND_URL`                                           | A dónde devuelve Transbank al navegador (el gateway) y a dónde se redirige al terminar                 |
| `SHIPPING_RATE_BPS`                                                          | Envío estimado en puntos base (1000 = 10 %)                                                             |
| `RESERVATION_MINUTES`, `PAYMENT_HOLD_MINUTES`                              | Minutos de reserva al sumarse (0 = sin vencimiento) y al iniciar un pago                                 |
| `TRANSBANK_BASE_URL`, `TRANSBANK_COMMERCE_CODE`, `TRANSBANK_API_SECRET`  | Por defecto, el entorno de integración con credenciales públicas de prueba                             |

Variable del frontend: `VITE_API_BASE_URL` (por defecto `http://localhost:8000/api/v1`).

## Pruebas

Cada servicio se prueba por separado, con SQLite en memoria (no necesita base de datos externa).

```bash
# Community Shopping, Payments, Suppliers y Gateway
cd backend/services/<servicio>
pip install -r requirements-dev.txt
python -m pytest -q

# Users (requiere Python 3.12 o superior; la suite tarda unos minutos)
cd backend/services/users
pip install -e ".[dev]"
python -m pytest -q
```

Con la variable `TEST_DATABASE_URL` apuntando a PostgreSQL, las pruebas de Community se ejecutan contra esa base.

**Integración continua** (`.github/workflows/ci.yml`): corre en cada Pull Request hacia `main` y en cada push a `main`, **solo para Community Shopping**: sintaxis y Ruff, pruebas en Python 3.11 y 3.12 con cobertura mínima del 95 % del módulo `communities`, migraciones (subir, bajar y volver a subir) y pruebas sobre PostgreSQL 16, y construcción de la imagen Docker. Los demás servicios y el frontend no tienen CI.

El frontend no tiene pruebas automatizadas. Se valida con `npm run lint` y `npm run build`.

## Limitaciones conocidas

- **Pagos solo en desarrollo.** La integración con Transbank usa su entorno de integración. No está certificada para producción y el sistema no procesa pagos reales.
- **Sin devolución de pagos.** Ver [Meta no alcanzada](#meta-no-alcanzada-comportamiento-definido-no-implementado).
- **Sin cifrado en tránsito.** Toda la comunicación es por HTTP. En producción el gateway debe ir detrás de un proxy HTTPS.
- **Sin gestión de la entrega ni avisos a participantes.** El estado `COMPLETED` se marca a mano y no se envían notificaciones a los participantes. El único correo que sale es el de la solicitud de compra al proveedor. Users solo registra el evento de verificación de correo, no lo envía.
- **Sin pantallas** para solicitudes de compra, administración de proveedores y catálogo, ni para recuperar contraseña.
- **Meta fija.** No hay máximo de unidades por persona. El único límite es lo que falta para la meta.
- **Secreto compartido con Suppliers.** Con HS256 compartido, quien tenga `SUPPLIERS_JWT_KEY` puede acuñar tokens con cualquier permiso. Ver `backend/services/suppliers/README.md` para usar una clave por servicio o RS256.
- **Limitador de intentos de login en memoria y por proceso.** Con varias réplicas hay que complementarlo en el gateway o con Redis.
- **Sin acuerdos con proveedores.** Su participación es un supuesto.
- **Docker Compose** no se había ejecutado de extremo a extremo al preparar el backend (ver `backend/README.md`). Pruebe `docker compose up --build` antes de depender de él.

## Estructura del repositorio

```
.
├── compose.yaml                  # frontend + backend completo
├── .github/workflows/ci.yml      # CI de community_shopping
├── frontend/                     # React + Vite
│   ├── src/pantallas/            # Auth, Descubrir, Crear comunidad, Comunidad, Orden, Compra
│   └── mock/gateway.mjs          # gateway simulado (npm run mock)
└── backend/
    ├── docker-compose.yml        # gateway + 4 servicios + bases de datos + Mailpit
    ├── scripts/bootstrap.sh      # preparación de la primera vez
    ├── shared/sync_security.py   # copia sincronizada del validador JWT
    └── services/
        ├── gateway/
        ├── users/
        ├── community_shopping/
        ├── suppliers/
        └── payments/
```

## Documentación adicional

- [`backend/README.md`](backend/README.md): arquitectura del backend, rutas del gateway, credenciales entre servicios y flujo de pagos.
- [`backend/services/gateway/docs/GUIA.md`](backend/services/gateway/docs/GUIA.md) y [`openapi.yaml`](backend/services/gateway/docs/openapi.yaml): guía y referencia de la API pública.
- [`backend/services/payments/docs/MIGRATION.md`](backend/services/payments/docs/MIGRATION.md): despliegue de Payments.
- README de cada servicio y [`frontend/README.md`](frontend/README.md).
