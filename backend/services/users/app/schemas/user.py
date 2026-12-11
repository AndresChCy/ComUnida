from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Annotated, Generic, TypeVar

from fastapi_users import schemas as fu_schemas
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

from app.core.rut import normalize_rut
from app.schemas.role import RoleSummary

_PHONE_STRIP_RE = re.compile(r"[\s().-]")
_PHONE_RE = re.compile(r"^\+?\d{8,15}$")


def _normalize_email(value: str) -> str:
    return value.strip().lower()


def _normalize_phone(value: str) -> str:
    cleaned = _PHONE_STRIP_RE.sub("", value)
    if not _PHONE_RE.match(cleaned):
        raise ValueError("Teléfono inválido (8-15 dígitos, opcional prefijo +)")
    return cleaned


def _validate_rut(value: str) -> str:
    return normalize_rut(value)


Email = Annotated[EmailStr, AfterValidator(_normalize_email)]
Rut = Annotated[str, Field(max_length=16), AfterValidator(_validate_rut)]
Phone = Annotated[str, Field(max_length=30), AfterValidator(_normalize_phone)]
Name = Annotated[str, Field(min_length=1, max_length=100)]
Password = Annotated[
    str, Field(min_length=1, max_length=128)
]  # reglas finas en el UserManager


class _Stripped(BaseModel):
    @field_validator("first_name", "last_name", mode="before", check_fields=False)
    @classmethod
    def _strip_names(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
class UserRead(fu_schemas.BaseUser[uuid.UUID]):
    """Perfil completo. Solo para el propio usuario y administradores (incluye RUT)."""

    rut: str
    first_name: str
    last_name: str
    phone: str | None = None
    created_at: datetime
    updated_at: datetime
    roles: list[RoleSummary] = []


class UserPublic(BaseModel):
    """Respuesta del registro (endpoint público): SIN RUT, teléfono ni flags privilegiados."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    first_name: str
    last_name: str
    is_active: bool
    is_verified: bool


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------
class UserCreate(_Stripped, fu_schemas.BaseUserCreate):
    email: Email  # type: ignore[assignment]
    password: Password
    rut: Rut
    first_name: Name
    last_name: Name
    phone: Phone | None = None


class UserUpdate(_Stripped, fu_schemas.CreateUpdateDictModel):
    """Actualización del PROPIO perfil. No contiene (y rechaza) campos privilegiados
    como ``is_superuser``, ``is_active``, ``is_verified`` ni ``rut``."""

    model_config = ConfigDict(extra="forbid")

    email: Email | None = None
    password: Password | None = None
    first_name: Name | None = None
    last_name: Name | None = None
    phone: Phone | None = None


class AdminUserUpdate(UserUpdate):
    """Actualización por un administrador."""

    rut: Rut | None = None
    is_active: bool | None = None
    is_verified: bool | None = None
    is_superuser: bool | None = None


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int
