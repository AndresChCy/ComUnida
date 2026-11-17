import uuid
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.communities.roles import CommunityRole
from app.shared.database import Base


def _utcnow() -> datetime:
    # Misma fecha UTC "naive" que devolvía datetime.utcnow() (deprecado en
    # Python 3.12): la columna es DateTime sin zona horaria.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Community(Base):
    __tablename__ = "communities"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # Es la "dirección" de la comunidad.
    location: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_utcnow,
        nullable=False
    )

    # Referencia lógica al microservicio Users: UUID sin clave foránea.
    # Nulo en las comunidades sembradas, que no tienen creador.
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )


class MembershipStatus(StrEnum):
    ACTIVE = "ACTIVE"
    PENDING = "PENDING"
    REMOVED = "REMOVED"


class CommunityMember(Base):
    """Relación usuario <-> comunidad (un usuario, una sola membresía por comunidad)."""

    __tablename__ = "community_members"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "community_id",
            name="uq_community_members_user_community"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    # Referencia lógica al microservicio Users: UUID sin clave foránea.
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True
    )

    community_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("communities.id"),
        nullable=False,
        index=True
    )

    role: Mapped[CommunityRole] = mapped_column(
        Enum(
            CommunityRole,
            name="community_role",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=CommunityRole.MEMBER,
        nullable=False
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    status: Mapped[MembershipStatus] = mapped_column(
        Enum(
            MembershipStatus,
            name="membership_status",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=MembershipStatus.ACTIVE,
        nullable=False
    )
