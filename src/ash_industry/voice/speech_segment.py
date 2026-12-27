"""[voice] 이어지는 PCM 프레임에서 말소리 한 토막씩을 음량으로 잘라 낸다."""

import io
import math
import wave
from array import array
from collections import deque

SAMPLE_RATE = 16000
# 프레임은 80ms. 화면의 녹음(voice.js)과 같은 음량 기준이다
LOUD_MIN = 650.0
LOUD_OVER_FLOOR = 3.0
START_FRAMES = 3   # 이만큼 이어져야 말소리(240ms)
END_FRAMES = 8     # 이만큼 조용하면 말이 끝난 것(640ms)
MAX_FRAMES = 50    # 한 토막의 상한(4초). 이어지는 말은 여기서 끊어 내고 다음 토막으로 넘어간다
LEAD_FRAMES = 3    # 첫소리가 잘리지 않게 앞에 붙이는 프레임


def rms(frame: bytes) -> float:
    samples = array("h", frame)
    return math.sqrt(sum(s * s for s in samples) / len(samples)) if samples else 0.0


def pcm_wav(pcm: bytes) -> bytes:
    """16kHz mono int16 PCM 에 WAV 머리말을 붙인다."""
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return out.getvalue()


class SpeechSegmenter:
    """프레임을 하나씩 받아 말이 끝나거나 상한에 닿으면 그 토막의 PCM 을 돌려준다."""

    # ponytail: 음량 기준이라 스피커 소리가 크게 새어 들어오면 토막이 늘 상한까지 간다, 잦으면 신경망 VAD 로 바꾼다
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._lead: deque[bytes] = deque(maxlen=LEAD_FRAMES + START_FRAMES)
        self._frames: list[bytes] = []
        self._floor = math.inf
        self._loud = 0
        self._quiet = 0

    @property
    def speaking(self) -> bool:
        """말소리가 시작되어 아직 끝나지 않았는가."""
        return bool(self._frames)

    def feed(self, frame: bytes) -> bytes | None:
        level = rms(frame)
        self._floor = min(self._floor, level)
        loud = level > max(LOUD_MIN, self._floor * LOUD_OVER_FLOOR)
        if not self._frames:
            self._lead.append(frame)
            self._loud = self._loud + 1 if loud else 0
            if self._loud >= START_FRAMES:
                self._frames = list(self._lead)
                self._quiet = 0
            return None
        self._frames.append(frame)
        self._quiet = 0 if loud else self._quiet + 1
        if self._quiet < END_FRAMES and len(self._frames) < MAX_FRAMES:
            return None
        segment = b"".join(self._frames)
        self._frames = []
        self._lead.clear()
        self._loud = 0
        return segment
