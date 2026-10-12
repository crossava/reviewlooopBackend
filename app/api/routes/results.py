import uuid

from fastapi import APIRouter, Response

from app.api.deps import Organizer, SessionDep
from app.api.schemas.results import ResultsRead
from app.services import results as results_service

router = APIRouter(tags=["results"])

_XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/campaigns/{campaign_id}/results")
async def campaign_results(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer
) -> ResultsRead:
    results = await results_service.get_results(session, organizer, campaign_id)
    return ResultsRead.from_results(results)


@router.get("/campaigns/{campaign_id}/results.xlsx")
async def campaign_results_xlsx(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer
) -> Response:
    content, file_name = await results_service.export_results_xlsx(session, organizer, campaign_id)
    return Response(
        content=content,
        media_type=_XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
