
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.communities.models.community import (
    Community,
    CommunityMember,
    MembershipStatus,
)
from app.modules.communities.roles import CommunityRole


def get_all(db: Session):
    return (
        db.query(Community)
        .filter(Community.is_active == True)
        .all()
    )


def get_by_id(db: Session, community_id):
    return db.query(Community).filter(
        Community.id == community_id,
        Community.is_active == True
    ).first()


def create(db: Session, community: Community):
    db.add(community)
    db.commit()
    db.refresh(community)

    return community


# --- Membresías ------------------------------------------------------------

def get_active_membership(db: Session, user_id, community_id):
    return db.query(CommunityMember).filter(
        CommunityMember.user_id == user_id,
        CommunityMember.community_id == community_id,
        CommunityMember.status == MembershipStatus.ACTIVE
    ).first()


def get_membership(db: Session, user_id, community_id):
    # Cualquier estado: sirve para detectar duplicados.
    return db.query(CommunityMember).filter(
        CommunityMember.user_id == user_id,
        CommunityMember.community_id == community_id
    ).first()


def list_members(db: Session, community_id):
    return (
        db.query(CommunityMember)
        .filter(CommunityMember.community_id == community_id)
        .order_by(CommunityMember.joined_at)
        .all()
    )


def list_by_user(db: Session, user_id):
    return (
        db.query(Community)
        .join(CommunityMember, CommunityMember.community_id == Community.id)
        .filter(
            CommunityMember.user_id == user_id,
            CommunityMember.status == MembershipStatus.ACTIVE,
            Community.is_active == True
        )
        .order_by(Community.name)
        .all()
    )


def create_with_admin(db: Session, community: Community, admin_user_id):
    # Comunidad + membresía ADMIN del creador en UNA sola transacción.
    db.add(community)
    db.flush()   # asigna community.id (autoflush está desactivado)
    db.add(CommunityMember(
        user_id=admin_user_id,
        community_id=community.id,
        role=CommunityRole.ADMIN,
        status=MembershipStatus.ACTIVE
    ))
    db.commit()
    db.refresh(community)

    return community


def add_member(db: Session, member: CommunityMember):
    db.add(member)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise

    db.refresh(member)

    return member


# --- Supresión de datos de un usuario (Ley 21.719) ---------------------------

def erase_user(db: Session, user_id) -> dict[str, int]:
    """Desvincula al usuario de las comunidades. Idempotente; hace commit."""
    memberships = db.query(CommunityMember).filter(
        CommunityMember.user_id == user_id
    ).delete(synchronize_session=False)

    communities = db.query(Community).filter(
        Community.created_by == user_id
    ).update({Community.created_by: None}, synchronize_session=False)

    db.commit()

    return {"memberships_removed": memberships, "communities_unlinked": communities}
