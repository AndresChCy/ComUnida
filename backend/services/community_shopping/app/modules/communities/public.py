"""Interfaz pública del módulo Communities.

Es lo único de Communities que otros módulos (Orders) pueden importar.
Delega siempre en los services del módulo (nunca en sus repositories).
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.communities.roles import CommunityRole
from app.modules.communities.services import community_service

# CommunityRole forma parte del contrato público (lo usa Orders).
__all__ = ["CommunitiesPublic", "CommunityRole"]


class CommunitiesPublic:
    def __init__(self, db: Session) -> None:
        self._db = db

    def community_exists(self, community_id: UUID) -> bool:
        """True si la comunidad existe y está activa."""
        return community_service.get_community(self._db, community_id) is not None

    def is_member(self, user_id: UUID, community_id: UUID) -> bool:
        """True si el usuario es miembro ACTIVO de la comunidad."""
        return community_service.is_member(self._db, user_id, community_id)

    def has_role(
        self,
        user_id: UUID,
        community_id: UUID,
        role: CommunityRole
    ) -> bool:
        """True si el usuario es miembro activo con ese rol."""
        return community_service.has_role(
            self._db, user_id, community_id, role
        )

    def erase_user_data(self, user_id: UUID) -> dict[str, int]:
        """Desvincula al usuario (supresión de datos, Ley 21.719). Idempotente."""
        return community_service.erase_user_data(self._db, user_id)
