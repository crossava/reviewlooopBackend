from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from app.api.middleware import BodySizeLimitMiddleware


def _app(max_bytes: int) -> FastAPI:
    app = FastAPI()
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=max_bytes)

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    return app


async def _post(max_bytes: int, body: bytes):
    transport = ASGITransport(app=_app(max_bytes))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/echo", content=body)


async def test_body_within_limit_passes() -> None:
    response = await _post(100, b"x" * 100)

    assert response.status_code == 200
    assert response.json() == {"size": 100}


async def test_declared_body_over_limit_is_413_before_handler_runs() -> None:
    response = await _post(100, b"x" * 101)

    assert response.status_code == 413
    assert response.json() == {"detail": "Тело запроса слишком большое"}
