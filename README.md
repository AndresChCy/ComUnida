# ComUnida — entorno integrado de desarrollo

## Servicios y puertos

`compose.yaml` (raíz) levanta TODO: el frontend más el backend completo (que se define en `backend/docker-compose.yml` y se incluye desde aquí).

| Contenedor                                                              | Función                                         | Acceso local                                                                          |
| ----------------------------------------------------------------------- | ------------------------------------------------ | ------------------------------------------------------------------------------------- |
| `frontend`                                                            | React + Vite                                     | http://localhost:5173                                                                 |
| `gateway`                                                             | API Gateway (único puerto público del backend) | http://localhost:8000 · Swagger: `/docs` · Health: `/health`, `/health/ready` |
| `users-service` · `community-api` · `suppliers` · `payments` | Microservicios, solo red interna                 | no publicados                                                                         |
| `*-db`                                                                | Una PostgreSQL por servicio                      | solo red interna                                                                      |
| `mailpit`                                                             | Captura los correos a proveedores                | http://localhost:8025                                                                 |

## Requisitos

- Docker Desktop o Docker Engine con Docker Compose **v2.20 o superior** (necesario para `include`).
- `openssl` y `bash` para el paso de preparación (en Windows: Git Bash o WSL).
- No es necesario instalar Node, Python ni PostgreSQL en el equipo anfitrión.

## Levantar el entorno

**Primera vez** (genera `backend/.env` y `backend/secrets/`, y crea las credenciales de servicio en Users):

```bash
cd backend
cp .env.example .env        # ajuste las contraseñas si quiere
./scripts/bootstrap.sh
cd ..
```

**Siempre**, desde la raíz del repositorio (donde está `compose.yaml`):

```bash
docker compose up --build
```

Sin el paso de preparación, `docker compose up` falla con «secret file not found» o con «defina ... en .env»: es lo esperado. Opcional, catálogo de demostración de Suppliers: `docker compose exec suppliers python scripts/seed_demo.py`.

Abre:

- Frontend: http://localhost:5173
- Gateway (Swagger): http://localhost:8000/docs
- Estado de los servicios: http://localhost:8000/health/ready

Para revisar los logs: `docker compose logs -f gateway frontend`. Para detener: `docker compose down`. Para borrar también las bases de datos: `docker compose down -v` (después hay que volver a ejecutar `bootstrap.sh`, porque las credenciales de servicio viven en la BD de Users).

## Flujo de prueba sugerido

1. Entra a la aplicación e inicia sesión (o crea una cuenta).
2. Abre una comunidad de la que seas miembro y crea un pedido.
3. Elige un producto del catálogo (se ven su proveedor y sus lotes con precio), indica la meta del pedido y su unidad (por ejemplo 100 KG).
4. Publica el pedido. El servidor calcula el precio por unidad (precio del lote + envío estimado) y la vista del pedido muestra la meta y el avance por producto.
5. Para probar como miembro, crea una segunda cuenta, copia su ID de usuario (menú del avatar, arriba a la derecha) y, con la cuenta administradora, agrégala en la pestaña **Miembros** de la comunidad.
6. Inicia sesión con la segunda cuenta y participa indicando cantidades para uno o varios productos. La API valida que la suma comprometida por cada producto no supere su meta.

Si modificas `compose.yaml`, `backend/docker-compose.yml`, código del backend o dependencias del frontend, usa `docker compose up --build` para reconstruir. Si solo modificas código frontend, el volumen de desarrollo lo refleja y Vite debería recargar automáticamente.

## Hacer una compra de prueba (Webpay)

Los pagos usan el entorno de integración de Transbank (Webpay Plus, pago inmediato); no hay que configurar credenciales ni se cobra dinero real.

1. Abre un pedido, elige cuántas unidades quieres y pulsa **Pagar y sumar mi pedido**. Tus unidades quedan apartadas 10 minutos mientras pagas.
2. En Webpay, para probar: usa la tarjeta `4051 8856 0044 6623`, CVV `123` y cualquier vencimiento futuro. En la página de autenticación pon RUT `11.111.111-1` y clave `123`.
3. Al terminar vuelves al pedido con el resultado del pago (aprobado, rechazado o cancelado).
4. Una participación ya pagada no se puede retirar. (El gateway no expone todavía una operación para sumar unidades a una participación existente.)

Si pagas con la tarjeta rechazada o cancelas, tus unidades siguen apartadas hasta que se cumplan los 10 minutos y puedes volver a intentarlo.

## Catálogo de demostración y futuro microservicio Catalog

El catálogo vive en las tablas `products` y `product_lots` (módulo `catalog`). Con `SEED_CATALOG=true` se cargan al arrancar ~22 productos, uno por tipo, en dos categorías: Comestibles y Hogar, con su presentación, contenido por unidad (peso o volumen), origen, duración y un lote con precio de referencia. Para ampliarlo, añade filas a `backend/services/community_shopping/app/modules/catalog/seed.py`: solo se agregan los productos que no existen. Precio por unidad = (precio del lote + envío) ÷ unidades del lote; cada persona paga unidades × precio por unidad.

Orders persiste únicamente referencias opacas (`product_id`), meta (`goal_amount`) y unidad (`unit`) en `orders.items`. Las participaciones guardan cantidades por `product_id` en `order_participants.item_quantities`. No hay clave foránea ni llamada al futuro servicio Catalog. Cuando Catalog exista, el frontend podrá resolver los IDs mediante su API sin cambiar la idea del contrato de Orders.

Los precios del catálogo son de ejemplo, pero el backend sí los usa para calcular el precio por unidad y lo que paga cada persona.

## Usuarios

La identidad ahora sale del login (`POST /auth/login`) y del JWT; el frontend ya no usa `VITE_DEMO_USER_ID`.
Con el backend real, cree cuentas desde la pantalla «Crear una cuenta». Con el gateway simulado (`npm run mock`)
existen `ana@example.cl` / `una-clave-larga-123` (administra una comunidad) y `luis@example.cl` / `otra-clave-larga-123`.

## Pruebas backend

Desde `backend/services/community_shopping` (con dependencias de `requirements-dev.txt` instaladas):

```bash
python -m pytest -q
```

Las pruebas incluyen el flujo de pedidos con varios IDs de productos inexistentes en Catalog y validación independiente de metas por producto.
