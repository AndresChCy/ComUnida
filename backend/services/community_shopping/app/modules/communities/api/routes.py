
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID

from app.dependencies import get_users_client
from app.shared.auth import Principal, ensure_self, get_principal, resolve_actor
from app.shared.database import get_db
from app.shared.schemas import error_responses
from app.shared.users_client import UsersClient
from app.modules.communities.schemas.community import (
    CommunityCreate,
    CommunityResponse,
    MemberCreate,
    MemberResponse,
)
from app.modules.communities.services import community_service


router = APIRouter(
    prefix="/communities",
    tags=["Communities"]
)

# GET /users/{user_id}/communities es una ruta de Communities pero cuelga de
# /users, por eso tiene su propio router (se incluye en app/main.py).
user_communities_router = APIRouter(tags=["Communities"])


@router.get(
    "/",
    response_model=list[CommunityResponse],
    operation_id="list_communities",
    summary="Listar las comunidades activas",
    responses=error_responses(401)
)
def list_communities(db: Session = Depends(get_db)):
    return community_service.get_communities(db)


@router.post(
    "/",
    response_model=CommunityResponse,
    status_code=201,
    operation_id="create_community",
    summary="Crear una comunidad",
    responses=error_responses(401, 403, 404, 503)
)
def create_community(
    data: CommunityCreate,
    db: Session = Depends(get_db),
    users: UsersClient = Depends(get_users_client),
    principal: Principal = Depends(get_principal)
):
    creator = resolve_actor(principal, data.created_by, "created_by")
    data = data.model_copy(update={"created_by": creator})

    return community_service.create_community(db, users, data)


@router.get(
    "/{community_id}",
    response_model=CommunityResponse,
    operation_id="get_community",
    summary="Obtener una comunidad",
    responses=error_responses(401, 404)
)
def get_community(
    community_id: UUID,
    db: Session = Depends(get_db)
):
    community = community_service.get_community(
        db,
        community_id
    )

    if community is None:
        raise HTTPException(
            status_code=404,
            detail="Community not found"
        )

    return community


@router.get(
    "/{community_id}/members",
    response_model=list[MemberResponse],
    operation_id="list_members",
    summary="Listar los miembros de una comunidad",
    responses=error_responses(401, 404)
)
def list_members(
    community_id: UUID,
    db: Session = Depends(get_db)
):
    return community_service.list_members(db, community_id)


@router.post(
    "/{community_id}/members",
    response_model=MemberResponse,
    status_code=201,
    operation_id="add_member",
    summary="Incorporar un miembro a la comunidad",
    responses=error_responses(401, 403, 404, 409, 503)
)
def add_member(
    community_id: UUID,
    data: MemberCreate,
    db: Session = Depends(get_db),
    users: UsersClient = Depends(get_users_client),
    principal: Principal = Depends(get_principal)
):
    actor = resolve_actor(principal, data.acting_user_id, "acting_user_id")
    data = data.model_copy(update={"acting_user_id": actor})

    return community_service.add_member(db, users, community_id, data)


@user_communities_router.get(
    "/users/{user_id}/communities",
    response_model=list[CommunityResponse],
    operation_id="list_user_communities",
    summary="Listar las comunidades de un usuario",
    description="Solo el propio usuario puede consultar sus comunidades (403 si no).",
    responses=error_responses(401, 403, 404, 503)
)
def list_user_communities(
    user_id: UUID,
    db: Session = Depends(get_db),
    users: UsersClient = Depends(get_users_client),
    principal: Principal = Depends(get_principal)
):
    ensure_self(principal, user_id)

    return community_service.get_user_communities(db, users, user_id)
