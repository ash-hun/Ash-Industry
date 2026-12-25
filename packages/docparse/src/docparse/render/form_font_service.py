"""[service] 폼에 적힌 한글을 그림으로 그릴 수 있게, 그릴 사본의 글 필드에 시스템의 한글 글꼴을 넣는다."""

import re
import shutil
import subprocess
from io import BytesIO
from typing import Any
from pathlib import Path
from pypdf import PdfWriter
from functools import lru_cache
from pypdf.generic._font import Font
from pypdf.generic import DictionaryObject, NameObject, TextStringObject

FONT_NAME = NameObject("/DocparseKo")
DA_FONT = re.compile(r"/\S+(?=\s+[-\d.]+\s+Tf)")
DEFAULT_DA = "/Helv 0 Tf 0 g"


@lru_cache(maxsize=1)
def korean_font() -> Path | None:
    """한글이 있는 TrueType 글꼴 파일. fontconfig 가 없거나 .ttf 가 아니면 None."""
    fc_match = shutil.which("fc-match")
    if fc_match is None:
        return None
    try:
        done = subprocess.run(
            [fc_match, "-f", "%{file}", "NanumGothic:lang=ko"], capture_output=True, timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    path = Path(done.stdout.decode(errors="replace").strip())
    return path if path.suffix.lower() == ".ttf" and path.is_file() else None


def _resolved(node: Any) -> Any:
    return node.get_object() if node is not None else None


def _wide_fields(writer: PdfWriter) -> list[Any]:
    """영문 글꼴로 못 그리는 값이 든 글 필드와 선택 필드의 위젯."""
    out: list[Any] = []
    for page in writer.pages:
        for ref in _resolved(page.get("/Annots")) or []:
            annot = ref.get_object()
            if annot.get("/Subtype") != "/Widget" or annot.get_inherited("/FT") not in ("/Tx", "/Ch"):
                continue
            if not str(annot.get_inherited("/V") or "").isascii():
                out.append(annot)
    return out


def embed_form_font(pdf: Path, out_path: Path, font_path: Path) -> bool:
    """필드 값의 글꼴만 바꾼 사본을 out_path 에 쓴다. 크기와 색, 칸 나눔은 필드에 적힌 대로다. 바꿀 것이 없으면 False.

    pdftoppm 은 필드 글꼴에 없는 글자를 시스템 글꼴로 대신하지 않고 빼고 그린다(poppler 25.03, 2026-12-26 실측).
    """
    writer = PdfWriter(clone_from=str(pdf))
    form = _resolved(writer.root_object.get("/AcroForm"))
    fields = _wide_fields(writer) if form is not None else []
    if not fields:
        return False
    resources = _resolved(form.setdefault(NameObject("/DR"), DictionaryObject()))
    fonts = _resolved(resources.setdefault(NameObject("/Font"), DictionaryObject()))
    Font.from_truetype_font_file(BytesIO(font_path.read_bytes()))._add_to_writer(writer, fonts, FONT_NAME)
    for annot in fields:
        style = str(annot.get_inherited("/DA") or form.get("/DA") or DEFAULT_DA)
        annot[NameObject("/DA")] = TextStringObject(DA_FONT.sub(FONT_NAME, style))
    writer.set_need_appearances_writer(True)
    with open(out_path, "wb") as f:
        writer.write(f)
    return True
