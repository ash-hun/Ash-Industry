"""[ui] Jarvis 가 조작 중인 Mac 창을 HUD 가 볼 수 있게 그림 한 장씩 내주는 REST."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ash_industry.app.desktop_live import DesktopLive
from ash_industry.ui.web.web_state import WebState

FRAME_EXAMPLE = {"state": "live", "app": "메모", "image": "/9j/4AAQSkZJRg..."}


def build_desktop_router(state: WebState, live: DesktopLive | None = None) -> APIRouter:
    router = APIRouter(tags=["desktop"])
    source = live or DesktopLive(state.settings.mcp_servers)
    router.add_event_handler("shutdown", source.close)

    @router.get(
        "/api/desktop/live",
        summary="조작 중인 창의 그림",
        description=(
            "Jarvis 가 앱을 조작하는 동안 그 창의 그림 한 장(base64 JPEG). state 가 live 일 때만 image 가 있다."
            " 화면을 바꾸지 않고 저장하지 않으며 모델에 보내지 않는다."
        ),
        responses={200: {"content": {"application/json": {"example": FRAME_EXAMPLE}}}},
    )
    async def get_live() -> JSONResponse:
        return JSONResponse(await source.frame(), headers={"cache-control": "no-store"})

    return router
