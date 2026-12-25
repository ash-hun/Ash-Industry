"""[service] 빈 양식의 채울 자리를 규칙으로 찾아 필드 후보로 만든다. 순수 함수만."""

import re
import unicodedata
from typing import Literal
from pathlib import PurePath
from collections.abc import Collection
from pydantic import BaseModel, ConfigDict
from openpyxl.utils import get_column_letter

from docparse.template.template_schema import (
    TEMPLATE_ID, Locator, FieldType, TEXT_FORMATS, TemplateField, CheckboxLocator, FormFieldLocator, SheetCellLocator,
    TableCellLocator, InlineSlotLocator, AnchorTextLocator, BoxRef, DateSlotLocator, CheckboxRowLocator,
    ShapeLineLocator,
)
from docparse.template.slot_text import (
    LINE, BOXES, STATEMENT, is_sample, line_slot, date_slots, single_box, box_options, slot_labels, is_box_title,
    is_date_range, has_blank_date,
)
from docparse.document_model import Cell, Document, Paragraph, Table

Confidence = Literal["high", "low"]
Rule = Literal[
    "table_right", "table_below", "anchor_text", "sheet_right", "form_field", "inline_slot", "checkbox", "checkbox_row",
    "date_slot", "shape_line",
]

SHORT_LABEL = 20
NAME_MAX = 60
ROW_MAX = 20
ROW_OPTION_MAX = 60
SHAPE_LINES = 5
# 기준 글 뒤가 비었거나 밑줄만 있으면 빈 자리다
ANCHOR_LINE = re.compile(r"^\s*(?P<anchor>(?P<label>[^:：{}]{1,40}?)\s*[:：])(?P<rest>[\s_＿]*)$")
# 하나만 고르는 choice 로 묶으면 나머지를 고를 수 없다. 이런 줄은 칸마다 따로 둔다
MULTI_WORDS = ("중복", "복수", "모두")
SENTENCE_END = (".", "。", "?", "!", "다", "요")
# 앞에 둔 것이 먼저 걸린다. 기간이 날짜보다 먼저다
TYPE_WORDS: tuple[tuple[FieldType, tuple[str, ...]], ...] = (
    ("date_range", ("기간",)),
    ("date", ("일자", "날짜", "생년월일", "일시")),
    ("number", ("금액", "수량", "비용", "개수", "액")),
    ("long_text", ("사유", "내용", "목적", "비고", "요청사항")),
)


class FieldCandidate(BaseModel):
    """탐지한 필드 후보. 사용자가 고친 뒤 name, type, required, locator 를 register_template 에 그대로 넘긴다."""

    model_config = ConfigDict(frozen=True)

    name: str
    label: str
    type: FieldType = "text"
    required: bool = True
    options: tuple[str, ...] = ()
    locator: Locator
    rule: Rule
    confidence: Confidence

    def to_field(self) -> TemplateField:
        return TemplateField(
            name=self.name, type=self.type, required=self.required, options=self.options, locator=self.locator,
        )


def guess_type(label: str) -> FieldType:
    for field_type, words in TYPE_WORDS:
        if any(word in label for word in words):
            return field_type
    return "text"


def field_name(label: str) -> str:
    """글자와 숫자만 남긴다. TemplateField 이름 규칙(\\w)에 맞고 비면 field."""
    # isalnum 은 `①` 도 받지만 이름 규칙은 받지 않는다
    kept = "".join(ch for ch in unicodedata.normalize("NFC", label) if ch.isalpha() or ch.isdecimal())
    return kept[:NAME_MAX] or "field"


def suggest_template_id(path: str | PurePath) -> str:
    """파일 이름에서 `<이름>-v1`. macOS 파일 이름은 자모가 풀려(NFD) 있어 먼저 합친다."""
    stem = unicodedata.normalize("NFC", PurePath(path).stem)
    base = re.sub(r"[^0-9A-Za-z가-힣_-]+", "_", stem).strip("_-")[:61] or "form"
    out = f"{base}-v1"
    if not re.match(TEMPLATE_ID, out):
        return "form-v1"
    return out


def _blank(cell: Cell) -> bool:
    return not cell.text.strip()


def _is_label(text: str) -> bool:
    """체크 칸이나 빈 날짜가 든 글은 라벨이 아니라 채울 자리다."""
    stripped = text.strip()
    return (
        bool(stripped) and "{{" not in stripped and not any(b in stripped for b in BOXES)
        and any(ch.isalpha() for ch in stripped) and not has_blank_date(stripped)
    )


