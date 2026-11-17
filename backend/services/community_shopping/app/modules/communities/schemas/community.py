
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.modules.communities.models.community import MembershipStatus
from app.modules.communities.roles import CommunityRole

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]

Location = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150),
]

Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2000),
]


class CommunityResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    location: str
    is_active: bool
    created_at: datetime
    created_by: UUID | None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CommunityCreate(BaseModel):
    name: Name
    description: Description | None = None
    location: Location          # es la "dirección" de la comunidad
    created_by: UUID


class MemberCreate(BaseModel):
    user_id: UUID
    acting_user_id: UUID        # quien invita; sin autenticación aún
    role: CommunityRole = CommunityRole.MEMBER


class MemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    community_id: UUID
    role: CommunityRole
    status: MembershipStatus
    joined_at: datetime

    model_config = ConfigDict(from_attributes=True)
