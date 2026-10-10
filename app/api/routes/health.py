from fastapi import APIRouter

from app.api.schemas.health import HealthRead

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> HealthRead:
    return HealthRead()
