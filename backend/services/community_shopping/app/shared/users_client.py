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



class DemoUsersClient:
    """Directorio local de usuarios ficticios para desarrollo.

    No autentica solicitudes: solo permite validar que los UUID de prueba
    existen. No debe habilitarse en producción.
    """

    def __init__(self, user_ids: set[UUID]) -> None:
        self._user_ids = user_ids

    def is_active_user(self, user_id: UUID) -> bool:
        return user_id in self._user_ids
