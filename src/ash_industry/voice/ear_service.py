"""[voice] 연결 하나의 마이크 소리에서 이름과 멈추라는 말을 알아듣는다. 이름은 받아 적은 글로 한 번 더 확인한다."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable

from ash_industry.voice.speech_segment import SpeechSegmenter, pcm_wav
from ash_industry.voice.wake import FRAME_BYTES, WakeDetector
from ash_industry.voice.voice_service import VoiceService
from ash_industry.voice.hush import is_hush, says_name
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

# 이름 앞뒤를 담아 받아 적을 길이(80ms 프레임). 실측(2026-12-26)에서 2초면 이름 36개를 모두 알아봤다
CLIP_FRAMES = 25
# 감지는 이름이 끝나기 전에 뜬다. 끝소리까지 담으려고 이만큼 더 듣고 확인한다
TAIL_FRAMES = 4
CONFIRM_TIMEOUT_SEC = 3.0
CONFIRM_TOKENS = 24
OVERHEAR_TOKENS = 64
# 곁에서 들은 말. 4초에 담기는 한국어 문장보다 넉넉하게
TALK_TOKENS = 96


class EarService:
    """소리와 받아 적은 글은 판정에만 쓰고 저장하지도 로그에 남기지도 않는다."""

    def __init__(
        self,
        wake: Callable[[], WakeDetector] | None,
        voice: VoiceService | None,
        on_wake: Callable[[float], Awaitable[None]],
        on_hush: Callable[[], Awaitable[None]],
        names: tuple[str, ...] = (),
        sure_threshold: float = 0.5,
        listens_in: Callable[[], bool] = lambda: False,
        on_talk: Callable[[str], None] = lambda text: None,
        on_sound: Callable[[], None] = lambda: None,
    ) -> None:
        self._make_detector = wake
        self._detector: WakeDetector | None = None
        self._voice = voice
        self._on_wake = on_wake
        self._on_hush = on_hush
        self._names = names
        # 글로 확인하지 못했을 때(STT 없음, 시간 초과) 소리 점수만으로 깨울 기준
        self._sure = sure_threshold
        # 곁에서 듣기를 켠 동안 프레임마다 묻는다. 켜져 있으면 말소리를 받아 적어 on_talk 에 준다
        self._listens_in = listens_in
        self._on_talk = on_talk
        # 말하는 중이거나 아직 받아 적는 중이면 프레임마다 알린다. 듣는 쪽이 말이 끊겼는지 안다
        self._on_sound = on_sound
        self._pending = b""
        self._clip: deque[bytes] = deque(maxlen=CLIP_FRAMES)
        self._candidate: tuple[float, int] | None = None  # 점수, 더 들을 프레임 수
        self._segmenter = SpeechSegmenter()
        self._overhearing = False
        self._calls = 0  # 이름을 알아들은 횟수. 받아 적는 사이 불렀는지 가린다
        self._confirming: asyncio.Task[None] | None = None
        self._checking: asyncio.Task[None] | None = None

    def overhear(self, on: bool) -> None:
        """읽거나 답하는 동안 켠다. 켜져 있을 때만 이름 없는 "조용히 해" 를 듣는다."""
        if on != self._overhearing:
            self._overhearing = on
            self._segmenter.reset()

    async def feed(self, pcm: bytes) -> None:
        if self._make_detector is None:
            return
        if self._detector is None:
            try:
                self._detector = await asyncio.to_thread(self._make_detector)
            except Exception as exc:
                logger.warning(f"[Voice] 웨이크워드 감지기 생성 실패, 이 연결에서 끈다: {exc}")
                self._make_detector = None
                return
        data = self._pending + pcm
        usable = len(data) - len(data) % FRAME_BYTES
        self._pending = data[usable:]
        for start in range(0, usable, FRAME_BYTES):
            await self._frame(self._detector, data[start : start + FRAME_BYTES])

    async def _frame(self, detector: WakeDetector, frame: bytes) -> None:
        self._clip.append(frame)
        score = detector.feed(frame)
        if score is not None and not self._names:
            await self._woke(score, "score")
        elif score is not None and self._candidate is None and self._confirming is None:
            self._candidate = (score, TAIL_FRAMES)
        elif self._candidate is not None:
            seen, left = self._candidate
            if left > 1:
                self._candidate = (seen, left - 1)
            else:
                self._candidate = None
                self._confirming = asyncio.create_task(self._confirm(seen, b"".join(self._clip)))
        listens_in = self._listens_in()
        if self._overhearing or listens_in:
            segment = self._segmenter.feed(frame)
            if listens_in and not self._overhearing and (self._segmenter.speaking or self._checking is not None):
                self._on_sound()
            # 앞 토막을 아직 받아 적는 중이면 버린다. 쌓아 두면 말이 끝나고 한참 뒤에 멈춘다
            if segment is None or self._checking is not None:
                return
            if self._overhearing:
                self._checking = asyncio.create_task(self._check_hush(segment))
            elif self._candidate is None and self._confirming is None:
                # 이름을 확인하는 중이면 받아 적지 않는다. 같은 모델을 써서 대답이 늦어진다
                self._checking = asyncio.create_task(self._take_talk(segment))
        else:
            self._segmenter.reset()

    async def _confirm(self, score: float, clip: bytes) -> None:
        try:
            heard = await self._spot(clip, "ko", CONFIRM_TOKENS)
            if heard is None:
                if score >= self._sure:
                    await self._woke(score, "score, 글로 확인 못 함")
            elif says_name(heard, self._names):
                await self._woke(score, "name")
            else:
                logger.info(f"[Voice] wake rejected score={score:.3f} 이름이 아니다")
        finally:
            self._confirming = None

    async def _check_hush(self, segment: bytes) -> None:
        try:
            heard = await self._spot(segment, None, OVERHEAR_TOKENS)
            if heard is not None and is_hush(heard, self._names):
                logger.info("[Voice] hush heard while speaking")
                await self._on_hush()
        finally:
            self._checking = None

    async def _take_talk(self, segment: bytes) -> None:
        try:
            # 이름을 힌트로 주면 아무 말이나 이름으로 적는다. 무음은 걸러야 없는 말을 지어내지 않는다
            calls = self._calls
            heard = await self._spot(segment, "ko", TALK_TOKENS, hint=False)
            # 나를 부른 말은 곁에서 들은 대화가 아니다
            if heard and calls == self._calls and self._listens_in() and not says_name(heard, self._names):
                self._on_talk(heard)
        finally:
            self._checking = None

    async def _spot(self, pcm: bytes, language: str | None, tokens: int, hint: bool = True) -> str | None:
        """짧은 소리를 받아 적는다. 서버 STT 가 없거나 실패하거나 늦으면 None."""
        if self._voice is None:
            return None
        name = self._names[0] if self._names and hint else ""
        try:
            return await asyncio.wait_for(
                self._voice.spot(pcm_wav(pcm), name, language, tokens, not hint), CONFIRM_TIMEOUT_SEC
            )
        except Exception as exc:
            logger.warning(f"[Voice] 짧은 소리를 받아 적지 못했다: {exc!r}")
            return None

    async def _woke(self, score: float, by: str) -> None:
        logger.info(f"[Voice] wake detected score={score:.3f} by={by}")
        self._calls += 1
        self._segmenter.reset()
        await self._on_wake(score)

    async def close(self) -> None:
        """연결이 끊겼다. 받아 적던 것을 버린다."""
        tasks = [t for t in (self._confirming, self._checking) if t is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
