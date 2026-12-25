import pytest
from lxml import etree
from typing import Any
from pathlib import Path
from hwpx import HwpxDocument
from PIL import Image, ImageDraw

from docparse.template.template_schema import (
    AnyLocator, AnchorTextLocator, CheckboxLocator, FormFieldLocator, PlaceholderLocator, SheetCellLocator,
    ShapeTextLocator, TableCellLocator,
)
from docparse.render.spot_finder import MAX_SPOTS, svg_boxes, page_spots, image_boxes, assign_colors
from docparse.render.rhwp_renderer import rhwp_available
from docparse.parser_registry import UnsupportedFormat
from docparse import inspect, locate, spot_id_for
import docparse.parser_registry as registry


class FlatRenderer:
    """LibreOffice 대신 칠한 사본의 색을 세로 띠로 그린다. 색을 배정하고 되찾는 길만 본다."""

    def __init__(self, colors: dict[str, str]) -> None:
        self.colors = colors

    def to_pdf(self, path: Path, out_dir: Path) -> Path:
        return path

    def to_flat_png(self, pdf: Path, out_dir: Path, last_page: int, dpi: int = 72) -> list[Path]:
        image = Image.new("RGB", (len(self.colors) * 10, 20), "white")
        draw = ImageDraw.Draw(image)
        for n, color in enumerate(self.colors.values()):
            draw.rectangle((n * 10, 5, n * 10 + 9, 14), fill=f"#{color}")
        target = out_dir / "flat-1.png"
        image.save(target)
        return [target]


def test_assign_colors_is_stable_unique_and_capped() -> None:
    ids = [f"p{n}" for n in range(MAX_SPOTS + 5)]
    colors = assign_colors(ids)
    assert colors == assign_colors(ids)
    assert len(colors) == len(set(colors.values())) == MAX_SPOTS
    assert all(len(c) == 6 for c in colors.values())


def test_image_boxes_are_page_ratios(tmp_path: Path) -> None:
    colors = assign_colors(["p0", "p1"])
    image = Image.new("RGB", (100, 200), "white")
    ImageDraw.Draw(image).rectangle((10, 20, 59, 39), fill=f"#{colors['p0']}")
    path = tmp_path / "page.png"
    image.save(path)
    assert image_boxes(path, colors) == {"p0": (0.1, 0.1, 0.6, 0.2)}


def test_svg_boxes_join_rects_of_one_color() -> None:
    color = assign_colors(["t0r0c0"])["t0r0c0"].lower()
    svg = (
        '<svg xmlns="x" width="200" height="100"><rect x="0" y="0" width="200" height="100" fill="#ffffff"/>'
        f'<rect x="20" y="10" width="40" height="10" fill="#{color}"/>'
        f'<rect x="20" y="20" width="80" height="10" fill="#{color}"/></svg>'
    )
    assert svg_boxes(svg, assign_colors(["t0r0c0"])) == {"t0r0c0": (0.1, 0.1, 0.5, 0.3)}
    assert svg_boxes("<svg/>", assign_colors(["t0r0c0"])) == {}


def test_page_spots_grow_cell_over_its_paragraphs_and_clip() -> None:
    boxes = {"t0r0c0p0": (0.2, 0.2, 0.4, 0.3), "t0r0c0": (0.1, 0.25, 0.4, 0.5), "p0": (-0.1, 0.9, 0.5, 1.2)}
    spots = {s.id: s for s in page_spots(2, boxes)}
    cell, para = spots["t0r0c0"], spots["p0"]
    assert (cell.page, cell.x, cell.y, cell.w, cell.h) == (2, 0.1, 0.2, 0.3, 0.3)
    assert (para.x, para.y, para.w, para.h) == (0.0, 0.9, 0.5, 0.1)


