from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class BodySizeLimitMiddleware:
    """Отклоняет запросы с заявленным телом больше лимита — до разбора multipart и авторизации.

    Проверяется заголовок Content-Length; запросы без него (chunked) ограничивает reverse proxy,
    а точный лимит файла — хранилище.
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            declared = headers.get(b"content-length", b"0")
            if declared.isdigit() and int(declared) > self._max_bytes:
                response = JSONResponse(
                    status_code=413, content={"detail": "Тело запроса слишком большое"}
                )
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)
