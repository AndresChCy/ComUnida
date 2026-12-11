from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from uuid import UUID

from app.modules.communities.models.community import (
    Community,
    CommunityMember,
    MembershipStatus,
)
from app.modules.communities.repositories import community_repository
from app.modules.communities.roles import CommunityRole
from app.modules.communities.schemas.community import CommunityCreate, MemberCreate
from app.shared.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.shared.users_client import UsersClient


def get_communities(db: Session):
    return community_repository.get_all(db)


def get_community(db: Session, community_id: UUID):
    return community_repository.get_by_id(db, community_id)


# `users` es el cliente del microservicio Users (app.shared.users_client);
# se recibe por parámetro para no construir nada externo aquí.

def create_community(db: Session, users: UsersClient, data: CommunityCreate):
    if not users.is_active_user(data.created_by):
        raise NotFoundError("User not found")

    community = Community(
        name=data.name,
        description=data.description,
        location=data.location,
        created_by=data.created_by
    )

    # El creador queda como ADMIN dentro de la misma transacción.
    return community_repository.create_with_admin(
        db, community, data.created_by
    )


def list_members(db: Session, community_id: UUID):
    if community_repository.get_by_id(db, community_id) is None:
        raise NotFoundError("Community not found")

    return community_repository.list_members(db, community_id)


def add_member(
    db: Session,
    users: UsersClient,
    community_id: UUID,
    data: MemberCreate
):
    if community_repository.get_by_id(db, community_id) is None:
        raise NotFoundError("Community not found")

    actor = community_repository.get_active_membership(
        db, data.acting_user_id, community_id
    )
    if actor is None or actor.role != CommunityRole.ADMIN:
        raise PermissionDeniedError("Only community admins can add members")

    # El JWT del admin puede seguir siendo válido tras desactivarlo: se confirma con Users.
    if not users.is_active_user(data.acting_user_id):
        raise NotFoundError("User not found")

    if not users.is_active_user(data.user_id):
        raise NotFoundError("User not found")

    if community_repository.get_membership(db, data.user_id, community_id):
        raise ConflictError("User already belongs to this community")

    member = CommunityMember(
        user_id=data.user_id,
        community_id=community_id,
        role=data.role,
        status=MembershipStatus.ACTIVE
    )

    try:
        return community_repository.add_member(db, member)
    except IntegrityError as exc:
        # Dos altas simultáneas: gana la restricción única.
        raise ConflictError("User already belongs to this community") from exc


def get_user_communities(db: Session, users: UsersClient, user_id: UUID):
    if not users.is_active_user(user_id):
        raise NotFoundError("User not found")

    return community_repository.list_by_user(db, user_id)


# Consultas de membresía que usa CommunitiesPublic (public.py).

def is_member(db: Session, user_id: UUID, community_id: UUID) -> bool:
    return community_repository.get_active_membership(
        db, user_id, community_id
    ) is not None


def has_role(
    db: Session,
    user_id: UUID,
    community_id: UUID,
    role: CommunityRole
) -> bool:
    membership = community_repository.get_active_membership(
        db, user_id, community_id
    )

    return membership is not None and membership.role == role


def erase_user_data(db: Session, user_id: UUID) -> dict[str, int]:
    """Elimina los vínculos del usuario con comunidades (membresías y autoría)."""
    return community_repository.erase_user(db, user_id)
