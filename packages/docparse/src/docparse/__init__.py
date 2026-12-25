"""[api] docparse 공개 API. 에이전트와 MCP 서버는 이 모듈의 이름만 쓴다."""

from docparse.template.template_schema import (
    TemplateField, TemplateSchema, TemplateValueError, render_value, check_locators, validate_values,
    scan_placeholders, schema_from_placeholders,
)
from docparse.parser_registry import (
    SUPPORTED_SUFFIXES, apply, fill, locate, render, inspect, to_html, place_tokens, output_suffix,
)
from docparse.create.document_builder import CREATE_SUFFIXES, Block, DocumentSpec, SheetSpec, SlideSpec, create
from docparse.document_model import Cell, Document, FormField, Paragraph, Run, Spot, SpotMap, Table
from docparse.template.field_detect import FieldCandidate, detect_fields, suggest_template_id
from docparse.verify.verify_service import VerifyResult, verify_edit, verify_fill
from docparse.edit_plan import Change, EditPlan, Replacement, preview
from docparse.render.spot_finder import spot_id_for, spot_ids_for
from docparse.render.render_service import RenderUnavailable

__all__ = [
    "CREATE_SUFFIXES",
    "SUPPORTED_SUFFIXES",
    "Block",
    "Cell",
    "Change",
    "Document",
    "DocumentSpec",
    "FieldCandidate",
    "FormField",
    "EditPlan",
    "Paragraph",
    "RenderUnavailable",
    "Replacement",
    "Run",
    "SheetSpec",
    "SlideSpec",
    "Spot",
    "SpotMap",
    "Table",
    "TemplateField",
    "TemplateSchema",
    "TemplateValueError",
    "VerifyResult",
    "apply",
    "check_locators",
    "create",
    "detect_fields",
    "fill",
    "inspect",
    "locate",
    "output_suffix",
    "place_tokens",
    "preview",
    "render",
    "render_value",
    "scan_placeholders",
    "schema_from_placeholders",
    "spot_id_for",
    "spot_ids_for",
    "suggest_template_id",
    "to_html",
    "validate_values",
    "verify_edit",
    "verify_fill",
]