def _confidence(label: str) -> Confidence:
    short = len(label) <= SHORT_LABEL and "\n" not in label and not label.rstrip().endswith(SENTENCE_END)
    return "high" if short else "low"


def _clean_label(text: str) -> str:
    return " ".join(text.split()).rstrip(":：").strip()


def _right_neighbor(row_cells: list[Cell], cell: Cell) -> Cell | None:
    """병합 폭 바로 다음 열에서 시작하는 칸. 그 자리가 위에서 내려온 세로 병합에 덮였으면 없다."""
    return next((c for c in row_cells if c.col == cell.col + cell.col_span), None)


def _table_candidates(table: Table) -> list[FieldCandidate]:
    rows: dict[int, list[Cell]] = {}
    for cell in sorted(table.cells, key=lambda c: (c.row, c.col)):
        rows.setdefault(cell.row, []).append(cell)
    grid = {(c.row, c.col): c for c in table.cells}
    right: list[tuple[Cell, str]] = []
    below: list[tuple[Cell, str]] = []
    for row_cells in rows.values():
        for cell in row_cells:
            if not _is_label(cell.text):
                continue
            label = _clean_label(cell.text)
            neighbor = _right_neighbor(row_cells, cell)
            if neighbor is not None and _blank(neighbor):
                right.append((neighbor, label))
                continue
            # 오른쪽이 자리표시자면 그 칸이 이미 채울 자리다
            if neighbor is not None and "{{" in neighbor.text:
                continue
            under = grid.get((cell.row + cell.row_span, cell.col))
            if under is not None and _blank(under):
                below.append((under, label))
    out: list[FieldCandidate] = []
    taken: set[tuple[int, int]] = set()
    # 같은 칸을 두 규칙이 가리키면 오른쪽 규칙이 먼저다
    groups: tuple[tuple[Rule, list[tuple[Cell, str]]], ...] = (("table_right", right), ("table_below", below))
    for rule, pairs in groups:
        for target, label in pairs:
            if (target.row, target.col) in taken:
                continue
            taken.add((target.row, target.col))
            confidence: Confidence = _confidence(label) if rule == "table_right" else "low"
            out.append(FieldCandidate(
                name=field_name(label), label=label, type=guess_type(label),
                locator=TableCellLocator(table=table.index, row=target.row, col=target.col),
                rule=rule, confidence=confidence,
            ))
    return out


def _anchor_candidates(document: Document) -> list[FieldCandidate]:
    """fill 의 anchor_text 는 기준 글이 처음 나온 문단에 쓴다. 그 문단이 이 문단이고 쓸 자리가 비어 있을 때만."""
    out: list[FieldCandidate] = []
    paragraphs = document.paragraphs
    for i, para in enumerate(paragraphs):
        if "{{" in para.text:
            continue
        m = ANCHOR_LINE.match(para.text)
        if m is None or not _is_label(m.group("label")):
            continue
        anchor = m.group("anchor").lstrip()
        if any(anchor in p.text for p in paragraphs[:i]):
            continue
        if not m.group("rest").strip():
            # 뒤가 비면 fill 은 다음 문단을 통째로 바꾼다. 다음 문단이 빈 줄일 때만 안전하다
            following = paragraphs[i + 1] if i + 1 < len(paragraphs) else None
            if following is None or following.text.strip():
                continue
        label = _clean_label(m.group("label"))
        out.append(FieldCandidate(
            name=field_name(label), label=label, type=guess_type(label),
            locator=AnchorTextLocator(after=anchor), rule="anchor_text", confidence=_confidence(label),
        ))
    return out


def _covered(table: Table) -> set[tuple[int, int]]:
    """병합 범위 안에서 왼쪽 위 칸을 뺀 자리. 이 자리는 값을 쓸 수 없다."""
    out: set[tuple[int, int]] = set()
    for c in table.cells:
        out.update(
            (r, k) for r in range(c.row, c.row + c.row_span) for k in range(c.col, c.col + c.col_span)
            if (r, k) != (c.row, c.col)
        )
    return out


