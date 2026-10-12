import uuid
from typing import cast

from fastapi import APIRouter, status

from app.api.deps import FileStorageDep, Organizer, SessionDep
from app.api.schemas.campaign import CampaignCreate, CampaignRead, CampaignUpdate, CriteriaReplace
from app.dto.campaign import CampaignData, CampaignPatch, CriterionData
from app.services import campaign as campaign_service

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_campaign(
    body: CampaignCreate, session: SessionDep, organizer: Organizer
) -> CampaignRead:
    campaign = await campaign_service.create_campaign(
        session, organizer, CampaignData(**body.model_dump())
    )
    return CampaignRead.model_validate(campaign)


@router.get("")
async def list_campaigns(session: SessionDep, organizer: Organizer) -> list[CampaignRead]:
    campaigns = await campaign_service.list_campaigns(session, organizer)
    return [CampaignRead.model_validate(campaign) for campaign in campaigns]


@router.get("/{campaign_id}")
async def get_campaign(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer
) -> CampaignRead:
    campaign = await campaign_service.get_owned_campaign(session, organizer, campaign_id)
    return CampaignRead.model_validate(campaign)


@router.patch("/{campaign_id}")
async def update_campaign(
    campaign_id: uuid.UUID, body: CampaignUpdate, session: SessionDep, organizer: Organizer
) -> CampaignRead:
    # null имеет смысл только для описания («очистить»); для остальных полей — «не менять».
    changes = {
        field: value
        for field, value in body.model_dump(exclude_unset=True).items()
        if value is not None or field == "description"
    }
    campaign = await campaign_service.update_campaign(
        session, organizer, campaign_id, cast(CampaignPatch, changes)
    )
    return CampaignRead.model_validate(campaign)


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_campaign(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer, storage: FileStorageDep
) -> None:
    await campaign_service.delete_campaign(session, organizer, campaign_id, storage)


@router.put("/{campaign_id}/criteria")
async def replace_criteria(
    campaign_id: uuid.UUID, body: CriteriaReplace, session: SessionDep, organizer: Organizer
) -> CampaignRead:
    criteria = [CriterionData(**item.model_dump()) for item in body.criteria]
    campaign = await campaign_service.replace_criteria(session, organizer, campaign_id, criteria)
    return CampaignRead.model_validate(campaign)


@router.post("/{campaign_id}/start")
async def start_campaign(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer
) -> CampaignRead:
    campaign = await campaign_service.start_campaign(session, organizer, campaign_id)
    return CampaignRead.model_validate(campaign)


@router.post("/{campaign_id}/finish")
async def finish_campaign(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer
) -> CampaignRead:
    campaign = await campaign_service.finish_campaign(session, organizer, campaign_id)
    return CampaignRead.model_validate(campaign)
