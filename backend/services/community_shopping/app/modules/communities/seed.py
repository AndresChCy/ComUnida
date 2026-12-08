"""Datos de demostración para desarrollo local."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.communities.models.community import Community, CommunityMember, MembershipStatus
from app.modules.communities.roles import CommunityRole
from app.shared.config import get_settings


def seed_communities(db: Session):
    settings = get_settings()
    admin_id = UUID(settings.demo_admin_user_id)
    member_id = UUID(settings.demo_member_user_id)

    if db.query(Community).count() == 0:
        communities = [
            Community(
                name="Comunidad Centro",
                description="Vecinos que coordinan compras comunitarias.",
                location="Concepción",
                created_by=admin_id,
            ),
            Community(
                name="Comunidad Universitaria",
                description="Compras compartidas para residentes del sector universitario.",
                location="Concepción",
                created_by=admin_id,
            ),
            Community(
                name="Lorenzo Arenas",
                description="Comunidad de vecinos de Lorenzo Arenas.",
                location="Concepción",
                created_by=admin_id,
            ),
            Community(
                name="San Pedro de la Paz",
                description="Comunidad de vecinos de San Pedro de la Paz.",
                location="San Pedro de la Paz",
                created_by=admin_id,
            ),
        ]
        db.add_all(communities)
        db.flush()
        for community in communities:
            db.add_all([
                CommunityMember(user_id=admin_id, community_id=community.id,
                                role=CommunityRole.ADMIN, status=MembershipStatus.ACTIVE),
                CommunityMember(user_id=member_id, community_id=community.id,
                                role=CommunityRole.MEMBER, status=MembershipStatus.ACTIVE),
            ])
        db.commit()
