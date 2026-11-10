
from sqlalchemy.orm import Session

from src.models.community import Community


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
