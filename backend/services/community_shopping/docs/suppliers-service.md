# Lo que este servicio exige de Suppliers

Equivalente a `users-service.openapi.yaml`, pero para el microservicio **Suppliers**, que
es el dueño del catálogo (proveedores, productos, lotes y precios) y de las solicitudes de
compra. Se consume por **gRPC**; el contrato (`app/proto/suppliers.proto`) lo define Suppliers.

## Operaciones que usa

| RPC | Para qué | Permiso | Traducción de errores |
|---|---|---|---|
| `CatalogService.GetProduct` | Verificar un `product_id` al crear un pedido; revalidar al pedir la compra; `GET /catalog/{id}` | `catalog:read` | `NOT_FOUND` → el producto no existe o no está disponible |
| `CatalogService.ListCatalog` | `GET /catalog` | `catalog:read` | — |
| `PurchaseService.CreatePurchaseRequest` | Crear la solicitud de un pedido cerrado | `purchases:write` | ver tabla |
| `PurchaseService.ListPurchaseRequests` | Solicitudes de un pedido (filtro `source_order_id`) y control de duplicados | `purchases:read` | — |
| `PurchaseService.GetPurchaseRequest` | Comprobar que la solicitud pertenece al pedido antes de enviarla | `purchases:read` | — |
| `PurchaseService.SendPurchaseRequest` | Enviar el correo al proveedor (idempotente) | `purchases:send` | `UNAVAILABLE` → «Could not send… try again later» |

No usa ningún RPC de escritura del catálogo ni de proveedores: **este servicio no
administra el catálogo**.

## Estado gRPC → respuesta HTTP

| Suppliers responde | Aquí |
|---|---|
| `NOT_FOUND` | 404 |
| `INVALID_ARGUMENT` | 422 |
| `FAILED_PRECONDITION` (oferta o proveedor inactivo, transición inválida) | 409 |
| `UNAVAILABLE`, `DEADLINE_EXCEEDED`, `INTERNAL`… | 503 (sin detalles internos) |
| `UNAUTHENTICATED`, `PERMISSION_DENIED` | 503 genérico + `ERROR` en el log: es un problema de configuración de este servicio, no del usuario |

## Autenticación

JWT de corta duración (60 s) firmado con `SUPPLIERS_JWT_KEY` en cada llamada
(`app/shared/service_auth.py`), con `sub=community_shopping`, `aud=suppliers` y
`scope="catalog:read purchases:read purchases:write purchases:send"`. Suppliers lo valida
con el mismo secreto (`JWT_VERIFICATION_KEY`).

## Referencias lógicas

| Dónde | Referencia | Se verifica |
|---|---|---|
| `Order.items[].product_id`, `OrderParticipant.item_quantities[].product_id` | `CatalogProduct.id` de Suppliers | Al crear el pedido (`GetProduct`). Al unirse solo se compara con las líneas del pedido |
| Solicitud de compra (en Suppliers) → `source_order_id` | `Order.id` de este servicio | Lo fija este servicio al crearla; al enviar se comprueba que coincide |
| `PurchaseRequestCreate.items[].lot_offer_id` | `LotOffer.id` de Suppliers | Que sea un lote vigente del `product_id` indicado |

Ninguna es clave foránea (son bases de datos distintas).

## Mantener el contrato al día

1. Suppliers cambia `suppliers.proto` (solo de forma compatible: campos nuevos, RPCs nuevos).
2. Copiar el archivo a `app/proto/suppliers.proto` y ejecutar `python scripts/generate_proto.py`.
3. `pytest tests/test_suppliers_contract.py` confirma que la copia es idéntica y que los permisos
   solicitados cubren los RPCs que se llaman.
