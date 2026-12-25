"""[service] 문단과 칸마다 배정한 배경색을 렌더 결과에서 찾아 쪽 안 좌표로 바꾼다. 순수 함수만."""

import re
import sys
from PIL import Image
from pathlib import Path
from collections.abc import Mapping, Sequence

from docparse.template.template_schema import (
    AnyLocator, CheckboxLocator, FormFieldLocator, SheetCellLocator, ShapeTextLocator, TableCellLocator,
    AnchorTextLocator, InlineSlotLocator, DateSlotLocator, CheckboxRowLocator, ShapeLineLocator,
)
from docparse.document_model import Document, Spot, cell_id, form_field_id

Box = tuple[float, float, float, float]

# 채널마다 4씩 벌려 PDF 가 색을 소수로 적으며 1쯤 달라져도 이웃 색과 겹치지 않게 한다
STEP = 4
LEVELS = 56
MAX_SPOTS = 10_000
CELL_PARAGRAPH = re.compile(r"^(t\d+r\d+c\d+)p\d+$")
SVG_SIZE = re.compile(r'<svg[^>]*\bwidth="([\d.]+)"[^>]*\bheight="([\d.]+)"')
SVG_RECT = re.compile(
    r'<rect x="([-\d.]+)" y="([-\d.]+)" width="([\d.]+)" height="([\d.]+)"[^>]*\bfill="#([0-9a-fA-F]{6})"'
)


def assign_colors(ids: Sequence[str]) -> dict[str, str]:
    """id 마다 다른 색(`RRGGBB`). 같은 순서면 같은 색이다. MAX_SPOTS 를 넘는 id 는 뺀다."""
    # ponytail: 문서에 이미 같은 색이 있으면 그 자리까지 묶인다, 실제 양식에서 보이면 쓰인 색을 빼고 배정한다
    out: dict[str, str] = {}
    for n, item in enumerate(ids[:MAX_SPOTS]):
        red, green, blue = n % LEVELS, n // LEVELS % LEVELS, n // (LEVELS * LEVELS)
        out[item] = f"{16 + red * STEP:02X}{16 + green * STEP:02X}{200 + blue * STEP:02X}"
    return out


def image_boxes(path: Path, colors: Mapping[str, str]) -> dict[str, Box]:
    """가장자리를 섞지 않고(antialias 없이) 그린 쪽 그림에서 색마다 둘러싼 상자. 값은 쪽 크기 대비 0에서 1."""
    # 픽셀 하나를 정수 하나로 읽어 줄마다 집합 연산으로 찾는다. 픽셀을 하나씩 도는 것보다 훨씬 빠르다
    keys = {int.from_bytes(bytes.fromhex(f"{color}FF"), sys.byteorder): item for item, color in colors.items()}
    with Image.open(path) as source:
        image = source.convert("RGBA")
    width, height = image.size
    pixels = memoryview(image.tobytes()).cast("I")
    boxes: dict[str, list[int]] = {}
    for y in range(height):
        row = pixels[y * width : (y + 1) * width].tolist()
        for value in keys.keys() & set(row):
            left, right = row.index(value), width - row[::-1].index(value)
            box = boxes.setdefault(keys[value], [left, y, right, y + 1])
            box[0], box[2], box[3] = min(box[0], left), max(box[2], right), y + 1
    return {i: (b[0] / width, b[1] / height, b[2] / width, b[3] / height) for i, b in boxes.items()}


def svg_boxes(svg: str, colors: Mapping[str, str]) -> dict[str, Box]:
    """rhwp 가 그린 SVG 의 배경 사각형에서 색마다 둘러싼 상자. 값은 쪽 크기 대비 0에서 1."""
    size = SVG_SIZE.search(svg)
    if size is None:
        return {}
    width, height = float(size.group(1)), float(size.group(2))
    by_color = {color: item for item, color in colors.items()}
    boxes: dict[str, Box] = {}
    for m in SVG_RECT.finditer(svg):
        item = by_color.get(m.group(5).upper())
        if item is None:
            continue
        x, y, w, h = (float(m.group(k)) for k in range(1, 5))
        box = (x / width, y / height, (x + w) / width, (y + h) / height)
        boxes[item] = _union(boxes[item], box) if item in boxes else box
    return boxes


def _union(a: Box, b: Box) -> Box:
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def page_spots(page: int, boxes: Mapping[str, Box]) -> list[Spot]:
    """상자를 Spot 으로. 문단 배경이 칸 배경을 덮으므로 칸은 안쪽 문단까지 합친다. 쪽 밖은 잘라 낸다."""
    merged = dict(boxes)
    for item, box in boxes.items():
        if m := CELL_PARAGRAPH.match(item):
            parent = m.group(1)
            merged[parent] = _union(merged[parent], box) if parent in merged else box
    out: list[Spot] = []
    for item in sorted(merged):
        x0, y0, x1, y1 = (min(max(v, 0.0), 1.0) for v in merged[item])
        if x1 > x0 and y1 > y0:
            out.append(Spot(
                id=item, page=page, x=round(x0, 4), y=round(y0, 4), w=round(x1 - x0, 4), h=round(y1 - y0, 4),
            ))
    return out


def spot_id_for(document: Document, locator: AnyLocator) -> str:
    """로케이터의 값이 들어갈 자리의 id. 한 자리로 정할 수 없으면 빈 글."""
    if isinstance(locator, TableCellLocator):
        return cell_id(locator.table, locator.row, locator.col)
    if isinstance(locator, InlineSlotLocator | CheckboxLocator | DateSlotLocator | ShapeLineLocator):
        return locator.paragraph
    if isinstance(locator, CheckboxRowLocator):
        return locator.boxes[0].paragraph
    if isinstance(locator, ShapeTextLocator):
        return f"s{locator.slide}sh{locator.shape}p0"
    if isinstance(locator, FormFieldLocator):
        return form_field_id(locator.name)
    if isinstance(locator, SheetCellLocator):
        return _sheet_spot(document, locator)
    if isinstance(locator, AnchorTextLocator):
        return _anchor_spot(document, locator.after)
    return ""


def spot_ids_for(document: Document, locator: AnyLocator) -> list[str]:
    """로케이터가 쓰는 자리 전부. 칸마다 선택지가 하나씩인 줄은 칸마다 하나다."""
    if isinstance(locator, CheckboxRowLocator):
        return [b.paragraph for b in locator.boxes]
    if isinstance(locator, ShapeLineLocator):
        return list(locator.paragraphs)
    return [s] if (s := spot_id_for(document, locator)) else []


def _sheet_spot(document: Document, locator: SheetCellLocator) -> str:
    table = next((t for t in document.tables if t.name == locator.sheet), None)
    m = re.fullmatch(r"([A-Z]+)(\d+)", locator.cell)
    if table is None or m is None:
        return ""
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - ord("A") + 1
    return cell_id(table.index, int(m.group(2)) - 1, col - 1)


def _anchor_spot(document: Document, after: str) -> str:
    """fill 과 같은 규칙: 기준 글 뒤에 글이 있으면 그 문단, 없으면 다음 문단."""
    paragraphs = document.paragraphs
    for i, para in enumerate(paragraphs):
        at = para.text.find(after)
        if at < 0:
            continue
        if para.text[at + len(after) :].strip():
            return para.id
        following = next((p for p in paragraphs[i + 1 :] if after not in p.text), None)
        return following.id if following is not None else para.id
    return ""
