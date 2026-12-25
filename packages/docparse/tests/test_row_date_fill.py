"""[test] 칸마다 하나씩인 체크 줄과 `년 월 일` 자리를 탐지한 후보 그대로 채우고 검증한다(DOCX, HWPX)."""

import pytest
from typing import Any
from pathlib import Path
from hwpx import HwpxDocument
from pydantic import ValidationError
from docx import Document as new_docx

from docparse import (
    TemplateField, TemplateSchema, TemplateValueError, fill, inspect, verify_fill, place_tokens, spot_ids_for,
    detect_fields, check_locators,
)

ROW = ["창업구분", "□ 예비창업자", "□ 개인사업자", "□ 법인(주식회사)"]
RANGE = "사업기간: 2026년   월   일 ~ 2026년   월   일"
VALUES: dict[str, Any] = {"창업구분": "개인사업자", "사업기간": "2026-03-05 ~ 2026-12-31", "날짜": "2026-02-01"}


def _form(tmp_path: Path, suffix: str) -> Path:
    path = tmp_path / f"form{suffix}"
    if suffix == ".docx":
        doc = new_docx()
        doc.add_paragraph(RANGE)
        doc.add_paragraph("   2026년    월    일")
        table = doc.add_table(rows=1, cols=4)
        for c, text in enumerate(ROW):
            table.cell(0, c).text = text
        doc.save(str(path))
        return path
    hwpx = HwpxDocument.new()
    hwpx.paragraphs[0].text = RANGE
    hwpx.add_paragraph("   2026년    월    일")
    grid = hwpx.add_table(1, 4)
    for c, text in enumerate(ROW):
        grid.set_cell_text(0, c, text)
    hwpx.save_to_path(path)
    return path


def _schema(path: Path) -> TemplateSchema:
    doc = inspect(path)
    return TemplateSchema(
        template_id="줄-v1", format=doc.format, kind="blank_form", source_hash="x",
        fields=tuple(c.to_field() for c in detect_fields(doc)),
    )


@pytest.mark.parametrize("suffix", [".docx", ".hwpx"])
def test_detected_row_and_dates_fill_and_verify(tmp_path: Path, suffix: str) -> None:
    path = _form(tmp_path, suffix)
    schema = _schema(path)
    assert {f.name for f in schema.fields} == set(VALUES) and check_locators(schema, inspect(path)) == []
    out = fill(path, schema, VALUES, tmp_path / f"out{suffix}")
    text = "\n".join(out.texts().values())
    assert "사업기간: 2026년 3월 5일 ~ 2026년 12월 31일" in text and "   2026년 2월 1일" in text
    assert "□ 예비창업자" in text and "■ 개인사업자" in text and "□ 법인(주식회사)" in text
    assert verify_fill(out, schema, VALUES).ok
    other = fill(tmp_path / f"out{suffix}", schema, {**VALUES, "창업구분": "예비창업자"}, tmp_path / f"again{suffix}")
    assert "□ 개인사업자" in "\n".join(other.texts().values())
    assert not verify_fill(other, schema, VALUES).ok


def test_bad_value_and_missing_slot_are_reported(tmp_path: Path) -> None:
    path = _form(tmp_path, ".docx")
    schema = _schema(path)
    with pytest.raises(TemplateValueError):
        fill(path, schema, {**VALUES, "날짜": "2월 1일"}, tmp_path / "x.docx")
    late = TemplateField.model_validate(
        {"name": "끝", "type": "date_range", "locator": {"kind": "date_slot", "paragraph": "p1"}}
    )
    box = {"kind": "checkbox_row", "boxes": [{"paragraph": "t0r0c1p0", "option": "예비창업자"},
                                            {"paragraph": "t0r0c2p0", "option": "없음"}]}
    lost = TemplateField.model_validate({"name": "구분", "type": "choice", "locator": box})
    issues = check_locators(schema.model_copy(update={"fields": (late, lost)}), inspect(path))
    assert issues == ["끝: p1 에 년 월 일 자리가 2개 없다", "구분: 선택지 칸이 없다 t0r0c2p0 없음"]
    assert spot_ids_for(inspect(path), lost.locator) == ["t0r0c1p0", "t0r0c2p0"]
    with pytest.raises(ValueError, match="날짜 칸"):
        place_tokens(path, [late], tmp_path / "y.docx")


@pytest.mark.parametrize("field", [
    {"name": "a", "type": "text", "locator": {"kind": "date_slot", "paragraph": "p0"}},
    {"name": "a", "type": "choice", "locator": {"kind": "checkbox_row", "boxes": [
        {"paragraph": "p0", "option": "예"}, {"paragraph": "p1", "option": "예"}]}},
])
def test_row_and_date_locators_reject_bad_shapes(field: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TemplateField.model_validate(field)
