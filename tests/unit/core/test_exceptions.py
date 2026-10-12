from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.errors import register_exception_handlers
from app.core.exceptions import Conflict, NotFound


def test_domain_exceptions_do_not_depend_on_fastapi() -> None:
    import app.core.exceptions as exceptions

    assert not any(name in vars(exceptions) for name in ("FastAPI", "Request", "JSONResponse"))


def _app_raising(exc: Exception) -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise exc

    return app


async def _get_boom(exc: Exception):
    transport = ASGITransport(app=_app_raising(exc))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/boom")


async def test_app_error_maps_to_status_and_detail() -> None:
    response = await _get_boom(Conflict("занято"))

    assert response.status_code == 409
    assert response.json() == {"detail": "занято"}


async def test_not_found_maps_to_404() -> None:
    response = await _get_boom(NotFound("кампания не найдена"))

    assert response.status_code == 404
    assert response.json() == {"detail": "кампания не найдена"}
