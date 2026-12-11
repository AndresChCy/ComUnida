from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    email: str = Field(min_length=3, max_length=254)
    rut: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=300)


class SupplierUpdate(BaseModel):
    """Actualización parcial: solo se aplican los campos enviados.

    Enviar un opcional como `null` lo borra. `extra="forbid"` rechaza campos
    desconocidos en lugar de ignorarlos en silencio.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=150)
    email: str | None = Field(default=None, max_length=254)
    rut: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None


class SupplierResponse(BaseModel):
    id: UUID
    name: str
    rut: str | None
    email: str
    phone: str | None
    address: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
