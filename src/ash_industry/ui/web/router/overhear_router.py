"""[ui] 곁에서 듣기 REST: 하려던 말 목록과 맞음, 틀림 표시."""

from datetime import datetime
from fastapi import APIRouter
from dataclasses import asdict
from typing import Any, Literal
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from ash_industry.voice.overhear_gate import speak_gate
from ash_industry.ui.web.web_state import WebState

SHOWN = 20


class MarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mark: Literal["right", "wrong"] | None


class RuleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: Literal["active", "off"]


def build_overhear_router(state: WebState) -> APIRouter:
    router = APIRouter(tags=["voice"])

    def summary() -> dict[str, Any]:
        store = state.overhear_store
        gate = speak_gate(store.recent() if store is not None else [], datetime.now().astimezone())
        return {
            "available": state.overhear is not None,
            "enabled": state.overhear is not None and state.settings.voice.overhear_enabled,
            "items": [item.model_dump() for item in store.recent(SHOWN)] if store is not None else [],
            "counts": store.counts() if store is not None else {"right": 0, "wrong": 0},
            "rules": [rule.model_dump() for rule in state.overhear_rules.shown()] if state.overhear_rules else [],
            "speak": {"enabled": state.settings.voice.overhear_speak, "unlocked": gate.unlocked, **asdict(gate)},
        }

    @router.get(
        "/api/voice/overhear",
        summary="곁에서 듣기 기록",
        description="하려던 말을 새것부터 20개, 누른 표시의 수, 말하기의 잠금 상태와 함께 준다. 들은 대화는 없다.",
    )
    async def overheard() -> dict[str, Any]:
        return summary()

    @router.put(
        "/api/voice/overhear/{item_id}",
        summary="맞음, 틀림 표시",
        description="null 이면 표시를 지운다. 같은 값을 다시 보내도 같다.",
        response_model=None,
        responses={404: {"content": {"application/json": {"example": {"error": "unknown suggestion"}}}}},
    )
    async def mark(item_id: str, body: MarkRequest) -> dict[str, Any] | JSONResponse:
        if state.overhear_store is None or not state.overhear_store.mark(item_id, body.mark):
            return JSONResponse({"error": "unknown suggestion"}, status_code=404)
        if state.overhear_rules is not None:
            state.overhear_rules.review()
        return summary()

    @router.put(
        "/api/voice/overhear/rules/{rule_id}",
        summary="말하지 않을 것의 규칙 승인",
        description="active 면 쓰기 시작하고 off 면 버리거나 되돌린다. 같은 값을 다시 보내도 같다.",
        response_model=None,
        responses={404: {"content": {"application/json": {"example": {"error": "unknown rule"}}}}},
    )
    async def decide_rule(rule_id: str, body: RuleRequest) -> dict[str, Any] | JSONResponse:
        if state.overhear_rules is None or not state.overhear_rules.decide(rule_id, body.state):
            return JSONResponse({"error": "unknown rule"}, status_code=404)
        return summary()

    return router
