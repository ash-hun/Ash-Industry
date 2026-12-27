"""[ui] 음성 REST: 읽기 문구 wav 를 내주고, 본인 목소리를 등록하고 지운다."""

import base64
import binascii
from typing import Annotated
from fastapi import APIRouter, Path
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ash_industry.voice.speaker_service import EnrollError
from ash_industry.ui.web.web_state import WebState

PHRASE_NAME_DOC = "문구 이름. connected.voice.phrases 에 온 이름 중 하나"
# 5초 안팎의 녹음 하나. base64 로 2MB 면 무압축 wav 도 들어간다
SAMPLE_MAX_CHARS = 2_000_000


class VoiceprintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    samples: list[Annotated[str, StringConstraints(min_length=1, max_length=SAMPLE_MAX_CHARS)]] = Field(
        min_length=3, max_length=8, description="한 사람이 말한 녹음들(base64, webm 이나 wav)"
    )


class VoiceprintStatus(BaseModel):
    available: bool = Field(description="목소리 비교 모델이 있어 등록할 수 있는가")
    enrolled: bool = Field(description="등록한 목소리가 있는가")


def build_voice_router(state: WebState) -> APIRouter:
    router = APIRouter(tags=["voice"])

    @router.get(
        "/api/voice/phrases/{name}",
        summary="읽기 문구 wav",
        description=(
            "ASH_VOICE__PHRASES_DIR 의 phrases.json 에 있는 문구 하나의 wav."
            " 화면은 이벤트(도구 시작, Focus 전환, 웨이크워드 등)에 맞춰 합성 대신 이 파일을 재생한다."
        ),
        response_class=Response,
        responses={
            200: {"content": {"audio/wav": {}}},
            404: {"content": {"application/json": {"example": {"error": "unknown phrase: hello"}}}},
        },
    )
    async def phrase_audio(name: str = Path(description=PHRASE_NAME_DOC)) -> Response:
        wav = state.phrases.get(name)
        if wav is None:
            return JSONResponse({"error": f"unknown phrase: {name}"}, status_code=404)
        return FileResponse(wav, media_type="audio/wav")

    def status() -> VoiceprintStatus:
        return VoiceprintStatus(
            available=state.speaker is not None, enrolled=state.speaker is not None and state.speaker.enrolled
        )

    @router.get("/api/voice/voiceprint", summary="목소리 등록 상태")
    async def voiceprint_status() -> VoiceprintStatus:
        return status()

    @router.put(
        "/api/voice/voiceprint",
        summary="목소리 등록",
        description="녹음들의 평균으로 등록한다. 이미 있으면 바꾼다. 소리는 저장하지 않고 특징 숫자만 남긴다.",
        response_model=VoiceprintStatus,
        responses={
            400: {"content": {"application/json": {"example": {"error": "2번째 녹음에 말소리가 거의 없습니다."}}}},
            409: {"content": {"application/json": {"example": {"error": "voice.speaker_model 이 없습니다."}}}},
        },
    )
    async def enroll_voice(body: VoiceprintRequest) -> VoiceprintStatus | Response:
        if state.speaker is None:
            return JSONResponse({"error": "voice.speaker_model 이 없습니다."}, status_code=409)
        try:
            samples = [base64.b64decode(sample, validate=True) for sample in body.samples]
        except binascii.Error:
            return JSONResponse({"error": "녹음이 base64 가 아닙니다."}, status_code=400)
        try:
            await state.speaker.enroll(samples)
        except EnrollError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except Exception:
            # 디코더 오류에는 파일 내용이 섞일 수 있어 그대로 보이지 않는다
            return JSONResponse({"error": "녹음을 읽지 못했습니다."}, status_code=400)
        return status()

    @router.delete("/api/voice/voiceprint", summary="목소리 등록 삭제", description="없어도 같은 결과다.")
    async def forget_voice() -> VoiceprintStatus:
        if state.speaker is not None:
            state.speaker.forget()
        return status()

    return router
