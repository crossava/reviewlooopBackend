"""ORM-модели. Импортируй сюда каждую модель — Alembic собирает metadata отсюда."""

from app.models.assignment import Assignment
from app.models.base import Base
from app.models.campaign import Campaign
from app.models.campaign_member import CampaignMember
from app.models.criterion import Criterion
from app.models.feedback import Feedback
from app.models.feedback_score import FeedbackScore
from app.models.reviewer import Reviewer
from app.models.work import Work

__all__ = [
    "Assignment",
    "Base",
    "Campaign",
    "CampaignMember",
    "Criterion",
    "Feedback",
    "FeedbackScore",
    "Reviewer",
    "Work",
]