def _sheet_candidates(table: Table) -> list[FieldCandidate]:
    by_pos = {(c.row, c.col): c for c in table.cells}
    covered = _covered(table)
    out: list[FieldCandidate] = []
    for cell in sorted(table.cells, key=lambda c: (c.row, c.col)):
        if cell.text.startswith("=") or not _is_label(cell.text):
            continue
        target = (cell.row, cell.col + cell.col_span)
        # 오른쪽이 비었거나 빈 병합 범위의 왼쪽 위 칸이어야 한다
        right = by_pos.get(target)
        if target in covered or (right is not None and right.text.strip()):
            continue
        label = _clean_label(cell.text)
        address = f"{get_column_letter(target[1] + 1)}{cell.row + 1}"
        out.append(FieldCandidate(
            name=field_name(label), label=label, type=guess_type(label),
            locator=SheetCellLocator(sheet=table.name, cell=address), rule="sheet_right",
            confidence=_confidence(label),
        ))
    return out


def _form_candidates(document: Document) -> list[FieldCandidate]:
    """PDF 폼 필드는 이미 채울 자리다. 이름을 라벨로 쓴다. 필드 이름은 만든 사람이 붙였다.
    체크박스와 선택지가 있는 선택 필드는 choice 이고 값은 options 중 하나다."""
    out: list[FieldCandidate] = []
    for item in document.fields:
        if item.kind not in ("text", "choice", "checkbox"):
            continue
        if item.kind == "checkbox" and not item.options:
            continue
        label = item.name.rsplit(".", 1)[-1]
        options = item.options if item.kind != "text" else ()
        out.append(FieldCandidate(
            name=field_name(label), label=label, type="choice" if options else guess_type(label), required=False,
            options=options, locator=FormFieldLocator(name=item.name), rule="form_field", confidence="high",
        ))
    return out


def _scoped_paragraphs(document: Document) -> list[tuple[Paragraph, str]]:
    """본문 문단과 표 칸 안 문단. 칸 안 문단에는 바로 왼쪽 칸의 글을 곁들인다(체크 칸 라벨이 거기 있는 양식)."""
    out: list[tuple[Paragraph, str]] = [(p, "") for p in document.paragraphs]
    for table in document.tables:
        left_of = {(c.row, c.col + c.col_span): c for c in table.cells}
        for cell in sorted(table.cells, key=lambda c: (c.row, c.col)):
            left = left_of.get((cell.row, cell.col))
            context = _clean_label(left.text) if left is not None and _is_label(left.text) else ""
            out.extend((p, context) for p in cell.paragraphs)
    return out


def _box_titles(document: Document) -> set[str]:
    """칸 기호를 글머리로 쓴 제목 문단의 id. 표의 폭을 다 쓰는 칸에 `□ 이름` 하나뿐이면 표의 제목이다."""
    # 제목과 제목 사이에 표만 있는 문서가 있다. 표도 본문으로 센다
    tables_at = {t.anchor for t in document.tables}
    groups = [document.paragraphs, *(c.paragraphs for t in document.tables for c in t.cells)]
    out: set[str] = set()
    for group in groups:
        filled = [(i, p) for i, p in enumerate(group) if p.text.strip()]
        texts = ["", *(p.text for _, p in filled), ""]
        for n, (i, para) in enumerate(filled):
            before, after = texts[n], texts[n + 2]
            if group is document.paragraphs:
                start = filled[n - 1][0] if n else -1
                end = filled[n + 1][0] if n + 1 < len(filled) else len(group)
                before = "표" if tables_at & set(range(start + 1, i + 1)) else before
                after = "표" if tables_at & set(range(i + 1, end + 1)) else after
            if is_box_title(para.text, before, after):
                out.add(para.id)
    for table in document.tables:
        for cell in table.cells:
            if cell.col_span >= table.cols and single_box(cell.text) and not STATEMENT.search(cell.text):
                out.update(p.id for p in cell.paragraphs)
    return out


