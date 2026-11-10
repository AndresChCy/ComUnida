from sqlalchemy.orm import Session
from uuid import UUID

from src.repositories import community_repository


def get_communities(db: Session):
    return community_repository.get_all(db)


def get_community(db: Session, community_id: UUID):
    return community_repository.get_by_id(db, community_id)