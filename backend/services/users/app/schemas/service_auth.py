from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel


class ServiceTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    scope: str


class UserStatus(BaseModel):
    """Lo mínimo que otros servicios necesitan saber de un usuario (sin datos personales)."""

    id: uuid.UUID
    is_active: bool
