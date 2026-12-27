"""[schema] 문단 글 안의 빈 괄호, 체크 칸(□), 날짜(년 월 일) 자리를 찾는다. 탐지, 검사, 채우기가 같이 쓰는 순수 함수."""

import re
from datetime import date
from dataclasses import dataclass
from collections.abc import Sequence

BOX_EMPTY = "□"
BOX_CHECKED = "■"
# 채운 뒤 다시 채워도 같은 자리를 찾도록 칠한 칸과 비슷한 기호도 칸으로 본다
BOXES = "□☐■☑"
SLOT_BLANK = r"[\s_＿]"
# 라벨 바로 뒤의 빈 괄호. 라벨은 괄호, 콜론, 쉼표, 칸 기호가 없는 낱말 하나
LABEL = r"(?P<label>[^\s()（）\[\]:：,，" + BOXES + r"]{1,20})"
SLOT = re.compile(LABEL + r"\s*[(（](?P<blank>" + SLOT_BLANK + r"{2,})[)）]")
OPTION = re.compile(r"[" + BOXES + r"]\s*(?P<option>[^" + BOXES + r"]*)")
# 선택지 끝의 괄호 자리(`기타(   )`)는 선택지 이름이 아니다. 괄호를 채워도 선택지를 찾을 수 있게 뗀다
OPTION_TAIL = re.compile(r"\s*[(（][^)）]*[)）]?\s*$")
OPTION_MAX = 20
# `□에 체크 표시하여 주시기 바랍니다` 처럼 칸을 가리켜 말한 글. 뒤에 조사나 `표시해` 가 바로 붙는다
BOX_MENTION = re.compile(
    r"\s*(?:(?:안|란|칸)?\s*(?:에|을|를|로)(?=[\s\"'(（∨√✓✔vV])"
    r"[^" + BOXES + r"]{0,12}?(?:체크|표시|표기|선택|[∨√✓✔vV]\s*표)"
    r"|(?:체크|표시|표기)\s*(?:하|해|한|된|바랍|요망))"
)
# `동의함 □   동의안함 □` 처럼 칸이 이름 뒤에 오는 줄에서 이름이 아닌 글. 콜론 앞은 묶음 이름이고 나머지는 구분 기호다
TRAILING_HEAD = re.compile(r"^.*[:：]")
TRAILING_TRIM = " \t\u3000\xa0/|,，·ㆍ‧"
# 채운 날짜도 같은 자리로 다시 찾는다. 앞 글자를 막아 `생년 월 일` 과 `10년` 을 날짜 머리로 보지 않는다
DATE_PART = SLOT_BLANK + r"*\d{0,2}" + SLOT_BLANK + r"*"
DATE = re.compile(
    r"(?<![0-9가-힣])(?P<year>\d{0,4}" + SLOT_BLANK + r"*)년"
    r"(?P<month>" + DATE_PART + r")월(?P<day>" + DATE_PART + r")일"
)
# `팀명: ooo` 처럼 콜론 뒤가 채울 자리인 줄
LINE = re.compile(r"^\s*(?P<anchor>(?P<label>[^:：{}]{1,40}?)\s*[:：])(?P<rest>.*)$")
SAMPLE = re.compile(r"[oO○◯ㅇ]{2,}|[xX]{2,}|[*＊]{2,}|0{2,}|홍길동")
SAMPLE_LINK = re.compile(r"[\s,，/_＿]+")
GUIDE = re.compile(r"(참고|기재|기입|입력|작성|삭제)\W*$")
GUIDE_MAX = 40
# 콜론과 뒤 글 사이를 이만큼 띄웠으면 그 사이가 자리이고 뒤 글(`천원`)은 단위다
GAP = re.compile(r"^" + SLOT_BLANK + r"{3,}(?P<tail>\S.*)$")
TAIL_MAX = 60
# 제목 줄과 가르는 말. 동의나 해당을 묻는 줄은 하나뿐이어도 체크 칸이다
STATEMENT = re.compile(r"(니다|한다|었다|어요|아요|해요|세요|까요|함|동의|확인|서약|해당|희망|신청|있음|없음)\W*$")
DATE_RANGE_LINK = re.compile(r"^\s*(부터\s*[~∼～\-–]?|[~∼～\-–])\s*$")


@dataclass(frozen=True)
class DateSlot:
    """`2026년   월   일` 하나. 각 칸은 숫자와 공백이 있는 [start, end). blank 는 월이나 일이 비었는가."""

    year: tuple[int, int]
    month: tuple[int, int]
    day: tuple[int, int]
    blank: bool

    @property
    def start(self) -> int:
        return self.year[0]

    @property
    def end(self) -> int:
        return self.day[1] + 1