def test_locate_finds_every_id_and_leaves_source(
    docx_path: Path, pptx_path: Path, xlsx_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(registry, "page_count", lambda _: 1)
    for path in (docx_path, pptx_path, xlsx_path):
        before = path.read_bytes()
        ids = registry._spot_ids(inspect(path))
        renderer: Any = FlatRenderer(assign_colors(ids))
        found = locate(path, renderer=renderer)
        assert found.pages == 1 and {s.id for s in found.spots} == set(ids)
        assert found == locate(path, renderer=renderer) and path.read_bytes() == before
    # XLSX 는 값 없는 칸도 찾는다
    assert "t0r3c1" in ids and "t0r3c1" not in inspect(xlsx_path).texts()


@pytest.mark.parametrize("name", ["docx_path", "pptx_path", "xlsx_path"])
def test_paint_keeps_text(name: str, tmp_path: Path, request: pytest.FixtureRequest) -> None:
    path: Path = request.getfixturevalue(name)
    out = tmp_path / f"painted{path.suffix}"
    colors = assign_colors(registry._spot_ids(inspect(path)))
    registry.adapter_for(path).paint(path, colors, out)
    painted = inspect(out).texts()
    assert {i: painted[i] for i in inspect(path).texts()} == inspect(path).texts()


@pytest.mark.skipif(not rhwp_available(), reason="rhwp 네이티브 모듈을 이 환경에서 열 수 없다")
def test_locate_hwpx_cells_and_body(hwpx_path: Path) -> None:
    found = locate(hwpx_path)
    spots = {s.id: s for s in found.spots}
    assert found.pages == 1 and {"p0", "p3", "t0r0c1", "t0r1c1", "t1r0c1"} <= set(spots)
    assert spots["t0r0c1"].x > spots["t0r0c0"].x and spots["p1"].y > spots["p0"].y


def test_locate_pdf_reads_widget_rects_and_hwp_is_refused(pdf_form_path: Path, hwp_path: Path) -> None:
    name = {s.id: s for s in locate(pdf_form_path).spots}["f:name"]
    assert (name.page, name.x, name.y) == (1, round(120 / 595, 4), round((842 - 760) / 842, 4))
    with pytest.raises(UnsupportedFormat):
        locate(hwp_path)


def test_spot_id_for_each_locator(form_docx_path: Path, form_xlsx_path: Path) -> None:
    doc, sheet = inspect(form_docx_path), inspect(form_xlsx_path)
    cases: list[tuple[AnyLocator, str]] = [
        (TableCellLocator(table=0, row=1, col=1), "t0r1c1"),
        (CheckboxLocator(paragraph="t0r1c1p0", options=("예",)), "t0r1c1p0"),
        (AnchorTextLocator(after="소속:"), "p1"),
        (AnchorTextLocator(after="출장 목적"), "p3"),
        (AnchorTextLocator(after="없는 글"), ""),
        (ShapeTextLocator(slide=1, shape=2), "s1sh2p0"),
        (FormFieldLocator(name="a.b"), "f:a.b"),
        (PlaceholderLocator(token="{{이름}}"), ""),
    ]
    assert [spot_id_for(doc, loc) for loc, _ in cases] == [want for _, want in cases]
    assert spot_id_for(sheet, SheetCellLocator(sheet="신청", cell="AB3")) == "t0r2c27"
    assert spot_id_for(sheet, SheetCellLocator(sheet="없음", cell="A1")) == ""


def test_paint_hwpx_keeps_saved_line_layout(hwpx_path: Path, tmp_path: Path) -> None:
    # 줄 배치가 지워지면 rhwp 가 다시 계산해 뒤의 자리가 밀린다
    source, out = tmp_path / "source.hwpx", tmp_path / "painted.hwpx"
    with HwpxDocument.open(hwpx_path) as doc:
        for para in [e for e in doc.sections[0].element.iter() if e.tag.endswith("}p")]:
            etree.SubElement(para, para.tag[:-1] + "linesegarray")
        doc.sections[0].mark_dirty()
        doc.save_to_path(source)
    before = _layout_count(source)
    colors = assign_colors(registry._spot_ids(inspect(source)))
    registry.adapter_for(source).paint(source, colors, out)
    assert before > 0 and _layout_count(out) == before


def _layout_count(path: Path) -> int:
    with HwpxDocument.open(path) as doc:
        return sum(e.tag.endswith("}linesegarray") for e in doc.sections[0].element.iter())
