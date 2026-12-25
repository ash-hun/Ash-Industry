"""[test] 폼 글꼴: 한글 값이 든 필드만 한글 글꼴로 바꾼 사본, 바꿀 것이 없거나 글꼴이 없을 때."""

import pytest
from pathlib import Path
from pypdf import PdfReader
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from docparse import TemplateSchema, fill, inspect, render, parser_registry
from docparse.render.form_font_service import FONT_NAME, embed_form_font
from docparse.render.render_service import LibreOfficeRenderer


@pytest.fixture
def font_path(tmp_path: Path) -> Path:
    glyphs = {".notdef": 0x0, "space": 0x20, "a": 0x61, "hong": 0xD64D, "gil": 0xAE38, "dong": 0xB3D9}
    pen = TTGlyphPen(None)
    for step, point in enumerate(((0, 0), (0, 700), (700, 700), (700, 0))):
        (pen.lineTo if step else pen.moveTo)(point)
    pen.closePath()
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder(list(glyphs))
    builder.setupCharacterMap({code: name for name, code in glyphs.items() if code})
    builder.setupGlyf(dict.fromkeys(glyphs, pen.glyph()))
    builder.setupHorizontalMetrics(dict.fromkeys(glyphs, (800, 0)))
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "Test", "styleName": "Regular", "psName": "Test-Regular"})
    builder.setupOS2()
    builder.setupPost()
    path = tmp_path / "test.ttf"
    builder.save(str(path))
    return path


def _filled(form: Path, out: Path, name: str) -> Path:
    schema = TemplateSchema.model_validate({
        "template_id": "휴가-v1", "format": "pdf", "kind": "blank_form", "source_hash": "x",
        "fields": [
            {"name": "성명", "locator": {"kind": "form_field", "name": "name"}},
            {"name": "날짜", "locator": {"kind": "form_field", "name": "date"}},
        ],
    })
    fill(form, schema, {"성명": name, "날짜": "2026-12-01"}, out)
    return out


def test_only_korean_values_get_the_font(pdf_form_path: Path, tmp_path: Path, font_path: Path) -> None:
    filled = _filled(pdf_form_path, tmp_path / "filled.pdf", "홍길동")
    before = filled.read_bytes()
    out = tmp_path / "drawn.pdf"
    assert embed_form_font(filled, out, font_path) is True
    assert filled.read_bytes() == before
    styles = {str(a.get_object()["/T"]): str(a.get_object().get("/DA", "")) for a in PdfReader(out).pages[0]["/Annots"]}
    assert styles["name"].startswith(FONT_NAME) and FONT_NAME not in styles["date"]
    assert [f.value for f in inspect(out).fields] == ["2026-12-01", "홍길동"]


def test_nothing_to_change_writes_nothing(pdf_form_path: Path, tmp_path: Path, font_path: Path) -> None:
    out = tmp_path / "drawn.pdf"
    assert embed_form_font(_filled(pdf_form_path, tmp_path / "en.pdf", "Hong"), out, font_path) is False
    assert not out.exists()


@pytest.mark.parametrize("has_font", [True, False])
def test_png_draws_the_copy_only_when_a_font_exists(
    pdf_form_path: Path, tmp_path: Path, font_path: Path, monkeypatch: pytest.MonkeyPatch, has_font: bool,
) -> None:
    filled = _filled(pdf_form_path, tmp_path / "filled.pdf", "홍길동")
    drawn: list[bool] = []

    class Renderer(LibreOfficeRenderer):
        def to_png(self, pdf: Path, out_dir: Path, dpi: int = 110) -> list[Path]:
            assert pdf.name == "filled.pdf"
            drawn.append(pdf.read_bytes() != filled.read_bytes())
            return [out_dir / f"{pdf.stem}-1.png"]

    monkeypatch.setattr(parser_registry, "korean_font", lambda: font_path if has_font else None)
    out = tmp_path / "r"
    assert render(filled, "png", out, renderer=Renderer()) == [out / "filled-1.png"]
    assert drawn == [has_font]
    assert (out / "filled.pdf").read_bytes() == filled.read_bytes()
