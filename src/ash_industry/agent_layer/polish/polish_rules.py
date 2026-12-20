"""[agent_layer] 어떤 답을 윤문할지, 윤문본을 화면에 써도 되는지 정하는 규칙. 모두 순수 함수."""

import re

# 윤문은 줄이는 일이다. 이보다 길어졌으면 모델이 내용을 보탰다
MAX_GROWTH = 1.2
_FENCE = re.compile(r"```.*?```", re.S)
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")
# 인라인 코드, 주소, 파일 경로. 원문에 없던 것이 생기면 지어낸 것이다
_TOKEN = re.compile(r"`[^`\n]+`|https?://[^\s)>\]]+|(?<![\w/])[\w.~-]*(?:/[\w.-]+)+")
_FORMAT = re.compile(r"^\s*(?:#{1,6} |[-*] |\d+\. |\|)", re.M)
_REPORT = re.compile(r"\n-{3,}\s*\n\s*(?:뺀 내용|표시한 곳|추론한 독자)\s*:.*\Z", re.S)
_WRAPPED = re.compile(r"\A```[\w-]*\n(.*)\n```\Z", re.S)


def worth_polishing(text: str, min_chars: int, max_chars: int, max_code_ratio: float) -> bool:
    """짧은 답은 고칠 것이 없고, 코드가 많은 답은 글이 아니다."""
    if not min_chars <= len(text) <= max_chars:
        return False
    return sum(len(block) for block in _FENCE.findall(text)) / len(text) <= max_code_ratio


def clean_polished(raw: str, original: str) -> str:
    """모델 출력에서 보고와 글 전체를 감싼 코드 블록을 벗긴다. 원문이 코드 블록이면 벗기지 않는다."""
    text = _REPORT.sub("", raw.strip()).strip()
    wrapped = _WRAPPED.match(text)
    if wrapped and "```" not in original:
        text = wrapped.group(1).strip()
    return text


def rejection(original: str, polished: str) -> str | None:
    """윤문본을 버릴 이유. 써도 되면 None."""
    if not polished or polished == original.strip() or polished.startswith("고칠 곳 없음"):
        return "고칠 곳 없음"
    if len(polished) > len(original) * MAX_GROWTH:
        return "원문보다 길어짐"
    if set(_FENCE.findall(polished)) != set(_FENCE.findall(original)):
        return "코드 블록이 바뀜"
    if not set(_NUMBER.findall(polished)) <= set(_NUMBER.findall(original)):
        return "원문에 없는 숫자"
    if any(token.rstrip(".,") not in original for token in _TOKEN.findall(polished)):
        return "원문에 없는 코드, 주소, 경로"
    if _FORMAT.search(polished) and not _FORMAT.search(original):
        return "원문에 없던 서식"
    return None
