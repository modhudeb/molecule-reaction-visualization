"""API v1 router registry."""

from fastapi import APIRouter
from app.api.v1.endpoints import health, molecules, reactions

api_router = APIRouter()

api_router.include_router(health.router, tags=["Health & Capabilities"])
api_router.include_router(molecules.router, prefix="/molecules", tags=["Molecules"])
api_router.include_router(reactions.router, prefix="/reactions", tags=["Reactions"])