def _line_candidates(document: Document) -> list[FieldCandidate]:
    """PPTX 글 도형에서 `라벨: 자리` 인 줄마다 하나. 바꿔 쓸 글이 다음 줄까지 이어지면 함께 잡는다."""
    shapes: dict[str, list[Paragraph]] = {}
    for para in document.paragraphs:
        if para.editable:
            shapes.setdefault(para.id.rpartition("p")[0], []).append(para)
    out: list[FieldCandidate] = []
    for group in shapes.values():
        for i, para in enumerate(group):
            slot = line_slot(para.text)
            if slot is None or not _is_label(slot.label) or slot.label.startswith(("(", "（")):
                continue
            after = [p.text for p in group[i + 1 : i + SHAPE_LINES]]
            rest = para.text.lstrip()[len(slot.anchor) :]
            # 콜론 뒤가 비고 다음 줄이 본문이면 채울 자리가 아니라 소제목이다
            if not rest.strip() and after and after[0].strip() and not LINE.match(after[0]):
                continue
            more = after if is_sample(rest) else []
            extra = next((n for n, text in enumerate(more) if not is_sample(text)), len(more))
            label = _clean_label(slot.label)
            out.append(FieldCandidate(
                name=field_name(label), label=label, type=guess_type(label),
                locator=ShapeLineLocator(paragraph=para.id, label=slot.anchor, tail=slot.tail, lines=1 + extra),
                rule="shape_line", confidence=_confidence(label) if slot.sure else "low",
            ))
    return out


def _row_boxes(table: Table) -> list[tuple[str, list[tuple[str, tuple[str, str]]]]]:
    """라벨 칸 오른쪽에 `□ 선택지` 하나짜리 칸이 이어진 줄마다 (라벨, [(문단 id, 이름)]). 라벨이 여러 행에 걸치면 그
    행들을 합친다."""
    grid = {(c.row, c.col): c for c in table.cells}
    out: list[tuple[str, list[tuple[str, tuple[str, str]]]]] = []
    for cell in sorted(table.cells, key=lambda c: (c.row, c.col)):
        if not _is_label(cell.text) or any(word in cell.text for word in MULTI_WORDS):
            continue
        found: list[tuple[str, tuple[str, str]]] = []
        for row in range(cell.row, cell.row + cell.row_span):
            at = grid.get((row, cell.col + cell.col_span))
            while at is not None:
                filled = [p for p in at.paragraphs if p.text.strip()]
                names = single_box(filled[0].text) if len(filled) == 1 else None
                if names is None:
                    break
                found.append((filled[0].id, names))
                at = grid.get((row, at.col + at.col_span))
        if len(found) > 1:
            out.append((_clean_label(cell.text), found))
    return out


def _row_candidates(document: Document) -> list[FieldCandidate]:
    """칸마다 선택지가 하나씩인 줄을 choice 하나로. 괄호를 뗀 이름이 겹치면 괄호까지 넣어 가른다."""
    out: list[FieldCandidate] = []
    for table in document.tables:
        for label, found in _row_boxes(table):
            short = [names[0] for _, names in found]
            options = tuple(full if short.count(name) > 1 else name for _, (name, full) in found)
            if len(set(options)) < len(options) or len(options) > ROW_MAX or max(map(len, options)) > ROW_OPTION_MAX:
                continue
            boxes = tuple(BoxRef(paragraph=pid, option=o) for (pid, _), o in zip(found, options, strict=True))
            out.append(FieldCandidate(
                name=field_name(label), label=label, type="choice", options=options,
                locator=CheckboxRowLocator(boxes=boxes), rule="checkbox_row", confidence=_confidence(label),
            ))
    return out


def _date_context(document: Document) -> dict[str, str]:
    """표 칸 안 문단마다 날짜의 이름이 될 글. 왼쪽 칸이 라벨이 아니면 같은 폭의 위쪽 라벨(열 머리)."""
    out: dict[str, str] = {}
    for table in document.tables:
        cells = sorted(table.cells, key=lambda c: (c.row, c.col))
        left_of = {(c.row, c.col + c.col_span): c for c in cells}
        for cell in cells:
            # 신청서 끝의 넓은 서명 칸은 위 칸과 상관이 없다. 날짜만 든 칸이고 폭이 같을 때만 열 머리로 본다
            alone = has_blank_date(cell.text) and not cell.text.strip(" 년월일0123456789\u3000_")
            above = [
                c for c in cells
                if alone and (c.col, c.col_span) == (cell.col, cell.col_span) and c.row < cell.row and _is_label(c.text)
            ]
            left = left_of.get((cell.row, cell.col))
            source = left if left is not None and _is_label(left.text) else (above[-1] if above else None)
            label = _clean_label(source.text) if source is not None else ""
            # 동의서를 통째로 담은 칸의 긴 글은 날짜의 이름이 아니다
            out.update({p.id: label for p in cell.paragraphs if len(label) <= SHORT_LABEL})
    return out


