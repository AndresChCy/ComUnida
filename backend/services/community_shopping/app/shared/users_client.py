"""Puerto hacia el microservicio Users.

Users es un servicio independiente (otra base de datos), por eso en este
servicio NO existe la tabla `users` ni claves foráneas hacia ella: los ids de
usuario se guardan como UUID simples y su existencia se valida preguntando a
Users a través de este contrato.

`UsersClient` es lo que consumen Communities y Orders. En las pruebas se sustituye por un mock en memoria.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from app.shared.exceptions import PendingFeatureError


@runtime_checkable
class UsersClient(Protocol):
    def is_active_user(self, user_id: UUID) -> bool:
        """True si el usuario existe y está activo en el servicio Users."""
        ...


class StubUsersClient:
    """Sustituto de desarrollo: da por activo a cualquier usuario.

    Permite probar el sistema completo (frontend incluido) mientras el
    microservicio Users no existe. NO valida nada: cualquier UUID es un usuario
    válido. Se activa con USERS_SERVICE_MODE=stub y nunca debe usarse en
    producción (ver `get_users_client` en app/dependencies.py).
    """

    def is_active_user(self, user_id: UUID) -> bool:
        return True


class RemoteUsersClient:
    """Cliente real del microservicio Users: PENDIENTE de implementar.

    Mientras no exista, cualquier operación que necesite validar usuarios
    responde 501 (PendingFeatureError).
    """

    def is_active_user(self, user_id: UUID) -> bool:
        raise PendingFeatureError(
            "Integration with the Users microservice is not implemented yet"
        )

        # Implementación prevista (HTTP hacia el servicio Users, con timeout y
        # URL tomada de configuración, p. ej. USERS_SERVICE_URL):
        #
        #   response = httpx.get(f"{base_url}/users/{user_id}", timeout=2.0)
        #   if response.status_code == 404:
        #       return False
        #   response.raise_for_status()
        #   return response.json()["is_active"]
