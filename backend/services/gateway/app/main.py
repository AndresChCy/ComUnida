"""API Gateway: único punto de entrada público de ComUnida.

* Valida localmente el JWT RS256 de Users (clave pública) antes de reenviar nada.
* Enruta a Users, Community Shopping, Payments y (solo administradores) Suppliers: ver `routing.py`.
* Compone `GET /api/v1/me/overview` (perfil + comunidades) y expone la salud del conjunto.
* No contiene reglas de negocio: cada microservicio sigue decidiendo permisos de dominio.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from uuid import UUID

import httpx2
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app.admin import AdminChecker, SuppliersTokenMinter, UsersUnavailable
from app.config import Settings, get_settings
from app.proxy import error, forward, new_request_id
from app.routing import Access, Upstream, resolve
from app.security import JWTValidator, TokenClaims, TokenValidationError

logger = logging.getLogger("gateway")

_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
_UNAUTHORIZED = {"WWW-Authenticate": "Bearer"}


def create_app(settings: Settings | None = None, *, transport: httpx2.AsyncBaseTransport | None = None) -> FastAPI:
    """`transport` solo lo usan las pruebas para simular los microservicios."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.validate_runtime()
        app.state.client = httpx2.AsyncClient(
            timeout=settings.upstream_timeout_seconds,
            transport=transport,
            follow_redirects=False,
            limits=httpx2.Limits(max_connections=200, max_keepalive_connections=50),
        )
        app.state.validator = JWTValidator(
            settings.public_key_pem(), issuer=settings.jwt_issuer, audience=settings.jwt_audience
        )
        app.state.admins = AdminChecker(app.state.client, settings)
        app.state.minter = SuppliersTokenMinter(settings)
        try:
            yield
        finally:
            await app.state.client.aclose()

    app = FastAPI(
        title="ComUnida API Gateway",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    if settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_allowed_origins),
            allow_methods=_METHODS,
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
            allow_credentials=False,
        )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = new_request_id(request.headers.get("x-request-id"))
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    # ------------------------------------------------------------------ helpers
    def authenticate(request: Request) -> tuple[TokenClaims, str] | JSONResponse:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")

        if scheme.lower() != "bearer" or not token.strip():
            return error(401, "MISSING_TOKEN", _UNAUTHORIZED)

        try:
            return request.app.state.validator.validate(token.strip()), token.strip()
        except TokenValidationError:
            return error(401, "INVALID_TOKEN", _UNAUTHORIZED)

    async def read_body(request: Request) -> bytes | None:
        """El cuerpo, o None si supera el máximo (se corta sin leerlo entero)."""
        declared = request.headers.get("content-length", "")

        if declared.isdigit() and int(declared) > settings.max_body_bytes:
            return None

        chunks, size = [], 0

        async for chunk in request.stream():
            size += len(chunk)

            if size > settings.max_body_bytes:
                return None

            chunks.append(chunk)

        return b"".join(chunks)

    def base_url(upstream: Upstream) -> str:
        return {
            Upstream.USERS: settings.users_url,
            Upstream.COMMUNITY: settings.community_url,
            Upstream.SUPPLIERS: settings.suppliers_url,
            Upstream.PAYMENTS: settings.payments_url,
        }[upstream]

    # ------------------------------------------------------------------ propias
    @app.get("/health", tags=["Salud"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["Salud"])
    async def ready(request: Request) -> JSONResponse:
        client: httpx2.AsyncClient = request.app.state.client

        async def probe(upstream: Upstream) -> tuple[str, str]:
            try:
                response = await client.get(base_url(upstream).rstrip("/") + "/health", timeout=2.0)
                return upstream.value, "ok" if response.status_code == 200 else "error"
            except httpx2.HTTPError:
                return upstream.value, "unreachable"

        results = dict(await asyncio.gather(*(probe(u) for u in Upstream)))
        healthy = all(value == "ok" for value in results.values())

        return JSONResponse(
            {"status": "ok" if healthy else "degraded", "services": results},
            status_code=200 if healthy else 503,
        )

    @app.get("/api/v1/me/overview", tags=["Composición"])
    async def overview(request: Request) -> Response:
        """Perfil (Users) + comunidades (Community) del usuario autenticado, en una llamada.

        Si Community falla, se devuelve el perfil igualmente con `degraded: ["community"]`.
        """
        auth = authenticate(request)

        if isinstance(auth, JSONResponse):
            return auth

        claims, token = auth
        client: httpx2.AsyncClient = request.app.state.client
        headers = {"Authorization": f"Bearer {token}", "X-Request-ID": request.state.request_id}

        async def fetch(url: str):
            try:
                return await client.get(url, headers=headers)
            except httpx2.HTTPError:
                return None

        profile, communities = await asyncio.gather(
            fetch(f"{settings.users_url.rstrip('/')}/api/v1/users/me"),
            fetch(f"{settings.community_url.rstrip('/')}/api/v1/users/{claims.user_id}/communities"),
        )

        if profile is not None and profile.status_code in (401, 403):
            return error(401, "INVALID_TOKEN", _UNAUTHORIZED)

        if profile is None or profile.status_code != 200:
            return error(503, "USERS_UNAVAILABLE")

        degraded = []
        items = None

        if communities is not None and communities.status_code == 200:
            items = communities.json()
        else:
            degraded.append("community")

        return JSONResponse({"user": profile.json(), "communities": items, "degraded": degraded})

    # ------------------------------------------------------------------ proxy
    @app.api_route("/{full_path:path}", methods=_METHODS, include_in_schema=False)
    async def gateway(request: Request, full_path: str) -> Response:
        raw_path = request.scope.get("raw_path", b"").decode("latin-1").lower()

        # Barras, puntos o nulos codificados: ambigüedad entre gateway y servicio → se rechazan.
        if any(token in raw_path for token in ("%2f", "%5c", "%2e", "%00")):
            return error(404, "NOT_FOUND")

        route = resolve(request.scope["path"])

        if route is None:
            return error(404, "NOT_FOUND")

        authorization = None

        if route.access is not Access.PUBLIC:
            auth = authenticate(request)

            if isinstance(auth, JSONResponse):
                return auth

            claims, token = auth
            authorization = f"Bearer {token}"

            if route.access is Access.ADMIN:
                minter: SuppliersTokenMinter = request.app.state.minter

                if not minter.configured:
                    return error(501, "ADMIN_NOT_CONFIGURED")

                try:
                    allowed = await request.app.state.admins.is_admin(claims.user_id, token)
                except UsersUnavailable:
                    return error(503, "USERS_UNAVAILABLE")

                if not allowed:
                    return error(403, "ADMIN_REQUIRED")

                authorization = f"Bearer {minter.mint(claims.user_id)}"

        body = await read_body(request)

        if body is None:
            return error(413, "PAYLOAD_TOO_LARGE")

        return await forward(
            request.app.state.client,
            request,
            base_url=base_url(route.upstream),
            path=route.path,
            body=body,
            authorization=authorization,
        )

    return app


def app_factory() -> FastAPI:
    """Para `uvicorn app.main:app_factory --factory`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return create_app()
