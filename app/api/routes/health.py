from fastapi import APIRouter

from app.api.deps import SessionDep
from app.api.schemas.health import HealthRead
from app.services.health import check_database

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(session: SessionDep) -> HealthRead:
    database_ok = await check_database(session)
    return HealthRead(database="ok" if database_ok else "unavailable")
