"""[voice] 멈추라는 말인지 가르고, 이름을 부를 때까지 조용히 있는 상태를 파일로 들고 있는다."""

import re
import json
from pathlib import Path

from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

# 이보다 길면 멈추라는 말이 아니라 이야기 속에 그 낱말이 든 것으로 본다(띄어쓰기를 뺀 글자 수)
MAX_CHARS = 40
# 앞에 다른 말이 있어도 이 말로 끝나면 멈춘다("아무 일도 없었어 조용히 해"). 뜻이 하나뿐인 말만 둔다
_CLEAR = re.compile(
    r"(조용히(좀)?(해|해요|해줘|해줘요|해주세요|해줄래|해라|해봐|하세요|하십시오|있어|있어줘|있어요)|입(좀)?다물어(줘|라)?|shutup)$"
)
# 말 전체가 이것뿐일 때만 멈춘다. "음악 그만", "엄마한테 말하지 마" 처럼 다른 일을 가리킬 수 있는 말
_ALONE = re.compile(
    r"(조용|조용히|그만|그만해|그만말해|말그만|말그만해|말하지마|말걸지마|듣지마|그만들어|멈춰|정지|스톱|스탑|시끄러워|닥쳐|쉿"
    r"|대기|대기해|stop|stoptalking|stoplistening|bequiet|quiet|silence|hush|enough|standby)(줘|라|요|주세요)?"
)
_FILLERS = {
    "아니", "아니야", "야", "아", "이제", "좀", "제발", "다", "더", "이상", "그냥", "나한테", "자",
    "please", "just", "now", "you", "hey", "ok", "okay", "all",
}


def split_names(names: str) -> tuple[str, ...]:
    """쉼표로 적은 이름 표기를 비교하기 좋게 소문자로 나눈다."""
    return tuple(n for n in (part.strip().lower() for part in names.split(",")) if n)


def says_name(text: str, names: tuple[str, ...]) -> bool:
    """받아 적은 글에 이름이 있는가. 띄어쓰기와 대소문자는 보지 않는다."""
    compact = "".join(_words(text))
    return any(name.replace(" ", "") in compact for name in names)


def is_hush(text: str, names: tuple[str, ...] = (), alone: bool = True) -> bool:
    """에이전트에게 멈추라고 한 말인가. alone 이 꺼지면 "그만" 처럼 다른 뜻으로도 쓰는 짧은 말은 넘긴다."""
    words = _words(text)
    compact = "".join(words)
    if not compact or len(compact) > MAX_CHARS:
        return False
    if _CLEAR.search(compact):
        return True
    rest = "".join(w for w in words if w not in _FILLERS and w not in names)
    return alone and _ALONE.fullmatch(rest) is not None


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


class HushState:
    """조용히 있으라는 말을 들었는가. 재시작해도 이어지게 파일에 둔다. 같은 값으로 몇 번 바꿔도 같다."""

    def __init__(self, path: str) -> None:
        self._path = Path(path).expanduser()
        self._on = self._load()

    @property
    def on(self) -> bool:
        return self._on

    def set(self, on: bool) -> bool:
        """바꾼다. 값이 실제로 달라졌으면 True."""
        if on == self._on:
            return False
        self._on = on
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_suffix(".tmp")
            temp.write_text(json.dumps({"on": on}), encoding="utf-8")
            temp.replace(self._path)
        except OSError as exc:
            logger.warning(f"[Voice] 조용히 상태를 저장하지 못했다. 재시작하면 풀린다: {exc}")
        return True

    def _load(self) -> bool:
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(saved, dict) and saved.get("on") is True
