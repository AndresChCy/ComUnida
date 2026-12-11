"""Reenvío de una petición a un microservicio interno."""

import uuid

import httpx2
from fastapi import Request
from fastapi.responses import JSONResponse, Response

# Cabeceras que no se reenvían (RFC 9110 §7.6.1) ni en un sentido ni en otro.
_HOP_BY_HOP = frozenset(
    {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
     "trailer", "transfer-encoding", "upgrade"}
)
# Las pone el gateway (no se confía en las del cliente) o las recalcula httpx.
_NEVER_FORWARD = _HOP_BY_HOP | {
    "host", "content-length", "x-forwarded-for", "x-forwarded-proto", "x-forwarded-host",
    "x-request-id", "authorization",
}
_NEVER_RETURN = _HOP_BY_HOP | {"content-length", "content-encoding", "server"}


def error(status: int, detail: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status, headers=headers)


def request_id_of(request: Request) -> str:
    return request.state.request_id


def new_request_id(incoming: str | None) -> str:
    """Conserva el id del cliente solo si es razonable; si no, genera uno."""
    if incoming and 8 <= len(incoming) <= 64 and incoming.replace("-", "").isalnum():
        return incoming

    return uuid.uuid4().hex


def build_headers(request: Request, authorization: str | None) -> dict[str, str]:
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in _NEVER_FORWARD
    }
    headers["x-request-id"] = request_id_of(request)
    headers["x-forwarded-for"] = request.client.host if request.client else "unknown"
    headers["x-forwarded-proto"] = request.url.scheme

    if authorization:
        headers["authorization"] = authorization

    return headers


async def forward(
    client: httpx2.AsyncClient,
    request: Request,
    *,
    base_url: str,
    path: str,
    body: bytes,
    authorization: str | None,
) -> Response:
    try:
        upstream = await client.request(
            request.method,
            base_url.rstrip("/") + path,
            params=request.query_params.multi_items(),
            content=body,
            headers=build_headers(request, authorization),
        )
    except httpx2.TimeoutException:
        return error(504, "UPSTREAM_TIMEOUT")
    except httpx2.HTTPError:
        return error(502, "UPSTREAM_UNAVAILABLE")

    headers = {
        key: value
        for key, value in upstream.headers.items()
        if key.lower() not in _NEVER_RETURN
    }

    return Response(content=upstream.content, status_code=upstream.status_code, headers=headers)
