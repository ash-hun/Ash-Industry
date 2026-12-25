"""[service] 확장자로 어댑터를 고르는 입구. 에이전트 쪽은 이 함수들만 부른다."""

import shutil
import tempfile
from pathlib import Path
from typing import Any, Literal
from collections.abc import Mapping, Sequence

from docparse.template.template_schema import (
    TemplateField, TemplateSchema, TemplateValueError, validate_values, build_assignments,
)
from docparse.render.spot_finder import MAX_SPOTS, svg_boxes, page_spots, image_boxes, assign_colors
from docparse.render.form_font_service import korean_font, embed_form_font
from docparse.render.render_service import LibreOfficeRenderer, page_count
from docparse.adapters.pdf_adapter import PdfAdapter, field_spots
from docparse.document_model import Document, SpotMap, cell_id
from docparse.adapters.docx_adapter import DocxAdapter
from docparse.adapters.hwpx_adapter import HwpxAdapter
from docparse.adapters.pptx_adapter import PptxAdapter
from docparse.adapters.xlsx_adapter import XlsxAdapter
from docparse.render.rhwp_renderer import RhwpRenderer
from docparse.parser_protocol import FormatAdapter
from docparse.edit_plan import EditPlan

RenderFormat = Literal["html", "pdf", "png"]

_ADAPTERS: tuple[FormatAdapter, ...] = (DocxAdapter(), XlsxAdapter(), HwpxAdapter(), PptxAdapter(), PdfAdapter())
SUPPORTED_SUFFIXES: tuple[str, ...] = tuple(s for a in _ADAPTERS for s in a.suffixes)
# HWP 는 읽기만 하고 결과는 HWPX 로 쓴다. LibreOffice 는 HWPX 를 열지 못해 rhwp 가 그린다
WRITE_SUFFIX: dict[str, str] = {".hwp": ".hwpx"}
RHWP_SUFFIXES: tuple[str, ...] = (".hwpx", ".hwp")
# 글을 넣을 수 있는 자리. 체크 칸, 날짜 칸, PDF 폼 필드는 {{이름}} 글을 둘 곳이 아니다
TOKEN_KINDS = ("table_cell", "anchor_text", "sheet_cell", "shape_text", "shape_line", "inline_slot")
# 잠금이 호출 사이에 걸려야 렌더가 한 번에 하나씩 돈다
_RHWP = RhwpRenderer()
_OFFICE = LibreOfficeRenderer()
# 화면이 보여 주는 쪽 수(문서 첨부의 pages)와 같다
SPOT_PAGES = 60


class UnsupportedFormat(ValueError):
    pass


def adapter_for(path: Path) -> FormatAdapter:
    suffix = path.suffix.lower()
    for adapter in _ADAPTERS:
        if suffix in adapter.suffixes:
            return adapter
    raise UnsupportedFormat(f"지원하지 않는 형식: {suffix or '(확장자 없음)'}")


def output_suffix(path: Path) -> str:
    """편집이나 채우기 결과 파일의 확장자. 원본 확장자 그대로이고 .hwp 만 .hwpx 다."""
    suffix = path.suffix.lower()
    return WRITE_SUFFIX.get(suffix, path.suffix)


def inspect(path: Path) -> Document:
    return adapter_for(path).inspect(path)


def apply(path: Path, plan: EditPlan, out_path: Path) -> Document:
    """원본은 두고 out_path 에 저장한다. 같은 계획을 같은 원본에 다시 적용하면 같은 결과다."""
    return adapter_for(path).replace(path, plan, out_path)


def fill(path: Path, schema: TemplateSchema, values: Mapping[str, Any], out_path: Path) -> Document:
    """값을 검사하고 로케이터마다 넣어 out_path 에 저장한다. 원본은 두고, 같은 값이면 같은 결과."""
    if path.suffix.lower() != f".{schema.format}":
        raise UnsupportedFormat(f"템플릿은 {schema.format} 인데 파일은 {path.suffix or '(확장자 없음)'}")
    issues = validate_values(schema, values)
    if issues:
        raise TemplateValueError(issues)
    return adapter_for(path).fill(path, build_assignments(schema, values), out_path)


def place_tokens(path: Path, fields: Sequence[TemplateField], out_path: Path) -> Document:
    """빈 양식의 자리마다 `{{이름}}` 을 넣은 사본을 out_path 에 저장한다. 원본은 두고 같은 필드면 같은 결과.
    토큰은 값 검사를 통과하지 못하므로 검사 없이 어댑터에 바로 넘긴다."""
    bad = [f.name for f in fields if f.locator.kind not in TOKEN_KINDS]
    if bad:
        raise ValueError(f"자리표시자를 둘 수 없는 자리(체크 칸, 날짜 칸, 폼 필드, 자리표시자): {', '.join(bad)}")
    return adapter_for(path).fill(path, {f.locator: f"{{{{{f.name}}}}}" for f in fields}, out_path)


