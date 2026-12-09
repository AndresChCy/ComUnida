# ComUnida — entorno integrado de desarrollo

Este paquete integra el frontend React/Vite con el servicio Community Shopping (FastAPI) y PostgreSQL. Incluye un catálogo de productos con lotes y precios (módulo `catalog`), que más adelante podría pasar a un microservicio propio.

## Servicios y puertos

| Contenedor | Función | Acceso local |
|---|---|---|
| `frontend` | React + Vite | http://localhost:5173 |
| `api` | FastAPI | http://localhost:8000 · Swagger: `/docs` |
| `db` | PostgreSQL 16 | Solo red interna Docker |

## Requisitos

- Docker Desktop o Docker Engine con el plugin `docker compose`.
- No es necesario instalar Node, Python ni PostgreSQL en el equipo anfitrión.

## Levantar el entorno

Desde la raíz del repositorio (donde está `compose.yaml`):

```bash
docker compose up --build
```

La API espera a que PostgreSQL esté saludable y ejecuta `alembic upgrade head` antes de iniciar. Las migraciones `0005` y `0006` crean el catálogo de productos y sus lotes, y la `0007` prepara los pagos. El seed crea las comunidades de demostración y, con `SEED_CATALOG=true`, el catálogo inicial.

Abre: 

- Frontend: http://localhost:5173
- Swagger: http://localhost:8000/docs
- Health check: http://localhost:8000/health

Para revisar los logs: `docker compose logs -f api frontend`. Para detener: `docker compose down`. Para borrar también la base de datos de demostración: `docker compose down -v`.

## Flujo de prueba sugerido

1. Entra a la aplicación. El frontend usa inicialmente el usuario ADMIN de demostración (`00000000-0000-4000-8000-000000000001`).
2. Abre una comunidad de demostración y crea un pedido.
3. Añade uno o más productos del catálogo, mira su información (presentación, peso o volumen por unidad, origen) y elige cuántos lotes comprar. Mientras lo haces se muestra cuánto costará: subtotal, envío estimado (10 % de ejemplo), total y precio por unidad.
4. Publica el pedido. En la vista del pedido aparecen las metas independientes por producto.
5. Para probar como miembro, cambia `VITE_DEMO_USER_ID` en `compose.yaml` a `00000000-0000-4000-8000-000000000002` y recrea el contenedor frontend:

   ```bash
   docker compose up -d --force-recreate frontend
   ```

6. Recarga el navegador y participa indicando cantidades para uno o varios productos. La API valida que la suma comprometida por cada `product_id` no supere la meta de ese producto.
7. Para volver al administrador, restaura el primer UUID y recrea el frontend.

Si modificas `compose.yaml`, código del backend o dependencias del frontend, usa `docker compose up --build` para reconstruir. Si solo modificas código frontend, el volumen de desarrollo lo refleja y Vite debería recargar automáticamente.

## Hacer una compra de prueba (Webpay)

Los pagos usan el entorno de integración de Transbank (Webpay Plus, pago inmediato); no hay que configurar credenciales ni se cobra dinero real.

1. Abre un pedido, elige cuántas unidades quieres y pulsa **Pagar y sumar mi pedido**. Tus unidades quedan apartadas 10 minutos mientras pagas.
2. En Webpay, para probar: usa la tarjeta `4051 8856 0044 6623`, CVV `123` y cualquier vencimiento futuro. En la página de autenticación pon RUT `11.111.111-1` y clave `123`. 
3. Al terminar vuelves al pedido con el resultado del pago (aprobado, rechazado o cancelado).
4. Si ya pagaste y quieres más unidades, usa **¿Quieres llevar más?**: las unidades extra se apartan y pagas solo la diferencia.

Si pagas con la tarjeta rechazada o cancelas, tus unidades siguen apartadas hasta que se cumplan los 10 minutos y puedes volver a intentarlo.

## Catálogo de demostración y futuro microservicio Catalog

El catálogo vive en las tablas `products` y `product_lots` (módulo `catalog`). Con `SEED_CATALOG=true` se cargan al arrancar ~22 productos, uno por tipo, en dos categorías: Comestibles y Hogar, con su presentación, contenido por unidad (peso o volumen), origen, duración y un lote con precio de referencia. Para ampliarlo, añade filas a `backend/services/community_shopping/app/modules/catalog/seed.py`: solo se agregan los productos que no existen. Precio por unidad = (precio del lote + envío) ÷ unidades del lote; cada persona paga unidades × precio por unidad.

Orders persiste únicamente referencias opacas (`product_id`), meta (`goal_amount`) y unidad (`unit`) en `orders.items`. Las participaciones guardan cantidades por `product_id` en `order_participants.item_quantities`. No hay clave foránea ni llamada al futuro servicio Catalog. Cuando Catalog exista, el frontend podrá resolver los IDs mediante su API sin cambiar la idea del contrato de Orders.

Los precios del catálogo son de ejemplo, pero el backend sí los usa para calcular el precio por unidad y lo que paga cada persona.

## Usuarios de demostración

| Rol | UUID |
|---|---|
| ADMIN | `00000000-0000-4000-8000-000000000001` |
| MEMBER | `00000000-0000-4000-8000-000000000002` |

El microservicio Users aún no está implementado. La integración de demostración reconoce estos usuarios mediante el cliente simulado del backend. El UUID del frontend es solo un selector de identidad de prueba, no autenticación. No desplegar este modo públicamente.

## Pruebas backend

Desde `backend/services/community_shopping` (con dependencias de `requirements-dev.txt` instaladas):

```bash
python -m pytest -q
```

Las pruebas incluyen el flujo de pedidos con varios IDs de productos inexistentes en Catalog y validación independiente de metas por producto.

## Nota de compatibilidad

Se mantienen `goal_amount`, `unit` y `quantity` como campos agregados/legados para que los pedidos antiguos de un solo producto sigan funcionando. Los pedidos nuevos usan `items` y `item_quantities`.
