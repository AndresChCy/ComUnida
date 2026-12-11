"""Puerto hacia el microservicio Users.

Users es un servicio independiente (otra base de datos), por eso en este servicio NO
existe la tabla `users` ni claves foráneas hacia ella: los ids de usuario se guardan como
UUID simples y su estado se valida preguntando a Users a través de este contrato.

`UsersClient` es lo que consumen Communities y Orders. En las pruebas se sustituye por un
mock en memoria.
"""

import logging
import threading
import time
from typing import Protocol, runtime_checkable
from uuid import UUID

import httpx2

from app.shared.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

_STATUS_PATH = "/api/v1/internal/users/{user_id}"
_TOKEN_PATH = "/api/v1/auth/service-token"
_TOKEN_SCOPE = "users:read-status"
_TOKEN_REFRESH_MARGIN_SECONDS = 30


@runtime_checkable
class UsersClient(Protocol):
    def is_active_user(self, user_id: UUID) -> bool:
        """True si el usuario existe y está activo en el servicio Users.

        Lanza `ServiceUnavailableError` si Users no pudo responder: un fallo NUNCA se
        interpreta como "el usuario no existe".
        """
        ...


class ServiceTokenSource:
    """Obtiene y renueva el token de servicio (OAuth2 client credentials) de UN scope.

    Conserva el token hasta poco antes de que expire. Seguro entre hilos.
    """

    def __init__(
        self,
        http: httpx2.Client,
        client_id: str,
        client_secret: str,
        scope: str,
        *,
        clock=time.monotonic,
    ) -> None:
        self._http = http
        self._client_id = client_id
        self._client_secret = client_secret
        self._scope = scope
        self._clock = clock
        self._lock = threading.Lock()
        self._token: str | None = None
        self._expires_at = 0.0

    def get(self, *, force: bool = False) -> str:
        with self._lock:
            now = self._clock()

            if not force and self._token and now < self._expires_at:
                return self._token

            try:
                response = self._http.post(
                    _TOKEN_PATH,
                    data={
                        "grant_type": "client_credentials",
                        "client_id": self._client_id,
                        "client_secret": self._client_secret,
                        "scope": self._scope,
                    },
                )
            except httpx2.HTTPError as exc:
                logger.error("Users unreachable (token): %s", type(exc).__name__)
                raise ServiceUnavailableError("Users service is unreachable") from exc

            if response.status_code != 200:
                # Credenciales rechazadas = error NUESTRO de configuración, no del usuario final.
                logger.error("Users rejected our service credentials: HTTP %s", response.status_code)
                raise ServiceUnavailableError("Could not authenticate with the Users service")

            body = json_object(response)
            token, expires_in = body.get("access_token"), body.get("expires_in")

            if not isinstance(token, str) or not isinstance(expires_in, int):
                raise ServiceUnavailableError("Users returned an invalid token response")

            self._token = token
            self._expires_at = now + max(expires_in - _TOKEN_REFRESH_MARGIN_SECONDS, 0)

            return token


def json_object(response: httpx2.Response) -> dict:
    try:
        data = response.json()
    except ValueError:
        return {}

    return data if isinstance(data, dict) else {}


class RemoteUsersClient:
    """Cliente HTTP real de Users: `GET /api/v1/internal/users/{id}` con token de servicio
    (scope mínimo `users:read-status`)."""

    def __init__(
        self,
        base_url: str,
        client_id: str,
        client_secret: str,
        *,
        timeout: float = 2.0,
        http_client: httpx2.Client | None = None,
        clock=time.monotonic,
    ) -> None:
        self._http = http_client or httpx2.Client(
            base_url=base_url.rstrip("/"), timeout=timeout
        )
        self._tokens = ServiceTokenSource(
            self._http, client_id, client_secret, _TOKEN_SCOPE, clock=clock
        )

    def is_active_user(self, user_id: UUID) -> bool:
        response = self._get_status(user_id, force_new_token=False)

        if response.status_code == 401:
            # Token revocado/expirado antes de tiempo (p. ej. se rotó la clave): renovar UNA vez.
            response = self._get_status(user_id, force_new_token=True)

        if response.status_code == 200:
            is_active = json_object(response).get("is_active")

            if not isinstance(is_active, bool):
                raise ServiceUnavailableError("Users returned an invalid response")

            return is_active

        # Solo un 404 con el código de dominio significa "no existe". Un 404 de otro origen
        # (URL mal configurada, proxy) NO puede convertir a todos los usuarios en inexistentes.
        if response.status_code == 404 and json_object(response).get("detail") == "USER_NOT_FOUND":
            return False

        logger.error("Users status check failed: HTTP %s", response.status_code)
        raise ServiceUnavailableError("Users service returned an unexpected response")

    def close(self) -> None:
        self._http.close()

    def _get_status(self, user_id: UUID, *, force_new_token: bool) -> httpx2.Response:
        token = self._tokens.get(force=force_new_token)

        try:
            return self._http.get(
                _STATUS_PATH.format(user_id=user_id),
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx2.HTTPError as exc:
            logger.error("Users unreachable: %s", type(exc).__name__)
            raise ServiceUnavailableError("Users service is unreachable") from exc


class DemoUsersClient:
    """Directorio local de usuarios ficticios para desarrollo.

    No autentica solicitudes: solo permite validar que los UUID de prueba
    existen. No debe habilitarse en producción.
    """

    def __init__(self, user_ids: set[UUID]) -> None:
        self._user_ids = user_ids

    def is_active_user(self, user_id: UUID) -> bool:
        return user_id in self._user_ids
