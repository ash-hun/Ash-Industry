"""[effector] effector 의 HTTP. 도구 목록, token 을 검사한 실행, 실행 중인 호출의 취소."""

import asyncio
from typing import Any
from fastapi import FastAPI, Request
from pydantic import BaseModel, Field
from fastapi.responses import JSONResponse

from ash_industry.core.policy.capability import CapabilityError, CapabilityVerifier
from ash_industry.core.tools.tools_registry import ToolRegistry
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)


class RunRequest(BaseModel):
    call_id: str = Field(min_length=1, max_length=128)
    tool: str = Field(min_length=1, max_length=64)
    params: dict[str, Any]
    capability: str = Field(min_length=1, max_length=4096)


def tool_specs(registry: ToolRegistry) -> list[dict[str, Any]]:
    """백엔드가 같은 이름과 스키마로 원격 도구를 등록하게 하는 목록. 순수 함수."""
    return [
        {"name": t.name, "description": t.description, "parameters": t.parameters, "execution_mode": t.execution_mode}
        for t in registry.list_all()
    ]


class EffectorService:
    """token 이 맞는 호출만 돌리고, call_id 로 돌고 있는 호출의 signal 을 세운다."""

    def __init__(self, registry: ToolRegistry, verifier: CapabilityVerifier) -> None:
        self._registry = registry
        self._verifier = verifier
        self._running: dict[str, asyncio.Event] = {}

    def specs(self) -> list[dict[str, Any]]:
        return tool_specs(self._registry)

    async def run(self, req: RunRequest) -> dict[str, Any]:
        """검증에 실패하면 CapabilityError. 도구의 오류는 레지스트리가 오류 결과로 바꾼다."""
        token = self._verifier.verify(req.capability, req.tool, req.params)
        signal = asyncio.Event()
        self._running[req.call_id] = signal
        try:
            result = await self._registry.execute(req.call_id, req.tool, req.params, signal)
        finally:
            self._running.pop(req.call_id, None)
        logger.info(f"[Effector] {token.agent} {req.tool} {'error' if result.is_error else 'ok'}")
        return result.model_dump(mode="json")

    def cancel(self, call_id: str) -> bool:
        signal = self._running.get(call_id)
        if signal is None:
            return False
        signal.set()
        return True


def _bearer(request: Request) -> str | None:
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    return value.strip() if scheme.lower() == "bearer" and value.strip() else None


def build_effector_app(service: EffectorService, access_key: str = "") -> FastAPI:
    app = FastAPI(title="Ash Industry Effector", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def check_key(request: Request, call_next: Any) -> Any:
        # token 이 실행 권한이고 이 키는 목록 조회와 취소까지 망 안의 다른 컨테이너에게서 막는다. 비우면 검사하지 않는다
        if access_key and _bearer(request) != access_key:
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/tools")
    async def tools() -> list[dict[str, Any]]:
        return service.specs()

    @app.post("/run")
    async def run(req: RunRequest) -> Any:
        try:
            return await service.run(req)
        except CapabilityError as exc:
            logger.info(f"[Effector] refused {req.tool}: {exc.reason}")
            return JSONResponse({"error": exc.reason}, status_code=403)

    @app.delete("/run/{call_id}")
    async def cancel(call_id: str) -> Any:
        if not service.cancel(call_id):
            return JSONResponse({"error": "not running"}, status_code=404)
        return {"cancelled": call_id}

    return app
