"""Registro, login/logout, recuperación de contraseña y verificación de correo.

Todo lo resuelve FastAPI Users; aquí solo se compone con los esquemas del servicio.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.backend import auth_backend
from app.auth.dependencies import fastapi_users
from app.core.config import Settings
from app.core.exceptions import DomainError
from app.core.rate_limit import auth_rate_limit
from app.core.service_auth import issue_service_token
from app.db.database import get_async_session
from app.schemas.service_auth import ServiceTokenResponse
from app.schemas.user import UserCreate, UserPublic
from app.services import service_client_service


def build_auth_router(settings: Settings) -> APIRouter:
    router = APIRouter(
        prefix="/auth", tags=["auth"], dependencies=[Depends(auth_rate_limit)]
    )
    router.include_router(
        fastapi_users.get_auth_router(
            auth_backend, requires_verification=settings.REQUIRE_EMAIL_VERIFICATION
        )
    )
    router.include_router(fastapi_users.get_register_router(UserPublic, UserCreate))
    router.include_router(fastapi_users.get_reset_password_router())
    router.include_router(fastapi_users.get_verify_router(UserPublic))

    @router.post("/service-token", response_model=ServiceTokenResponse, tags=["auth"])
    async def service_token(
        request: Request,
        grant_type: Annotated[str, Form()],
        client_id: Annotated[str, Form()],
        client_secret: Annotated[str, Form()],
        scope: Annotated[str | None, Form()] = None,
        session: AsyncSession = Depends(get_async_session),
    ) -> ServiceTokenResponse:
        """OAuth2 *client credentials* para microservicios (no para usuarios finales)."""
        if grant_type != "client_credentials":
            raise DomainError("UNSUPPORTED_GRANT_TYPE")
        client, scopes = await service_client_service.authenticate(
            session, client_id.strip().lower(), client_secret, scope
        )
        token, expires_in = issue_service_token(
            request.app.state.settings, client.id, scopes
        )
        return ServiceTokenResponse(
            access_token=token, expires_in=expires_in, scope=" ".join(scopes)
        )

    return router