@dataclass(frozen=True)
class LineSlot:
    """`라벨: 자리` 인 줄. anchor 는 콜론까지, tail 은 값 뒤에 남길 글. sure 가 거짓이면 안내 글을 자리로 본 것이다."""

    label: str
    anchor: str
    tail: str = ""
    sure: bool = True


def is_sample(text: str) -> bool:
    """`OOO, OOO` 나 `홍길동` 처럼 바꿔 쓰라고 넣은 글뿐인가."""
    parts = [p for p in SAMPLE_LINK.split(text) if p]
    return bool(parts) and all(SAMPLE.fullmatch(p) for p in parts)


def line_slot(text: str) -> LineSlot | None:
    """콜론 뒤가 비었거나, 빈 날짜거나, 바꿔 쓸 글이거나, 적는 법을 알리는 글인 줄. 아니면 None."""
    m = LINE.match(text)
    if m is None:
        return None
    label, anchor, rest = m.group("label"), m.group("anchor"), m.group("rest")
    if not rest.strip(" _＿\u3000\xa0\t") or is_sample(rest):
        return LineSlot(label, anchor)
    if has_blank_date(rest) and not rest.strip(" 년월일0123456789~∼～-\u3000\xa0\t_＿"):
        return LineSlot(label, anchor)
    if (gap := GAP.match(rest)) and len(gap.group("tail")) <= TAIL_MAX:
        return LineSlot(label, anchor, tail=gap.group("tail"))
    return LineSlot(label, anchor, sure=False) if len(rest) <= GUIDE_MAX and GUIDE.search(rest) else None


def line_span(text: str, anchor: str, tail: str = "") -> tuple[int, int] | None:
    """줄 맨 앞의 anchor 와 끝의 tail 사이 [start, end). 둘 중 하나라도 없으면 None."""
    start = len(text) - len(text.lstrip()) + len(anchor)
    end = len(text) - len(tail)
    return (start, end) if text.lstrip().startswith(anchor) and text.endswith(tail) and start <= end else None


def slot_span(text: str, label: str) -> tuple[int, int] | None:
    """label 바로 뒤 첫 빈 괄호의 안쪽 [start, end). 괄호 기호와 뒤 글은 범위 밖이다. 없으면 None."""
    pattern = re.escape(label) + r"\s*[(（](" + SLOT_BLANK + r"+)[)）]"
    m = re.search(pattern, text)
    return m.span(1) if m else None


def slot_labels(text: str) -> list[str]:
    """빈 괄호마다 바로 앞 라벨을 나온 순서로 한 번씩. 같은 라벨의 두 번째 괄호는 slot_span 이 못 가리켜 뺀다."""
    out: list[str] = []
    for m in SLOT.finditer(text):
        label = m.group("label")
        if label not in out and any(ch.isalpha() for ch in label):
            out.append(label)
    return out


def _trailing_pairs(text: str) -> list[tuple[str, int]] | None:
    """칸이 이름 뒤에 오는 글의 (선택지, 칸 위치). 한 줄이고, 칸이 둘 이상이고, 칸마다 앞에 이름이 있고, 마지막 칸 뒤에
    글이 없어야 한다. `1. □` 과 `동의함 □ 동의하지 않음` 처럼 어느 쪽인지 알 수 없는 글은 None."""
    at = [i for i, ch in enumerate(text) if ch in BOXES]
    if len(at) < 2 or "\n" in text.strip() or text[at[-1] + 1 :].strip(" \t\u3000\xa0)）]"):
        return None
    out: list[tuple[str, int]] = []
    start = 0
    for i in at:
        name = text[start:i] if out else TRAILING_HEAD.sub("", text[start:i]).lstrip(" \t\u3000\xa0(（[")
        name = name.strip(TRAILING_TRIM)
        if not any(ch.isalpha() for ch in name):
            return None
        out.append((name, i))
        start = i + 1
    return out


def box_head(text: str) -> str:
    """칸 묶음 앞의 글. 칸이 이름 뒤에 오면 첫 칸 앞의 글은 선택지라 콜론까지만 묶음 이름이다."""
    head = text[: min((i for i, ch in enumerate(text) if ch in BOXES), default=0)]
    if _trailing_pairs(text) is None:
        return head
    m = TRAILING_HEAD.match(head)
    return m.group() if m else ""


def box_options(text: str) -> list[str]:
    """칸 기호마다 붙은 선택지 이름. 보통 칸 뒤의 글이고, 칸이 이름 뒤에 오는 줄이면 칸 앞의 글이다.
    끝의 괄호 자리는 떼고, 비었거나 너무 긴 것은 빼며 겹치면 한 번만. 안내 문장의 기호는 칸이 아니다."""
    if (pairs := _trailing_pairs(text)) is not None:
        return list(dict.fromkeys(name for name, _ in pairs if len(name) <= OPTION_MAX))
    out: list[str] = []
    for m in OPTION.finditer(text):
        if BOX_MENTION.match(m.group("option")):
            continue
        option = OPTION_TAIL.sub("", m.group("option")).strip()
        if not re.search(r"[(（]", option):
            # `(□본사 □공장)` 의 닫는 괄호는 묶음의 것이다
            option = option.rstrip(")） ")
        if option and len(option) <= OPTION_MAX and option not in out:
            out.append(option)
    return out


