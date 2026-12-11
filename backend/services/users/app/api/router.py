from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import internal, privacy, roles, users
from app.api.v1.auth import build_auth_router
from app.core.config import Settings


def build_api_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    router.include_router(build_auth_router(settings))
    router.include_router(users.router)
    router.include_router(roles.router)
    router.include_router(privacy.me_router)
    router.include_router(privacy.router)
    router.include_router(internal.router)
    return router
