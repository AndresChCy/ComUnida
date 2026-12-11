from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.core.privacy import RejectionGround

Note = Field(
    default=None, max_length=500, description="Sin datos personales innecesarios"
)


class SelfErasureRequestCreate(BaseModel):
    """El titular solicita la supresión de SU cuenta. Exige contraseña (re-autenticación)."""

    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=128)
    note: str | None = Note


class OfficerErasureRequestCreate(BaseModel):
    """El oficial registra una solicitud recibida por otro canal (correo, presencial...)."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    identity_verified: Literal[
        True
    ]  # el oficial atestigua que verificó la identidad del titular
    note: str | None = Note


class ExtendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=10, max_length=500)
    additional_days: int = Field(default=30, ge=1, le=30)


class RejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ground: RejectionGround
    justification: str = Field(
        min_length=10, max_length=1000, description="Se comunica al titular"
    )


class ExecuteErasure(BaseModel):
    """Acción IRREVERSIBLE. Exige confirmación explícita, re-autenticación y revisión documentada."""

    model_config = ConfigDict(extra="forbid")

    confirm_user_id: uuid.UUID
    password: str = Field(min_length=1, max_length=128)
    retention_review: str = Field(
        min_length=10,
        max_length=1000,
        description="Revisión de excepciones del art. 7 (obligación legal, reclamaciones, etc.). "
        "No incluya datos personales.",
    )


class ErasureRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_user_id: uuid.UUID
    status: str
    channel: str
    requested_by_user_id: uuid.UUID | None
    identity_verified: bool
    request_note: str | None
    created_at: datetime
    due_at: datetime
    extended: bool
    extension_reason: str | None
    resolved_at: datetime | None
    resolved_by_user_id: uuid.UUID | None
    rejection_ground: str | None
    resolution_note: str | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def overdue(self) -> bool:
        if self.status != "pending":
            return False
        due = self.due_at if self.due_at.tzinfo else self.due_at.replace(tzinfo=UTC)
        return due < datetime.now(UTC)


class ErasureRequestPublic(BaseModel):
    """Vista del propio titular: sin datos internos del oficial."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    created_at: datetime
    due_at: datetime
    extended: bool
    resolved_at: datetime | None
    rejection_ground: str | None
    resolution_note: str | None


class ErasureFeedItem(BaseModel):
    """Evento para que otros microservicios supriman SUS datos de ese usuario."""

    model_config = ConfigDict(from_attributes=True)

    request_id: uuid.UUID
    user_id: uuid.UUID
    completed_at: datetime
