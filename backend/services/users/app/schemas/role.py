from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints


def _normalize_role_name(value: object) -> object:
    # Se normaliza ANTES de validar el patrón (StringConstraints valida el valor original).
    return value.strip().lower() if isinstance(value, str) else value


RoleName = Annotated[
    str,
    BeforeValidator(_normalize_role_name),
    StringConstraints(pattern=r"^[a-z][a-z0-9_-]{1,49}$"),
]


class RoleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: RoleName
    description: str | None = Field(default=None, max_length=255)


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: RoleName | None = None
    description: str | None = Field(default=None, max_length=255)


class RoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class RoleSummary(BaseModel):
    """Forma reducida de un rol embebida en el usuario."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
