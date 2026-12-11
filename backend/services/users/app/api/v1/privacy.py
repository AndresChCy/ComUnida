"""Supresión de datos personales (Ley 21.719).

* Titular (cualquier usuario autenticado): solo puede SOLICITAR la supresión de su propia
  cuenta y consultar el estado. Nunca ejecuta el borrado.
* Oficial de protección de datos (rol ``data-protection-officer``): registra, prorroga,
  rechaza (fundadamente) y EJECUTA. Superusuario sin ese rol NO puede.
* Feed (oficial o ``erasure-feed-reader``): lista de usuarios ya suprimidos, para que los
  demás microservicios eliminen sus propios datos.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, status

from app.auth.dependencies import current_active_user
from app.core.rate_limit import enforce_step_up_limit
from app.dependencies.permissions import (
    require_erasure_feed_access,
    require_privacy_officer,
)
from app.dependencies.services import get_erasure_service
from app.models.erasure import DataErasureRequest
from app.models.user import User
from app.schemas.privacy import (
    ErasureFeedItem,
    ErasureRequestPublic,
    ErasureRequestRead,
    ExecuteErasure,
    ExtendRequest,
    OfficerErasureRequestCreate,
    RejectRequest,
    SelfErasureRequestCreate,
)
from app.schemas.user import Page
from app.services.erasure_service import ErasureService

# ----------------------------------------------------------------------- titular
me_router = APIRouter(prefix="/users/me/erasure-requests", tags=["privacy: titular"])


@me_router.post(
    "", response_model=ErasureRequestPublic, status_code=status.HTTP_202_ACCEPTED
)
async def request_my_erasure(
    data: SelfErasureRequestCreate,
    request: Request,
    user: User = Depends(current_active_user),
    service: ErasureService = Depends(get_erasure_service),
) -> DataErasureRequest:
    """Solicita la supresión de MI cuenta. No borra nada: abre una solicitud (plazo 30 días)."""
    enforce_step_up_limit(request, user.id)
    return await service.request_self(user, data)


@me_router.get("", response_model=list[ErasureRequestPublic])
async def list_my_erasure_requests(
    user: User = Depends(current_active_user),
    service: ErasureService = Depends(get_erasure_service),
) -> Sequence[DataErasureRequest]:
    return await service.list_for_subject(user)


# ----------------------------------------------------------------------- oficial
router = APIRouter(prefix="/privacy", tags=["privacy: oficial de protección de datos"])


@router.post(
    "/erasure-requests",
    response_model=ErasureRequestRead,
    status_code=status.HTTP_201_CREATED,
)
async def register_erasure_request(
    data: OfficerErasureRequestCreate,
    officer: User = Depends(require_privacy_officer),
    service: ErasureService = Depends(get_erasure_service),
) -> DataErasureRequest:
    return await service.register_for_subject(officer, data)


@router.get("/erasure-requests", response_model=Page[ErasureRequestRead])
async def list_erasure_requests(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status_filter: str | None = Query(
        None, alias="status", pattern="^(pending|completed|rejected)$"
    ),
    overdue: bool = Query(False, description="Solo pendientes con plazo vencido"),
    _: User = Depends(require_privacy_officer),
    service: ErasureService = Depends(get_erasure_service),
) -> Page[ErasureRequestRead]:
    items, total = await service.list(
        limit=limit, offset=offset, status=status_filter, overdue=overdue
    )
    return Page[ErasureRequestRead](
        items=[ErasureRequestRead.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/erasure-requests/{request_id}", response_model=ErasureRequestRead)
async def get_erasure_request(
    request_id: uuid.UUID,
    _: User = Depends(require_privacy_officer),
    service: ErasureService = Depends(get_erasure_service),
) -> DataErasureRequest:
    return await service.get(request_id)


@router.post("/erasure-requests/{request_id}/extend", response_model=ErasureRequestRead)
async def extend_erasure_request(
    request_id: uuid.UUID,
    data: ExtendRequest,
    officer: User = Depends(require_privacy_officer),
    service: ErasureService = Depends(get_erasure_service),
) -> DataErasureRequest:
    return await service.extend(officer, request_id, data)


@router.post("/erasure-requests/{request_id}/reject", response_model=ErasureRequestRead)
async def reject_erasure_request(
    request_id: uuid.UUID,
    data: RejectRequest,
    officer: User = Depends(require_privacy_officer),
    service: ErasureService = Depends(get_erasure_service),
) -> DataErasureRequest:
    return await service.reject(officer, request_id, data)


@router.post(
    "/erasure-requests/{request_id}/execute", response_model=ErasureRequestRead
)
async def execute_erasure(
    request_id: uuid.UUID,
    data: ExecuteErasure,
    request: Request,
    officer: User = Depends(require_privacy_officer),
    service: ErasureService = Depends(get_erasure_service),
) -> DataErasureRequest:
    """IRREVERSIBLE. Elimina definitivamente los datos del titular."""
    enforce_step_up_limit(request, officer.id)
    return await service.execute(officer, request_id, data)


# ----------------------------------------------------------------------- feed
@router.get("/erasures", response_model=list[ErasureFeedItem])
async def erasure_feed(
    since: datetime | None = Query(
        None, description="Inclusivo; los consumidores deben ser idempotentes"
    ),
    limit: int = Query(100, ge=1, le=500),
    _: None = Depends(require_erasure_feed_access),
    service: ErasureService = Depends(get_erasure_service),
) -> list[ErasureFeedItem]:
    """Usuarios cuyos datos ya fueron suprimidos aquí. Cada microservicio debe borrar los suyos."""
    items = await service.feed(since=since, limit=limit)
    return [
        ErasureFeedItem(
            request_id=i.id,
            user_id=i.subject_user_id,
            completed_at=i.resolved_at,  # type: ignore[arg-type]
        )
        for i in items
    ]
