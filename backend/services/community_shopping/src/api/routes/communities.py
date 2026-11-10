
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from uuid import UUID

from src.database.connection import get_db
from src.schemas.community import CommunityResponse
from src.services import community_service


router = APIRouter(
    prefix="/communities",
    tags=["Communities"]
)


@router.get("/", response_model=list[CommunityResponse])
def list_communities(db: Session = Depends(get_db)):
    return community_service.get_communities(db)


@router.get("/{community_id}", response_model=CommunityResponse)
def get_community(
    community_id: UUID,
    db: Session = Depends(get_db)
):
    community = community_service.get_community(
        db,
        community_id
    )

    if community is None:
        raise HTTPException(
            status_code=404,
            detail="Community not found"
        )

    return community
