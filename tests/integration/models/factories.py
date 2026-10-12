from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import CampaignMode, FeedbackKind, Role, WorkKind
from app.models import (
    Assignment,
    Campaign,
    CampaignMember,
    Criterion,
    Feedback,
    FeedbackScore,
    Reviewer,
    Work,
)


@dataclass
class Graph:
    organizer: Reviewer
    campaign: Campaign
    criterion: Criterion
    member: CampaignMember
    author: CampaignMember
    work: Work
    assignment: Assignment
    feedback: Feedback
    score: FeedbackScore


async def make_graph(session: AsyncSession) -> Graph:
    """Минимальный связный набор: кампания с критерием, работой, выдачей и фидбеком."""
    organizer = Reviewer(display_name="Организатор", role=Role.ORGANIZER)
    session.add(organizer)
    await session.flush()

    campaign = Campaign(owner_id=organizer.id, title="Курсовые", mode=CampaignMode.P2P)
    session.add(campaign)
    await session.flush()

    criterion = Criterion(campaign_id=campaign.id, title="Полнота", position=0)
    member = CampaignMember(
        campaign_id=campaign.id, role=Role.STUDENT, display_name="Аня", invite_token="token-member"
    )
    author = CampaignMember(
        campaign_id=campaign.id, role=Role.STUDENT, display_name="Боря", invite_token="token-author"
    )
    session.add_all([criterion, member, author])
    await session.flush()

    work = Work(
        campaign_id=campaign.id,
        title="Отчёт",
        kind=WorkKind.URL,
        url="https://docs.google.com/document/d/1",
        author_member_id=author.id,
    )
    session.add(work)
    await session.flush()

    assignment = Assignment(campaign_id=campaign.id, work_id=work.id, member_id=member.id)
    session.add(assignment)
    await session.flush()

    feedback = Feedback(assignment_id=assignment.id, kind=FeedbackKind.TEXT, text="Хорошо")
    session.add(feedback)
    await session.flush()

    score = FeedbackScore(feedback_id=feedback.id, criterion_id=criterion.id, value=4)
    session.add(score)
    await session.flush()

    return Graph(
        organizer=organizer,
        campaign=campaign,
        criterion=criterion,
        member=member,
        author=author,
        work=work,
        assignment=assignment,
        feedback=feedback,
        score=score,
    )
