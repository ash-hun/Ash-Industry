"""[tests] 목소리 등록, 비교, 삭제와 쓸 수 없는 녹음."""

import pytest

from ash_industry.voice.speaker_service import EnrollError, SpeakerService, cosine
from ash_industry.voice.voiceprint_store import VoiceprintStore

VOICES = {b"me": [1.0, 0.0], b"me2": [0.9, 0.1], b"other": [-0.2, 1.0], b"short": None}


@pytest.fixture
def make(tmp_path):
    return lambda: SpeakerService(VOICES.__getitem__, VoiceprintStore(str(tmp_path / "print.json"), "m"))


async def test_enrolled_voice_scores_high_and_survives_restart(make):
    await make().enroll([b"me", b"me2", b"me"])
    again = make()

    assert again.enrolled
    assert await again.similarity(b"me") > 0.9
    assert await again.similarity(b"other") < 0.25
    assert await again.similarity(b"short") is None


@pytest.mark.parametrize(
    ("samples", "number"), [([b"me", b"short", b"me"], "2번째"), ([b"me", b"me2", b"other"], "3번째")]
)
async def test_bad_sample_is_named_and_keeps_the_old_print(make, samples, number):
    speaker = make()
    await speaker.enroll([b"me", b"me", b"me"])

    with pytest.raises(EnrollError, match=number):
        await speaker.enroll(samples)

    assert await speaker.similarity(b"me") == pytest.approx(1.0)


async def test_forget_twice_leaves_no_print(make):
    speaker = make()
    await speaker.enroll([b"me", b"me", b"me"])
    speaker.forget()
    speaker.forget()

    assert not speaker.enrolled
    assert await speaker.similarity(b"me") is None
    assert not make().enrolled


def test_cosine_of_a_zero_vector_is_zero():
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0
