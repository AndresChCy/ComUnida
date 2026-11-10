
from fastapi import APIRouter

from src.api.routes import communities


api_router = APIRouter()

api_router.include_router(communities.router)
