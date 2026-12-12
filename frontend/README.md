# 🛒 ComUnida · Frontend

> **El poder de ahorrar.** Interfaz web de ComUnida, el sistema de compras mayoristas para comunidades: los vecinos juntan sus pedidos para comprar al por mayor y bajar el precio por unidad.

![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-38BDF8?logo=tailwindcss&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-listo-2496ED?logo=docker&logoColor=white)

---

## 📑 Contenido

- [Tecnologías](#-tecnologías)
- [Ejecutar el proyecto](#-ejecutar-el-proyecto)
  - [Opción A · Con Docker (recomendada)](#opción-a--con-docker-recomendada)
  - [Opción B · Sin Docker](#opción-b--sin-docker)
- [Scripts disponibles](#-scripts-disponibles)
- [Estructura del proyecto](#-estructura-del-proyecto)
- [Pantallas y navegación](#-pantallas-y-navegación)
- [Solución de problemas](#-solución-de-problemas)

---

## 🧰 Tecnologías

| Herramienta | Uso |
| --- | --- |
| [React 19](https://react.dev) | Construcción de la interfaz |
| [Vite 8](https://vite.dev) | Servidor de desarrollo y compilación |
| [Tailwind CSS 4](https://tailwindcss.com) | Estilos |
| [Lucide React](https://lucide.dev) | Íconos |
| [Docker](https://www.docker.com) | Entorno de desarrollo en contenedor |

---

## 🚀 Ejecutar el proyecto

Todos los comandos se ejecutan **dentro de la carpeta `frontend/`**:

```bash
cd frontend
```

### Opción A · Con Docker (recomendada)

No necesitas instalar Node: el contenedor trae todo lo necesario.

**Requisitos:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) abierto y en ejecución.

```bash
# Levantar (la primera vez tarda un poco más porque construye la imagen)
docker compose up --build
```

Luego abre 👉 **http://localhost:5173**

| Acción | Comando |
| --- | --- |
| Levantar en segundo plano | `docker compose up -d` |
| Ver los logs | `docker compose logs -f` |
| Detener | `docker compose down` |
| Reconstruir tras cambiar dependencias | `docker compose up --build --renew-anon-volumes` |

> 💡 Tu carpeta del proyecto está conectada al contenedor, así que **los cambios que hagas en el código se ven al instante** en el navegador, sin reiniciar nada.

### Opción B · Sin Docker

**Requisitos:** [Node.js](https://nodejs.org) **22.12 o superior** (incluye npm).

```bash
# 1. Instalar dependencias (solo la primera vez o si cambia package.json)
npm install

# 2. Levantar el servidor de desarrollo
npm run dev
```

Luego abre 👉 **http://localhost:5173**

> ⚠️ **Usa solo una opción a la vez.** Docker y `npm run dev` usan el mismo puerto (5173); si ambos están encendidos, el navegador puede abrir el equivocado.

---

## 📜 Scripts disponibles

| Comando | Qué hace |
| --- | --- |
| `npm run dev` | Inicia el servidor de desarrollo con recarga automática |
| `npm run build` | Genera la versión optimizada para producción en `dist/` |
| `npm run preview` | Sirve localmente la versión compilada de `dist/` |
| `npm run lint` | Revisa el código con ESLint |

Con Docker, puedes ejecutar cualquiera dentro del contenedor, por ejemplo:

```bash
docker compose exec frontend npm run lint
```

---

## 🗂️ Estructura del proyecto

```
frontend/
├── public/                 # Archivos estáticos (favicon, íconos)
├── src/
│   ├── assets/             # Imágenes usadas por los componentes
│   ├── pantallas/          # Una vista por archivo
│   │   ├── 1Descubrir.jsx  # Buscar y explorar comunidades
│   │   ├── 3Comunidad.jsx  # Detalle de una comunidad
│   │   ├── 4Orden.jsx      # Crear un pedido comunitario
│   │   └── 5Compra.jsx     # Detalle de una compra y sumarse
│   ├── App.jsx             # Encabezado y navegación entre pantallas
│   ├── main.jsx            # Punto de entrada de React
│   └── index.css           # Estilos globales (Tailwind)
├── Dockerfile              # Imagen de desarrollo
├── compose.yaml            # Levanta el frontend con Docker
├── vite.config.js          # Configuración de Vite
└── package.json            # Dependencias y scripts
```

---

## 🧭 Pantallas y navegación

```mermaid
flowchart LR
    D["1 · Descubrir<br/>comunidades"] -->|Unirme / Ver pedidos| C["3 · Comunidad"]
    D -->|Crear pedido| O["4 · Orden"]
    C -->|Ver compra y participar| P["5 · Compra"]
    C -->|Crear compra colectiva| O
```

- **Descubrir:** búsqueda y filtros de comunidades cercanas.
- **Comunidad:** información, miembros y compras activas de una comunidad.
- **Orden:** formulario para crear un nuevo pedido comunitario con sus productos.
- **Compra:** progreso de la compra, elección de cantidades por producto y resumen del importe.

> 📝 Por ahora el frontend usa **datos de ejemplo** escritos en cada pantalla; aún no está conectado al backend.

---

## 🛠️ Solución de problemas

<details>
<summary><b>La página se ve sin estilos (solo texto negro)</b></summary>

Probablemente hay otro servidor ocupando el puerto 5173 (por ejemplo, un `npm run dev` que quedó abierto mientras usas Docker). Cierra el que no estés usando y recarga con <kbd>Ctrl</kbd> + <kbd>F5</kbd>.

En Windows (PowerShell) puedes ver quién usa el puerto con:

```powershell
Get-NetTCPConnection -LocalPort 5173 -State Listen
```
</details>

<details>
<summary><b>Con Docker, mis cambios no aparecen en el navegador</b></summary>

`compose.yaml` ya activa la detección periódica de cambios (`CHOKIDAR_USEPOLLING`), necesaria en Windows. Si aun así no se actualiza, reinicia el contenedor:

```bash
docker compose restart
```
</details>

<details>
<summary><b>Agregué una dependencia y Docker no la encuentra</b></summary>

Las dependencias del contenedor se guardan aparte. Reconstruye la imagen y renueva ese volumen:

```bash
docker compose up --build --renew-anon-volumes
```
</details>

<details>
<summary><b>Git muestra el aviso "LF will be replaced by CRLF"</b></summary>

Es solo un aviso de Windows sobre los finales de línea; no afecta al código ni a lo que se sube a GitHub.
</details>


## Conexión con el API Gateway (sin datos estáticos)

Todas las pantallas consumen **solo** el API Gateway (`backend/services/gateway`, ver `docs/GUIA.md` y `docs/openapi.yaml`).

- `src/api.js`: cliente único (`VITE_API_BASE_URL`, por defecto `http://localhost:8000/api/v1`), JWT en `Authorization: Bearer`, errores traducidos y manejo de 401.
- `src/sesion.js`: sesión en `sessionStorage` (el token dura 30 min y no se renueva; al vencer se vuelve al login).
- Auth → `/auth/register`, `/auth/login` (formulario), `/users/me`. Inicio → `/me/overview`. Comunidades → `/communities`, `/communities/{id}/members`.
- Pedidos → `/catalog`, `/orders`, `/orders/{id}/participants`, `/orders/{id}/status`. Pagos → `/payments` (Webpay: se envía `token_ws` por POST; al volver el gateway deja `?pago=…&pedido=…`).

### Probar sin backend

```bash
npm run mock      # mock del gateway en http://localhost:8000 (ana@example.cl / una-clave-larga-123)
npm run dev
```

`FRONTEND_URL` (mock) debe coincidir con el origen del frontend para el retorno de Webpay.
