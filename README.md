# ComUnida
Sistema de compras mayoristas para comunidades

# Ejecutar todo con Docker

Desde la raíz del repositorio (requiere Docker con Compose):

```bash
docker compose up --build
```

| Qué | Dónde |
|---|---|
| Frontend | http://localhost:5173 |
| API y documentación | http://localhost:8000/docs |

Se levantan cuatro servicios: `db` (PostgreSQL), `api` (aplica las migraciones y
arranca), `seed` (carga datos de demostración, se ejecuta una vez y termina) y
`frontend` (Vite con recarga automática). Para cambiar contraseñas o puertos,
copia `.env.example` como `.env`.

```bash
docker compose down            # detener conservando los datos
docker compose down -v         # detener y BORRAR la base de datos
docker compose up --build db api frontend   # arrancar sin datos de demostración
docker compose run --rm seed python -m scripts.seed_demo --reset   # restaurar los datos de demo
```

El seed es idempotente: repetirlo no duplica nada ni toca lo que hayas creado.

## Usuarios de prueba (mientras no exista el microservicio Users)

No hay login. Una persona usuaria es solo un UUID, y la cabecera del frontend
tiene un **selector de usuario** para actuar como cualquiera de los seis
usuarios de demostración (o pegar un UUID cualquiera). Para que el backend los
acepte, `USERS_SERVICE_MODE=stub` (valor por defecto en Docker Compose) hace que
cualquier UUID cuente como usuario válido. **Solo para desarrollo.**

| Usuario | Pertenece a |
|---|---|
| Laura Muñoz (por defecto) | Chiguayante (admin) |
| Pedro Soto | Chiguayante, Barrio Universitario |
| Camila Rojas | Chiguayante, Penco |
| Jorge Fuentes | Chiguayante, Barrio Universitario, San Pedro de la Paz (admin) |
| Valentina Araya | Penco, Barrio Universitario (admin), San Pedro de la Paz |
| Diego Pérez | Penco (admin), Barrio Universitario |

Sugerencias para probar: entra como Laura y participa en la "Despensa
compartida"; cambia a Valentina (no es de Chiguayante) y comprueba que no puede;
como administrador, incorpora miembros desde la pestaña *Miembros*.

Los ids están definidos en `backend/services/community_shopping/scripts/seed_demo.py`
y duplicados en `frontend/src/usuarios/usuariosDemo.js`: si cambias uno, cambia
el otro. Al implementar Users, basta con implementar `RemoteUsersClient`, usar
`USERS_SERVICE_MODE=remote` y sustituir `UsuarioProvider` por el login real.

## Catálogo de prueba y lo que el frontend muestra hoy

El backend aún no tiene productos ni proveedores, así que el catálogo es
estático: `frontend/src/catalogo/catalogoDemo.js`. Cada producto tiene una
**unidad de medida fija** y **metas prehechas por su proveedor** (con el precio
unitario de cada una). Quien crea un pedido elige un producto y una de esas
metas; no puede escribir una meta libre.

Al crear el pedido, la meta y la unidad se guardan como campos de la API
(`goal_amount`, `unit`); el producto, el proveedor y el precio quedan escritos
en la descripción. Un pedido corresponde a un solo producto. Cada participante
aporta una cantidad, y la suma no puede superar la meta.

Aún no hay en la API imágenes ni puntos de retiro (se pueden indicar en las
notas del pedido). Cuando exista un servicio de catálogo, basta con reemplazar
`catalogoDemo.js` por llamadas a la API conservando su forma de datos.

# Estructura del proyecto

Esquema conceptual del proyecto, la carpeta infraestructure se utiliza para presunta subida a AWS del sistema.

```text
compras-comunitarias/
│
├── backend/
│   ├── services/
│   │   ├── community_shopping/
│   │   │   ├── src/
│   │   │   │   ├── api/
│   │   │   │   ├── schemas/
│   │   │   │   ├── models/
│   │   │   │   ├── services/
│   │   │   │   ├── repositories/
│   │   │   │   ├── main.py
│   │   │   │   └── handler.py
│   │   │   ├── tests/
│   │   │   └── requirements.txt
│   │   │
│   │   └── pagos/
│   │       ├── src/
│   │       ├── tests/
│   │       └── requirements.txt
│   │
│   └── shared/
│
├── infrastructure/
│   
├── frontend/
│
├── docs/
│
├── .gitignore
└── README.md

```
---