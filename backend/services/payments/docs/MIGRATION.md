# Integración de pagos en el backend final: guía de despliegue y migración

Los pagos eran un módulo de `community_shopping` (versión antigua), luego un microservicio
separado, y ahora este servicio forma parte del backend final detrás del gateway.

## Qué cambió respecto de la versión separada
* **Acceso:** el frontend sigue llamando a `POST /api/v1/payments`, pero ahora **por el gateway**
  (puerto público 8000). Payments no publica puertos en el compose raíz.
* **Autenticación:** JWT de Users validado localmente (`aud = payments-service`). La persona que paga
  sale del token. `JWT_AUDIENCES` de Users debe incluir `payments-service` (el compose raíz ya lo hace).
* **Retorno de Transbank:** `PUBLIC_API_URL` es la URL del **gateway**; `GET /api/v1/payments/return`
  es pública y pasa por él. Si el comercio tiene registrada una URL de retorno, debe apuntar ahí.
* **Monto y reserva (community_shopping):** el monto sale del precio del lote de Suppliers
  (precio ÷ unidades + envío `SHIPPING_RATE_BPS`) y las unidades se reservan **al unirse** al pedido
  (`PAYMENT_HOLD_MINUTES`). Migración nueva `0005_participant_payments` en community_shopping.
* **Secretos:** `INTERNAL_API_TOKEN` (mismo valor en community y payments) lo genera
  `scripts/bootstrap.sh` en `.env`. La API interna `/internal/v1` nunca sale por el gateway.

## Orden de despliegue
1. `./scripts/bootstrap.sh` (genera `INTERNAL_API_TOKEN` si falta).
2. `docker compose up --build`: community aplica `0005` y payments aplica `0001` (base propia, `payments_db`).
3. Verifica `GET /health/ready` en el gateway: debe listar `users`, `community`, `suppliers` y `payments`.

## Datos existentes
El backend final no tenía tabla de pagos en community_shopping, por lo que **no hay historial que
migrar desde él**. Solo si tienes pagos reales en una base de la versión antigua (donde existía la tabla
`payments` de community), cópialos a la base de payments marcándolos como ya informados:
```sql
INSERT INTO payments (id, participant_id, order_id, user_id, buy_order, session_id,
    amount, status, token, commerce_code, authorization_code, response_code,
    authorized_at, authorization_expires_at, captured_at, released_at,
    raw_response, created_at, updated_at, settled_at)
SELECT id, participant_id, order_id, user_id, buy_order, session_id, amount, status,
    token, commerce_code, authorization_code, response_code, authorized_at,
    authorization_expires_at, captured_at, released_at, raw_response,
    created_at, updated_at, updated_at
FROM <tabla payments antigua>;
```
Haz el corte en una ventana sin pagos en curso: un pago `CREATED` en vuelo volvería a una URL que ya no existe.
