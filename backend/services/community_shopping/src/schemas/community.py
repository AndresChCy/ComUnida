
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CommunityResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    location: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
