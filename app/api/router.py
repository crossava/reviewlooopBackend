from fastapi import APIRouter

from app.api.routes import (
    auth,
    campaigns,
    feedback,
    health,
    invites,
    queue,
    results,
    reviewers,
    works,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(campaigns.router)
api_router.include_router(reviewers.router)
api_router.include_router(invites.router)
api_router.include_router(queue.router)
api_router.include_router(feedback.router)
api_router.include_router(results.router)
api_router.include_router(works.router)
