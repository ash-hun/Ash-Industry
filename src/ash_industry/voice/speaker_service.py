"""[voice] 본인 목소리를 등록하고, 들린 말이 그 목소리와 얼마나 닮았는지 잰다."""

import asyncio
from collections.abc import Callable, Sequence

from ash_industry.voice.voiceprint_store import VoiceprintStore

# 등록할 말 하나가 나머지와 이보다 닮지 않으면 다른 사람이 섞였거나 잡음이 컸다
SAME_VOICE_MIN = 0.25

Embed = Callable[[bytes], list[float] | None]


class EnrollError(ValueError):
    """등록할 수 없는 녹음. 메시지를 화면에 그대로 보인다."""


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    norm = (sum(x * x for x in a) * sum(x * x for x in b)) ** 0.5
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else 0.0


def mean(vectors: Sequence[Sequence[float]]) -> list[float]:
    return [sum(column) / len(vectors) for column in zip(*vectors, strict=True)]


class SpeakerService:
    """소리는 저장하지 않는다. 목소리의 특징을 나타내는 숫자만 파일에 둔다."""

    def __init__(self, embed: Embed, store: VoiceprintStore) -> None:
        self._embed = embed
        self._store = store
        self._print = store.load()

    @property
    def enrolled(self) -> bool:
        return self._print is not None

    async def similarity(self, audio: bytes) -> float | None:
        """등록한 목소리와 닮은 정도(-1~1). 등록 전이거나 말소리가 너무 짧으면 None."""
        if self._print is None:
            return None
        vector = await asyncio.to_thread(self._embed, audio)
        return cosine(vector, self._print) if vector is not None and self._print is not None else None

    async def enroll(self, samples: Sequence[bytes]) -> None:
        """녹음 여럿의 평균으로 등록하고 앞 등록을 바꾼다. 쓸 수 없는 녹음이 있으면 아무것도 바꾸지 않는다."""
        vectors: list[list[float]] = []
        for number, sample in enumerate(samples, 1):
            vector = await asyncio.to_thread(self._embed, sample)
            if vector is None:
                raise EnrollError(f"{number}번째 녹음에 말소리가 거의 없습니다. 다시 녹음해 주세요.")
            vectors.append(vector)
        for number, vector in enumerate(vectors, 1):
            others = vectors[: number - 1] + vectors[number:]
            if others and cosine(vector, mean(others)) < SAME_VOICE_MIN:
                raise EnrollError(f"{number}번째 녹음의 목소리가 나머지와 다릅니다. 조용한 곳에서 다시 녹음해 주세요.")
        voiceprint = mean(vectors)
        await asyncio.to_thread(self._store.save, voiceprint)
        self._print = voiceprint

    def forget(self) -> None:
        """등록을 지운다. 없으면 그대로다."""
        self._store.remove()
        self._print = None