def _date_candidates(document: Document) -> list[FieldCandidate]:
    """월이나 일이 빈 `년 월 일` 마다 date, `~` 로 이어진 둘은 date_range 하나."""
    out: list[FieldCandidate] = []
    contexts = _date_context(document)
    for para, _ in _scoped_paragraphs(document):
        slots = date_slots(para.text)
        at = tail = 0
        while at < len(slots):
            slot = slots[at]
            ranged = at + 1 < len(slots) and is_date_range(para.text, slot, slots[at + 1])
            last = slots[at + 1] if ranged else slot
            if slot.blank or last.blank:
                head = _clean_label(para.text[tail : slot.start].rpartition("\n")[2].strip(" \u3000()（）[]<>※*-·○◦"))
                named = head if _is_label(head) and _confidence(head) == "high" else contexts.get(para.id, "")
                label = named or ("기간" if ranged else "날짜")
                out.append(FieldCandidate(
                    name=field_name(label), label=label, type="date_range" if ranged else "date",
                    locator=DateSlotLocator(paragraph=para.id, index=at), rule="date_slot",
                    confidence="high" if named else "low",
                ))
            tail = last.end
            at += 2 if ranged else 1
    return out


def _inline_candidates(document: Document, grouped: Collection[str] = ()) -> list[FieldCandidate]:
    """`성명(    )` 같은 빈 괄호마다 inline_slot, `□ 예 □ 아니오` 같은 칸 묶음마다 checkbox 후보. grouped 문단의 칸은
    이미 줄로 묶었다."""
    slots: list[FieldCandidate] = []
    boxes: list[FieldCandidate] = []
    titles = _box_titles(document)
    for para, context in _scoped_paragraphs(document):
        if "{{" in para.text:
            continue
        for label in slot_labels(para.text):
            slots.append(FieldCandidate(
                name=field_name(label), label=label, type=guess_type(label),
                locator=InlineSlotLocator(paragraph=para.id, label=label), rule="inline_slot",
                confidence=_confidence(label),
            ))
        options = tuple(box_options(para.text))
        if not options or para.id in grouped or para.id in titles:
            continue
        head = _clean_label(para.text[: min(para.text.index(b) for b in BOXES if b in para.text)]).rstrip(" (（[")
        # 칸마다 선택지 하나인 양식은 묶음 이름이 멀리 있다. 선택지 글이 "선택" 보다 알아보기 쉽다
        label = head or context or (options[0] if len(options) == 1 else "선택")
        boxes.append(FieldCandidate(
            name=field_name(label), label=label, type="choice", required=len(options) > 1, options=options,
            locator=CheckboxLocator(paragraph=para.id, options=options), rule="checkbox",
            confidence=_confidence(label) if (head or context) else "low",
        ))
    return slots + boxes


def _dedupe_names(candidates: list[FieldCandidate]) -> list[FieldCandidate]:
    seen: set[str] = set()
    out: list[FieldCandidate] = []
    for cand in candidates:
        name = cand.name
        n = 2
        while name in seen:
            name = f"{cand.name}_{n}"
            n += 1
        seen.add(name)
        out.append(cand if name == cand.name else cand.model_copy(update={"name": name}))
    return out


def detect_fields(document: Document) -> list[FieldCandidate]:
    """본문 기준 글, 표(오른쪽 빈 칸, 아래 빈 칸), 빈 괄호, 체크 칸, 체크 줄, 날짜 칸,
    XLSX 시트(오른쪽 빈 칸), PDF 폼 필드 순.
    PPTX 는 `라벨: 자리` 인 줄과 표를 본다. 같은 문서면 같은 목록과 순서."""
    candidates: list[FieldCandidate] = []
    if document.format == "pdf":
        candidates.extend(_form_candidates(document))
    elif document.format == "pptx":
        candidates.extend(_line_candidates(document))
        for table in document.tables:
            candidates.extend(_table_candidates(table))
    elif document.format == "xlsx":
        for table in document.tables:
            candidates.extend(_sheet_candidates(table))
    elif document.format in TEXT_FORMATS:
        candidates.extend(_anchor_candidates(document))
        for table in document.tables:
            candidates.extend(_table_candidates(table))
        rows = _row_candidates(document)
        grouped = {b.paragraph for c in rows if isinstance(c.locator, CheckboxRowLocator) for b in c.locator.boxes}
        candidates.extend(_inline_candidates(document, grouped))
        candidates.extend(rows)
        candidates.extend(_date_candidates(document))
    return _dedupe_names(candidates)
