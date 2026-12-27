"""voice: SpeechSegmenter 가 말소리 한 토막씩을 자르고 짧은 소음은 넘기는지 본다."""

import io
import wave
from array import array

from ash_industry.voice.speech_segment import (
    END_FRAMES, LEAD_FRAMES, MAX_FRAMES, SpeechSegmenter, pcm_wav, rms,
)

LOUD = array("h", [5000, -5000] * 640).tobytes()
QUIET = array("h", [20, -20] * 640).tobytes()


def cut(frames):
    segmenter = SpeechSegmenter()
    return [s for s in map(segmenter.feed, frames) if s is not None]


def test_speech_is_cut_after_a_pause_with_its_lead():
    segments = cut([QUIET] * 10 + [LOUD] * 6 + [QUIET] * 20)

    assert [len(s) // len(LOUD) for s in segments] == [LEAD_FRAMES + 6 + END_FRAMES]


def test_a_short_noise_is_not_speech():
    assert cut([QUIET] * 5 + [LOUD] * 2 + [QUIET] * 20) == []


def test_long_speech_is_cut_at_the_limit_and_goes_on():
    segments = cut([QUIET] * 5 + [LOUD] * (MAX_FRAMES * 2))

    assert [len(s) // len(LOUD) for s in segments] == [MAX_FRAMES, MAX_FRAMES]


def test_pcm_wav_keeps_the_samples_and_rms_of_nothing_is_zero():
    with wave.open(io.BytesIO(pcm_wav(LOUD))) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.readframes(10_000)) == (16000, 1, LOUD)
    assert rms(b"") == 0.0
