"""[service] 편집과 양식 채우기 결과 검증. 다시 읽은 구조를 계획이나 값과 대조한다. 순수 함수."""

from typing import Any
from collections.abc import Mapping
from pydantic import BaseModel, ConfigDict

from docparse.template.template_schema import (
    CheckboxLocator, TableCellLocator, TemplateSchema, SheetCellLocator, ShapeTextLocator, FormFieldLocator,
    ShapeLineLocator, InlineSlotLocator, PlaceholderLocator, CheckboxRowLocator, DateSlotLocator, dates_in,
    render_value, validate_values,
)
from docparse.template.slot_text import BOX_CHECKED, date_at, line_span, box_positions
from docparse.document_model import Document, cell_id
from docparse.edit_plan import EditPlan

PLACEHOLDER = "{{"


class VerifyResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    ok: bool
    issues: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()


def _related(a: str, b: str) -> bool:
    """셀과 그 안의 문단(t0r1c1 과 t0r1c1p0)은 한쪽이 바뀌면 다른 쪽도 바뀐다."""
    return a == b or a.startswith(b + "p") or b.startswith(a + "p")


def verify_edit(before: Document, after: Document, plan: EditPlan) -> VerifyResult:
    """검사: 대상마다 계획한 글이 들어갔는가, 계획 밖이 바뀌지 않았는가, 구조(id)가 남았는가, {{ 가 남지 않았는가."""
    old = before.texts()
    new = after.texts()
    issues: list[str] = []
    targets = [r.target for r in plan.replacements]
    for item in plan.replacements:
        if item.target not in new:
            issues.append(f"결과에 없는 대상: {item.target}")
        elif new[item.target] != item.text:
            issues.append(f"계획과 다른 글: {item.target}")
    missing = sorted(set(old) - set(new))
    if missing:
        issues.append(f"사라진 항목 {len(missing)}개: {', '.join(missing[:5])}")
    changed = sorted(i for i in old if i in new and old[i] != new[i])
    outside = [i for i in changed if not any(_related(i, t) for t in targets)]
    if outside:
        issues.append(f"계획 밖이 바뀜: {', '.join(outside[:5])}")
    leftover = sorted(i for i, t in new.items() if PLACEHOLDER in t)
    if leftover:
        issues.append(f"자리표시자가 남음: {', '.join(leftover[:5])}")
    return VerifyResult(ok=not issues, issues=tuple(issues), changed=tuple(changed))


def _sheet_text(after: Document, sheet: str, address: str) -> str:
    table = next((t for t in after.tables if t.name == sheet), None)
    if table is None:
        return ""
    return next((c.text for c in table.cells if c.address == address), "")


def _checked_boxes(texts: Mapping[str, str], loc: CheckboxRowLocator) -> set[str]:
    out: set[str] = set()
    for box in loc.boxes:
        text = texts.get(box.paragraph, "")
        at = (box_positions(text, (box.option,)) or {}).get(box.option)
        if at is not None and text[at] == BOX_CHECKED:
            out.add(box.option)
    return out


def verify_fill(after: Document, schema: TemplateSchema, values: Mapping[str, Any]) -> VerifyResult:
    """검사: 값이 스키마에 맞는가, 필드의 {{이름}} 이 남지 않았는가, 채운 값이 제자리에 있는가."""
    issues = validate_values(schema, values)
    if issues:
        return VerifyResult(ok=False, issues=tuple(issues))
    texts = after.texts()
    changed: list[str] = []
    for item in schema.fields:
        loc = item.locator
        expected = render_value(item, values.get(item.name))
        if isinstance(loc, PlaceholderLocator):
            left = sorted(i for i, t in texts.items() if loc.token in t)
            if left:
                issues.append(f"자리표시자가 남음: {loc.token} ({', '.join(left[:5])})")
                continue
        if not expected:
            continue
        if isinstance(loc, TableCellLocator):
            cid = cell_id(loc.table, loc.row, loc.col)
            found = texts.get(cid) == expected
        elif isinstance(loc, SheetCellLocator):
            found = _sheet_text(after, loc.sheet, loc.cell) == expected
        elif isinstance(loc, ShapeTextLocator):
            prefix = f"s{loc.slide}sh{loc.shape}p"
            found = "\n".join(t for i, t in texts.items() if i.startswith(prefix)) == expected
        elif isinstance(loc, ShapeLineLocator):
            text = texts.get(loc.paragraph, "")
            span = line_span(text, loc.label, loc.tail)
            rest = "".join(texts.get(p, "") for p in loc.paragraphs[1:])
            found = span is not None and text[span[0] : span[1]].strip() == expected and not rest.strip()
        elif isinstance(loc, FormFieldLocator):
            found = any(f.name == loc.name and f.value == expected for f in after.fields)
        elif isinstance(loc, CheckboxLocator):
            text = texts.get(loc.paragraph, "")
            positions = box_positions(text, loc.options) or {}
            found = {o for o, at in positions.items() if text[at] == BOX_CHECKED} == {expected}
        elif isinstance(loc, CheckboxRowLocator):
            found = _checked_boxes(texts, loc) == {expected}
        elif isinstance(loc, DateSlotLocator):
            text = texts.get(loc.paragraph, "")
            found = all(date_at(text, loc.index + n) == value for n, value in enumerate(dates_in(expected)))
        elif isinstance(loc, InlineSlotLocator):
            found = expected in texts.get(loc.paragraph, "")
        else:
            # 자리표시자와 기준 글 뒤는 문단 일부라 값이 들어 있는지만 본다
            found = any(expected in t for t in texts.values())
        if found:
            changed.append(item.name)
        else:
            issues.append(f"값이 제자리에 없음: {item.name}")
    return VerifyResult(ok=not issues, issues=tuple(issues), changed=tuple(changed))