def box_positions(text: str, options: tuple[str, ...]) -> dict[str, int] | None:
    """선택지마다 제 칸 기호의 위치. 선택지가 글에 나온 순서대로 다 있어야 하고, 하나라도 없으면 None."""
    out: dict[str, int] = {}
    if (pairs := _trailing_pairs(text)) is not None:
        rest = iter(pairs)
        for option in options:
            found = next((i for name, i in rest if name == option), None)
            if found is None:
                return None
            out[option] = found
        return out
    at = 0
    for option in options:
        m = re.compile(r"[" + BOXES + r"]\s*" + re.escape(option)).search(text, at)
        if m is None:
            return None
        out[option] = m.start()
        at = m.end()
    return out


def single_box(text: str) -> tuple[str, str] | None:
    """`□ 선택지` 하나뿐인 글의 (짧은 이름, 괄호까지 있는 이름). 칸이 앞에 없거나 둘 이상이면 None."""
    body = text.strip()
    if not body or body[0] not in BOXES or any(ch in BOXES for ch in body[1:]) or "\n" in body:
        return None
    full = body[1:].strip()
    return (OPTION_TAIL.sub("", full).strip() or full, full) if full else None


def is_box_line(text: str) -> bool:
    return text.lstrip()[:1] in tuple(BOXES)


def is_box_title(text: str, before: str, after: str) -> bool:
    """`□ 유의사항` 처럼 칸 기호를 글머리로 쓴 제목인가. before 와 after 는 앞뒤의 비지 않은 문단이다.
    뒤에 본문이 이어지고, 앞뒤에 다른 칸이 없고, 동의나 해당을 묻는 글이 아니면 제목이다."""
    if single_box(text) is None or STATEMENT.search(text):
        return False
    return bool(after) and not is_box_line(before) and not is_box_line(after)


def date_slots(text: str) -> list[DateSlot]:
    """`년 월 일` 자리를 나온 순서로. 이미 채운 날짜도 세어 채운 뒤에도 순번이 같다. `년월일` 은 낱말이라 뺀다."""
    out: list[DateSlot] = []
    for m in DATE.finditer(text):
        if not m.group("month") or not m.group("day"):
            continue
        blank = not (m.group("month").strip(" _＿\u3000\xa0\t") and m.group("day").strip(" _＿\u3000\xa0\t"))
        out.append(DateSlot(year=m.span("year"), month=m.span("month"), day=m.span("day"), blank=blank))
    return out


def has_blank_date(text: str) -> bool:
    return any(slot.blank for slot in date_slots(text))


def is_date_range(text: str, first: DateSlot, second: DateSlot) -> bool:
    """두 날짜 사이에 `~` 나 `부터` 만 있는가."""
    return bool(DATE_RANGE_LINK.match(text[first.end : second.start]))


def date_edits(text: str, index: int, dates: Sequence[date]) -> list[tuple[int, int, str]] | None:
    """index 번째 자리부터 날짜를 차례로 넣는 치환 [start, end, 글]. 뒤에서부터라 앞 치환이 뒤 위치를 밀지 않는다.
    자리가 모자라면 None. 인쇄된 연도가 값과 다르면 값의 연도로 바꾼다."""
    slots = date_slots(text)[index : index + len(dates)]
    if len(slots) < len(dates):
        return None
    out: list[tuple[int, int, str]] = []
    for slot, value in zip(slots, dates, strict=True):
        start, end = slot.year
        printed = re.search(r"\d+", text[start:end])
        # 앞 공백은 가운데나 오른쪽으로 밀어 둔 배치라 네 자리만 쓴다
        year_at = start + printed.start() if printed else max(start, end - 4)
        out.append((year_at, end + 1, f"{value.year}년"))
        out.append((*slot.month, f" {value.month}"))
        out.append((*slot.day, f" {value.day}"))
    return out[::-1]


def date_at(text: str, index: int) -> date | None:
    """index 번째 자리에 적힌 날짜. 비었거나 없는 날짜면 None."""
    slots = date_slots(text)
    if index >= len(slots):
        return None
    numbers = [re.sub(r"\D", "", text[a:b]) for a, b in (slots[index].year, slots[index].month, slots[index].day)]
    try:
        return date(*(int(n) for n in numbers))
    except ValueError:
        return None
