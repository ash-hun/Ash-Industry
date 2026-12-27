"""voice 기능: 읽기 문구 wav, PCM 웨이크워드, 음성 서비스 없는 TTS 폴백, 같은 답 읽기 알림 한 번을 검증한다."""

import json
import base64
import pytest

pytest.importorskip("fastapi")

from ash_industry.agent_layer.openloop.openloop_types import OpenLoop  # noqa: E402
from ash_industry.voice.overhear_judge import KNOWN, LINE, NEED, PICK  # noqa: E402
from tests.fixtures.web_hud_helpers import web_assembly, web_client  # noqa: E402
from ash_industry.voice.voiceprint_store import VoiceprintStore  # noqa: E402
import ash_industry.voice.overhear_service as overhear_service  # noqa: E402
from ash_industry.voice.speaker_service import SpeakerService  # noqa: E402
from ash_industry.voice.wake import FRAME_BYTES, WakeDetector  # noqa: E402
from ash_industry.model_layer.local_model import LocalModel  # noqa: E402
import ash_industry.voice.voice_service as voice_service  # noqa: E402
from ash_industry.voice.overhear_rules import PROPOSE  # noqa: E402
from ash_industry.ui.web.web_state import WebState  # noqa: E402

LOUD = b"\x01" * FRAME_BYTES
QUIET = b"\x00" * FRAME_BYTES


def loudness(frame: bytes) -> float:
    """가짜 웨이크워드 모델: 0 이 아닌 프레임이면 1.0."""
    return 1.0 if any(frame) else 0.0


@pytest.fixture
def make_client(monkeypatch, tmp_path):
    phrases = tmp_path / "phrases"
    phrases.mkdir()
    (phrases / "wake_up.wav").write_bytes(b"RIFF-wake")
    (phrases / "phrases.json").write_text(json.dumps({"wake_up": {"audio": "phrases/wake_up.wav"}}), "utf-8")

    def build(*, phrases_dir: str = str(phrases), wake: bool = False, overhear: str = ""):
        if wake:
            monkeypatch.setattr(
                WebState, "_build_wake_factory", lambda self: lambda: WakeDetector(loudness, threshold=0.5)
            )
        env = {
            "VOICE__WAKE_MODEL_DIR": "", "VOICE__PHRASES_DIR": phrases_dir,
            "VOICE__HUSH_PATH": str(tmp_path / "hush.json"),
            "VOICE__SPEAKER_MODEL": "", "VOICE__ADDRESSEE_MODEL": "",
            "VOICE__OVERHEAR_MODEL": overhear, "VOICE__OVERHEAR_PATH": str(tmp_path / "overhear.json"),
            "EXTERNAL__ENABLED": "false", "THOUGHT__ENABLED": "true", "OPENLOOP__BACKEND": "in_memory",
            "SETTINGS_FILE": str(tmp_path / "settings.yaml"),
        }
        return web_client(web_assembly(monkeypatch, tmp_path, **env))

    return build


@pytest.mark.parametrize(
    ("kwargs", "phrases", "wake"),
    [({"wake": True}, ["wake_up"], True), ({"phrases_dir": ""}, [], False)],
)
def test_connected_lists_phrases_and_wake_flag(make_client, kwargs, phrases, wake):
    with make_client(**kwargs) as client, client.websocket_connect("/ws?session_id=v1") as ws:
        voice = ws.receive_json()["voice"]

    assert voice["phrases"] == phrases
    assert voice["wake"] is wake


def test_phrase_wav_is_served_and_unknown_is_404(make_client):
    with make_client() as client:
        ok = client.get("/api/voice/phrases/wake_up")
        missing = client.get("/api/voice/phrases/hello")

    assert ok.status_code == 200
    assert ok.headers["content-type"] == "audio/wav"
    assert ok.content == b"RIFF-wake"
    assert missing.status_code == 404