def to_html(path: Path) -> str:
    return adapter_for(path).to_html(path)


def render(
    path: Path, fmt: RenderFormat, out_dir: Path, renderer: LibreOfficeRenderer | None = None,
    hwp_renderer: RhwpRenderer | None = None,
) -> list[Path]:
    """html 은 어댑터가, pdf 와 png 는 HWP 계열이면 rhwp 가, PDF 원본이면 pdftoppm 만(폼 값의 한글 글꼴을 넣어),
    나머지는 LibreOffice 가 만든다. 만든 파일 경로 목록."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if fmt == "html":
        target = out_dir / f"{path.stem}.html"
        target.write_text(to_html(path), encoding="utf-8")
        return [target]
    if path.suffix.lower() in RHWP_SUFFIXES:
        rhwp = hwp_renderer or _RHWP
        return [rhwp.to_pdf(path, out_dir)] if fmt == "pdf" else rhwp.to_png(path, out_dir)
    office = renderer or _OFFICE
    if path.suffix.lower() == ".pdf":
        # 원본이 이미 PDF 다. 보여 줄 파일이 렌더 폴더 안에 모이도록 사본을 둔다
        copy = out_dir / f"{path.stem}.pdf"
        if copy.resolve() != path.resolve():
            shutil.copyfile(path, copy)
        return [copy] if fmt == "pdf" else _form_png(copy, out_dir, office)
    pdf = office.to_pdf(path, out_dir)
    if fmt == "pdf":
        return [pdf]
    return office.to_png(pdf, out_dir)


def _form_png(pdf: Path, out_dir: Path, office: LibreOfficeRenderer) -> list[Path]:
    """한글 값이 든 폼은 글꼴을 넣은 임시 사본으로 그린다. 보여 줄 PDF 는 그대로 둔다."""
    font = korean_font()
    if font is None:
        return office.to_png(pdf, out_dir)
    with tempfile.TemporaryDirectory() as tmp:
        # 그림 이름이 PDF 이름을 따르므로 사본도 같은 이름이다
        drawn = Path(tmp) / pdf.name
        return office.to_png(drawn if embed_form_font(pdf, drawn, font) else pdf, out_dir)


def locate(
    path: Path, renderer: LibreOfficeRenderer | None = None, hwp_renderer: RhwpRenderer | None = None,
) -> SpotMap:
    """문단과 칸이 쪽 그림의 어디에 있는지. 자리마다 배경색을 칠한 임시 사본을 그려 색을 찾는다. 원본은 두고 사본은
    지우며, 같은 파일이면 같은 결과다. 빈 칸도 찾는다. 앞 SPOT_PAGES 쪽까지만 본다."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return field_spots(path)
    if suffix in WRITE_SUFFIX:
        # 사본이 HWPX 라 원본 HWP 의 그림과 줄이 다를 수 있다
        raise UnsupportedFormat(f"{suffix} 는 그림에서 자리를 찾지 못한다. 저장한 결과(HWPX)에서는 된다")
    adapter = adapter_for(path)
    colors = assign_colors(_spot_ids(adapter.inspect(path)))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        painted = work / f"spots{suffix}"
        adapter.paint(path, colors, painted)
        if suffix in RHWP_SUFFIXES:
            pages, svgs = (hwp_renderer or _RHWP).to_svg(painted, SPOT_PAGES)
            found = [svg_boxes(svg, colors) for svg in svgs]
        else:
            office = renderer or _OFFICE
            pdf = office.to_pdf(painted, work)
            pages = page_count(pdf)
            found = [image_boxes(png, colors) for png in office.to_flat_png(pdf, work, SPOT_PAGES)]
    return SpotMap(pages=pages, spots=tuple(s for n, boxes in enumerate(found, start=1) for s in page_spots(n, boxes)))


def _spot_ids(document: Document) -> list[str]:
    """고칠 수 있는 id 전부. XLSX 는 값 없는 칸이 구조에 없어 쓰인 범위 안의 빈 칸을 더한다(양식 후보가 거기 있다)."""
    ids = list(document.texts())
    if document.format != "xlsx":
        return ids
    known = set(ids)
    for table in document.tables:
        if table.rows * table.cols > MAX_SPOTS:
            continue
        ids.extend(
            cid for r in range(table.rows) for c in range(table.cols)
            if (cid := cell_id(table.index, r, c)) not in known
        )
    return ids
