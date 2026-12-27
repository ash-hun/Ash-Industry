"""voice: EarService 가 이름을 글로 확인해 깨우고, 읽는 동안 멈추라는 말을 알아듣는지 본다."""

import pytest
import asyncio
from array import array

from ash_industry.voice.voice_protocol import STTProvider, TTSProvider
from ash_industry.voice.ear_service import TAIL_FRAMES, EarService
from ash_industry.voice.wake import FRAME_BYTES, WakeDetector
from ash_industry.voice.voice_service import VoiceService

LOUD = array("h", [5000, -5000] * (FRAME_BYTES // 4)).tobytes()
QUIET = b"\x00" * FRAME_BYTES
NAMES = ("자비스", "jarvis")


class SpotSTT(STTProvider):
    def __init__(self, heard):
        self.heard, self.calls = heard, []

    async def spot(self, wav, hint, language, max_tokens, vad=False):
        self.calls.append((hint, language))
        if isinstance(self.heard, Exception):
            raise self.heard
        return self.heard


def make_ear(heard="자비스", score=0.3, names=NAMES, factory=None):
    events, stt = [], SpotSTT(heard)

    async def on_wake(seen):
        events.append(("wake", seen))

    async def on_hush():
        events.append(("hush",))

    make = factory or (lambda: WakeDetector(lambda frame: score if any(frame) else 0.0, threshold=0.2))
    ear = EarService(make, VoiceService(stt=stt, tts=TTSProvider()), on_wake, on_hush, names, sure_threshold=0.5)
    return ear, events, stt


async def play(ear, pcm):
    await ear.feed(pcm)
    await asyncio.sleep(0.01)


async def test_wakes_only_after_the_name_is_written_down():
    ear, events, stt = make_ear("야 자비스")

    await play(ear, LOUD + QUIET * (TAIL_FRAMES - 1))
    assert events == []
    await play(ear, QUIET)

    assert events == [("wake", 0.3)]
    assert stt.calls == [("자비스", "ko")]


async def test_a_similar_sound_does_not_wake():
    ear, events, stt = make_ear("서비스", score=0.99)

    await play(ear, LOUD + QUIET * TAIL_FRAMES)

    assert events == []
    assert len(stt.calls) == 1


@pytest.mark.parametrize(("score", "woke"), [(0.3, False), (0.9, True)])
async def test_when_it_cannot_write_it_down_only_a_sure_score_wakes(score, woke):
    ear, events, _ = make_ear(RuntimeError("whisper 실패"), score=score)

    await play(ear, LOUD + QUIET * TAIL_FRAMES)

    assert bool(events) is woke


async def test_without_names_the_score_alone_wakes_at_once():
    ear, events, stt = make_ear(names=())

    await play(ear, LOUD)

    assert events == [("wake", 0.3)]
    assert stt.calls == []


async def test_hush_is_heard_only_while_overhearing():
    ear, events, stt = make_ear("조용히 해", score=0.0)
    speech = QUIET * 3 + LOUD * 6 + QUIET * 10

    await play(ear, speech)
    assert stt.calls == []

    ear.overhear(True)
    await play(ear, speech)
    assert events == [("hush",)]


async def test_other_speech_while_overhearing_is_dropped():
    ear, events, stt = make_ear("점심 뭐 먹지", score=0.0)
    ear.overhear(True)

    await play(ear, QUIET * 3 + LOUD * 6 + QUIET * 10)

    assert len(stt.calls) == 1
    assert events == []


async def test_a_broken_detector_is_tried_once_and_close_is_repeatable():
    made = []

    def boom():
        made.append(1)
        raise RuntimeError("모델 없음")

    ear, events, _ = make_ear(factory=boom)
    await play(ear, LOUD)
    await play(ear, LOUD)
    await ear.close()
    await ear.close()

    assert made == [1]
    assert events == []


def make_listener(heard, on=True, score=0.0):
    ear, events, stt = make_ear(heard, score=score)
    state, talk = {"on": on}, []
    ear._listens_in, ear._on_talk = lambda: state["on"], talk.append
    return ear, state, talk, events, stt


async def test_idle_talk_is_passed_on_only_while_listening_in():
    ear, state, talk, _, stt = make_listener("내일 세 시에 만나자")

    await play(ear, QUIET * 5 + LOUD * 10 + QUIET * 10)
    assert talk == ["내일 세 시에 만나자"]
    assert stt.calls == [("", "ko")]

    state["on"] = False
    await play(ear, QUIET * 5 + LOUD * 10 + QUIET * 10)
    assert len(talk) == 1


async def test_a_call_by_name_is_not_overheard_talk():
    ear, _, talk, events, _ = make_listener("야 자비스", score=0.3)

    await play(ear, QUIET * 5 + LOUD * 10 + QUIET * 10)

    assert events == [("wake", 0.3)]
    assert talk == []


async def test_hush_check_wins_over_listening_in():
    ear, _, talk, events, _ = make_listener("조용히 해")
    ear.overhear(True)

    await play(ear, QUIET * 5 + LOUD * 10 + QUIET * 10)

    assert events == [("hush",)]
    assert talk == []


async def test_sound_is_reported_while_someone_is_speaking():
    ear, _, _, _, _ = make_listener("내일 세 시에 만나자")
    sounds = []
    ear._on_sound = lambda: sounds.append(1)

    await play(ear, QUIET * 10)
    assert sounds == []
    await play(ear, LOUD * 10)
    assert len(sounds) >= 5