def test_binary_pcm_wakes_once_then_json_still_works(make_client):
    with make_client(wake=True) as client, client.websocket_connect("/ws?session_id=v3") as ws:
        ws.receive_json()
        ws.send_bytes(QUIET)
        # 반 프레임씩 보내도 이어 붙여 한 프레임으로 본다
        ws.send_bytes(LOUD[: FRAME_BYTES // 2])
        ws.send_bytes(LOUD[FRAME_BYTES // 2 :])
        woke = ws.receive_json()
        # 이름 끝의 높은 프레임은 무시한다. 다음으로 오는 것은 JSON 메시지의 응답이다
        ws.send_bytes(LOUD * 3)
        ws.send_json({"type": "voice_tts_request", "text": "", "id": 7})
        after = ws.receive_json()

    assert woke == {"type": "voice_wake", "score": 1.0}
    assert after["type"] == "voice_tts_audio"
    assert after["id"] == 7


def test_binary_frames_are_ignored_when_wake_is_off(make_client):
    with make_client() as client, client.websocket_connect("/ws?session_id=v4") as ws:
        ws.receive_json()
        ws.send_bytes(LOUD)
        ws.send_json({"type": "voice_tts_request", "text": "", "id": 1})
        reply = ws.receive_json()

    assert reply["type"] == "voice_tts_audio"


def test_quiet_request_is_kept_until_the_name_is_called(make_client):
    with make_client(wake=True) as client:
        with client.websocket_connect("/ws?session_id=h1") as ws:
            assert ws.receive_json()["voice"]["hushed"] is False
            ws.send_json({"type": "user_message", "text": "조용히 해"})
            first = ws.receive_json()
            ws.send_json({"type": "user_message", "text": "그만", "spoken": True})
            again = ws.receive_json()

        # 새로 붙은 화면도 조용히 있는다
        with client.websocket_connect("/ws?session_id=h1") as ws:
            hushed = ws.receive_json()["voice"]["hushed"]
            ws.send_bytes(LOUD)
            woke = [ws.receive_json(), ws.receive_json()]

        with client.websocket_connect("/ws?session_id=h1") as ws:
            after = ws.receive_json()["voice"]["hushed"]

    assert first == again == {"type": "hush_changed", "on": True}
    assert hushed is True
    assert woke == [{"type": "hush_changed", "on": False}, {"type": "voice_wake", "score": 1.0}]
    assert after is False


def test_tts_request_without_voice_service_falls_back_to_browser(monkeypatch, tmp_path):
    """음성 서비스가 없어도 응답을 돌려줘야 HUD 가 '음성 처리 중'에 멈추지 않는다."""

    def no_voice(*_args, **_kwargs):
        raise RuntimeError("voice unavailable")

    monkeypatch.setattr(voice_service.VoiceService, "from_config", staticmethod(no_voice))

    with web_client(web_assembly(monkeypatch, tmp_path)) as c, c.websocket_connect("/ws?session_id=default") as ws:
        ws.receive_json()
        ws.send_json({"type": "voice_tts_request", "text": "물 마시기"})
        reply = ws.receive_json()
        # 기호는 지우고, 요청 id 는 그대로 돌려줘 화면이 멈춘 읽기의 결과를 가려낸다
        ws.send_json({"type": "voice_tts_request", "text": "- **물** 마시기", "id": 3})
        marked = ws.receive_json()

    assert reply == {"type": "voice_tts_audio", "data": "", "text": "물 마시기", "id": None}
    assert marked == {"type": "voice_tts_audio", "data": "", "text": "물 마시기", "id": 3}


def test_two_screens_reading_the_same_reply_notify_once(monkeypatch, tmp_path):
    sent: list[dict] = []

    async def notify(payload):
        sent.append(payload)

    assembly = web_assembly(monkeypatch, tmp_path, VOICE__WAKE_MODEL_DIR="")
    assembly.ctx.notifier = notify
    client = web_client(assembly)

    # 같은 세션을 연 두 화면이 같은 답을 읽고 각자 알려 온다
    with client, client.websocket_connect("/ws?session_id=v5") as a, client.websocket_connect("/ws?session_id=v5") as b:
        a.receive_json()
        b.receive_json()
        for ws in (a, b):
            ws.send_json({"type": "voice_tts_request", "text": "공고 세 건 찾았어요", "source": "reply"})
            ws.receive_json()

    assert [p["text"] for p in sent] == ["공고 세 건 찾았어요"]


VOICES = {b"me": [1.0, 0.0], b"other": [0.0, 1.0], b"quiet": None}


@pytest.fixture
def with_speaker(monkeypatch, tmp_path):
    store = VoiceprintStore(str(tmp_path / "print.json"), "m")
    monkeypatch.setattr(WebState, "_build_speaker", lambda self: SpeakerService(VOICES.__getitem__, store))


def _samples(*names: bytes) -> dict[str, list[str]]:
    return {"samples": [base64.b64encode(name).decode() for name in names]}


def test_voiceprint_enrolls_replaces_and_forgets(make_client, with_speaker):
    url = "/api/voice/voiceprint"
    with make_client() as client:
        assert client.get(url).json() == {"available": True, "enrolled": False}
        for _ in range(2):
            assert client.put(url, json=_samples(b"me", b"me", b"me")).json()["enrolled"] is True
        bad = client.put(url, json=_samples(b"me", b"quiet", b"me"))
        assert (bad.status_code, "2번째" in bad.json()["error"]) == (400, True)
        assert client.get(url).json()["enrolled"] is True
        for _ in range(2):
            assert client.delete(url).json() == {"available": True, "enrolled": False}


def test_voiceprint_rejects_bad_input_and_missing_model(make_client):
    url = "/api/voice/voiceprint"
    with make_client() as client:
        assert client.get(url).json() == {"available": False, "enrolled": False}
        assert client.put(url, json=_samples(b"me")).status_code == 422
        assert client.put(url, json=_samples(b"me", b"me", b"me")).status_code == 409


class _HeardSTT:
    def __init__(self, text: str) -> None:
        self._text = text

    async def transcribe(self, audio: bytes, sample_rate: int) -> str:
        return self._text


@pytest.mark.parametrize(
    ("audio", "extra", "expected"),
    [
        (b"other", {"followup": True}, {"aside": True, "why": "voice", "text": ""}),
        (b"other", {}, {"text": "내일은?"}),
        (b"me", {"followup": True}, {"text": "내일은?"}),
    ],
)
def test_only_followup_speech_is_checked_for_the_speaker(
    make_client, with_speaker, monkeypatch, audio, extra, expected
):
    heard = voice_service.VoiceService(stt=_HeardSTT("내일은?"), tts=_HeardSTT(""))
    monkeypatch.setattr(WebState, "_build_voice_service", lambda self: heard)
    with make_client() as client:
        client.put("/api/voice/voiceprint", json=_samples(b"me", b"me", b"me"))
        with client.websocket_connect("/ws?session_id=v9") as ws:
            ws.receive_json()
            ws.send_json({"type": "voice_stt_submit", "data": base64.b64encode(audio).decode(), **extra})
            result = ws.receive_json()

    assert result["type"] == "voice_stt_result"
    assert {key: result[key] for key in expected} == expected


class _TalkSTT(_HeardSTT):
    async def spot(self, wav: bytes, hint: str, language: str | None, max_tokens: int, vad: bool = False) -> str:
        return self._text


def _until(ws, kind: str) -> dict:
    return next(m for m in iter(ws.receive_json, None) if m["type"] == kind)


@pytest.mark.parametrize("unlocked", [False, True])
def test_overheard_talk_leaves_a_line_and_speaks_only_when_unlocked(make_client, monkeypatch, tmp_path, unlocked):
    if unlocked:
        marks = [
            {"id": f"m{n}", "at_ms": 0, "key": "old", "fact": "f", "line": "l", "mark": "right"} for n in range(20)
        ]
        (tmp_path / "overhear.json").write_text(json.dumps(marks), "utf-8")
    heard = voice_service.VoiceService(stt=_TalkSTT("그건 다음 주에 하지 뭐"), tts=_HeardSTT(""))
    answers = {PICK: "1", KNOWN: "NO", NEED: "YES", LINE: "오늘까지 견적을 보내셔야 합니다."}

    async def write(self, instructions, text, max_tokens, timeout):
        return answers[instructions]

    async def warm(self):
        return None

    monkeypatch.setattr(LocalModel, "write", write)
    monkeypatch.setattr(LocalModel, "warm", warm)
    monkeypatch.setattr(
        overhear_service.OverhearService.__init__, "__defaults__", (lambda: False, 10)
    )
    states = []
    monkeypatch.setattr(WebState, "_build_voice_service", lambda self: states.append(self) or heard)
    # 소리가 커도 이름은 아니다
    monkeypatch.setattr(
        WebState, "_build_wake_factory", lambda self: lambda: WakeDetector(lambda frame: 0.0, threshold=0.5)
    )
    speech = QUIET * 5 + b"\x00\x20" * (FRAME_BYTES // 2) * 10 + QUIET * 10
    with make_client(overhear="local") as client, client.websocket_connect("/ws?session_id=o1") as ws:
        assert ws.receive_json()["voice"]["overhear"] is False
        store = states[0].assembly.services.openloop_store
        client.portal.call(store.add, OpenLoop(id="1", description="견적 보내기"))
        client.put("/api/settings", json={"voice": {"overhear_enabled": True, "overhear_speak": True}})
        assert _until(ws, "overhear_changed")["on"] is True
        ws.send_bytes(speech)
        before, item = [], None
        while item is None:
            message = ws.receive_json()
            before.append(message)
            item = message.get("item")
        marked = [client.put(f"/api/voice/overhear/{item['id']}", json={"mark": "right"}).json() for _ in range(2)]
        missing = client.put("/api/voice/overhear/none", json={"mark": "right"})
        bad = client.put(f"/api/voice/overhear/{item['id']}", json={"mark": "maybe"})

    assert item["line"] == "오늘까지 견적을 보내셔야 합니다."
    assert marked[0] == marked[1]
    assert marked[0]["counts"] == {"right": 21 if unlocked else 1, "wrong": 0}
    assert (item["spoken"], marked[0]["speak"]["unlocked"]) == (unlocked, unlocked)
    assert marked[0]["speak"]["spoken_today"] == int(unlocked)
    kinds = [(m["type"], m.get("kind")) for m in before[:-1]]
    assert kinds == ([("proactive_message", "overheard"), ("overhear_speak", None)] if unlocked else [])
    assert (missing.status_code, bad.status_code) == (404, 422)
    assert "다음 주" not in (tmp_path / "overhear.json").read_text("utf-8")


def test_overhearing_without_a_model_is_unavailable(make_client):
    with make_client(wake=True) as client:
        body = client.get("/api/voice/overhear").json()

    assert (body["available"], body["enabled"], body["items"]) == (False, False, [])
    assert body["speak"]["unlocked"] is False


def test_wrong_marks_lead_to_a_rule_the_user_approves(make_client, monkeypatch, tmp_path):
    heard = voice_service.VoiceService(stt=_TalkSTT(""), tts=_HeardSTT(""))
    items = [
        {"id": f"i{n}", "at_ms": n, "key": f"k{n}", "fact": f"할 일: 빨래 {n}", "line": "빨래하세요.", "mark": None}
        for n in range(3)
    ]
    (tmp_path / "overhear.json").write_text(json.dumps(items), "utf-8")

    async def write(self, instructions, text, max_tokens, timeout):
        return "빨래" if instructions == PROPOSE else ("YES" if "Fact: 빨래" in text else "NO")

    monkeypatch.setattr(LocalModel, "write", write)
    monkeypatch.setattr(WebState, "_build_voice_service", lambda self: heard)
    with make_client(wake=True, overhear="local") as client, client.websocket_connect("/ws?session_id=o2") as ws:
        ws.receive_json()
        for item in items:
            client.put(f"/api/voice/overhear/{item['id']}", json={"mark": "wrong"})
        _until(ws, "overhear_changed")
        rule = client.get("/api/voice/overhear").json()["rules"][0]
        url = f"/api/voice/overhear/rules/{rule['id']}"
        states = [client.put(url, json={"state": "active"}).json()["rules"][0]["state"] for _ in range(2)]
        undone = client.put(url, json={"state": "off"}).json()["rules"]
        missing = client.put(url, json={"state": "active"}).status_code
        bad = client.put(url, json={"state": "proposed"}).status_code

    assert (rule["text"], rule["state"], rule["wrong_covered"]) == ("빨래", "proposed", 3)
    assert states == ["active", "active"]
    assert undone == []
    assert (missing, bad) == (404, 422)
