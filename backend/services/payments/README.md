# Payments

Microservicio de pagos de ComUnida (FastAPI + SQLAlchemy 2.0 + PostgreSQL).
Integra **Webpay Plus** (Transbank, pago inmediato) y guarda el historial de
intentos de pago en su propia base de datos. Requiere Python 3.11 o superior.

Antes era el módulo `payments` de `community_shopping`. La ruta y los cuerpos de
`POST /api/v1/payments` no cambiaron, solo el servicio que los atiende.

## Cómo se publica (detrás del gateway)

* El navegador **no** habla con Payments: lo hace el gateway (`POST /api/v1/payments` con JWT y
  `GET /api/v1/payments/return`, público, adonde vuelve Transbank). Payments no publica puertos.
* **Autenticación:** valida localmente el JWT RS256 de Users (`aud = payments-service`); la persona que
  paga es la del token, no un dato del cuerpo. Users debe listar `payments-service` en `JWT_AUDIENCES`.
* El monto lo calcula community_shopping (precio del lote de Suppliers ÷ unidades + envío) y la
  reserva de unidades se hace **al unirse** al pedido; Payments solo lo pide (`prepare`) y informa el
  resultado (`settle`).

## Cómo se relaciona con community_shopping

Payments **no** conoce la base de datos de pedidos (`payments.order_id` y
`participant_id` son UUID sin clave foránea). Habla con community_shopping por su
API interna, con la cabecera `X-Internal-Token: $INTERNAL_API_TOKEN`:

1. `POST /api/v1/payments` → `POST {ORDERS_SERVICE_URL}/internal/v1/orders/{id}/payments/prepare`
   (valida, aparta las unidades y devuelve el monto) → crea la transacción en Transbank.
2. Transbank vuelve a `/api/v1/payments/return` → se confirma el pago →
   `POST .../payments/settle` informa el resultado → redirige al frontend con
   `?pago=aprobado|rechazado|cancelado|expirado|error&pedido=<id>`.

Los errores de community_shopping (403/404/409/422/501) se propagan con su mismo
código; si no responde, `POST /payments` da **503**. Si community_shopping cae
justo **después** de cobrar, el pago queda `CAPTURED` con `settled_at = NULL`, la
persona ve "aprobado" y el informe se **reintenta** cuando vuelva a pasar por
`/payments/return`. Pendiente: un job de conciliación para los `settled_at IS NULL`.

Contrato: [`docs/openapi.yaml`](docs/openapi.yaml) (`tests/test_contract.py` lo hace cumplir).

## Levantar con Docker Compose

```bash
cp .env.example .env
docker compose up --build        # API en http://localhost:8001 (solo este compose; en el compose raíz no publica puerto)
```

Este compose solo levanta payments y su BD; `ORDERS_SERVICE_URL` debe apuntar a
community_shopping. Para ejecutar todo junto (con gateway y bootstrap de secretos) usa el `docker-compose.yml` de `backend/`.

## Configuración

| Variable | Descripción |
|---|---|
| `DATABASE_URL` | PostgreSQL propio de este servicio |
| `INTERNAL_API_TOKEN` | Secreto compartido con community_shopping (el mismo en ambos; lo genera `scripts/bootstrap.sh`) |
| `JWT_PUBLIC_KEY` / `JWT_PUBLIC_KEY_PATH`, `JWT_ISSUER`, `JWT_AUDIENCE` | Validación del JWT de Users (clave pública; audiencia `payments-service`) |
| `ORDERS_SERVICE_URL` / `ORDERS_SERVICE_TIMEOUT` | Dónde está community_shopping (timeout en segundos, 5 por defecto) |
| `PUBLIC_API_URL` | Dirección **pública** adonde Transbank devuelve al navegador: la del **gateway** |
| `FRONTEND_URL` | Adonde se redirige a la persona después de pagar |
| `TRANSBANK_BASE_URL`, `TRANSBANK_COMMERCE_CODE`, `TRANSBANK_API_SECRET` | Por defecto, entorno de integración con credenciales públicas de prueba |

## Probar un pago en el entorno de integración

Tarjeta de crédito aprobada `4051 8856 0044 6623`, rechazada `5186 0595 5959 0568`;
CVV `123`, cualquier vencimiento futuro; en la autenticación RUT `11.111.111-1` y clave `123`.

## Migraciones y pruebas

```bash
alembic upgrade head
pip install -r requirements-dev.txt && pytest
```

Las pruebas usan SQLite en memoria y simulan Transbank y community_shopping.
