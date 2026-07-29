from __future__ import annotations

import json
from pathlib import Path

from flask import Blueprint, current_app, request

from services.analysis_service import analyze_dataframe
from services.errors import OpsPilotError
from services.file_service import parse_csv_bytes
from services.preview_service import build_preview


analysis_bp = Blueprint("analysis", __name__)


def _uploaded_csv():
    storage = request.files.get("file")
    if storage is None or not storage.filename:
        raise OpsPilotError("FILE_REQUIRED", "请选择要上传的 CSV 文件")
    content = storage.read()
    return parse_csv_bytes(
        content,
        storage.filename,
        current_app.config["MAX_FILE_SIZE_MB"],
        current_app.config["MAX_ROWS"],
    )


def _json_form_field(name, default):
    raw = request.form.get(name)
    if raw in (None, ""):
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise OpsPilotError("INVALID_JSON", f"{name} 不是有效 JSON", 400, {"field": name}) from exc


@analysis_bp.post("/api/preview")
def preview():
    parsed = _uploaded_csv()
    try:
        data = build_preview(parsed)
    finally:
        del parsed
    return {"success": True, "data": data}


@analysis_bp.post("/api/analyze")
def analyze():
    parsed = _uploaded_csv()
    mapping = _json_form_field("mapping", {})
    settings = _json_form_field("settings", {})
    try:
        data = analyze_dataframe(parsed.dataframe, mapping, settings, source="upload")
    finally:
        del parsed
    return {"success": True, "data": data}


@analysis_bp.get("/api/demo")
def demo():
    demo_path = Path(current_app.static_folder) / "data" / "demo.csv"
    parsed = parse_csv_bytes(
        demo_path.read_bytes(),
        "demo.csv",
        current_app.config["MAX_FILE_SIZE_MB"],
        current_app.config["MAX_ROWS"],
    )
    mapping = {
        "date": "date",
        "orderId": "order_id",
        "amount": "amount",
        "userId": "user_id",
        "channel": "channel",
        "product": "product",
        "status": "status",
        "visitCount": "visit_count",
        "cartCount": "cart_count",
        "payCount": "pay_count",
    }
    try:
        data = analyze_dataframe(parsed.dataframe, mapping, source="demo")
    finally:
        del parsed
    return {"success": True, "data": data}

