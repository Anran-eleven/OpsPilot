from flask import Blueprint, current_app, request

from repositories.mysql_history_repository import MySqlHistoryRepository
from services.errors import OpsPilotError
from services.history_service import sanitize_record, validate_uuid


history_bp = Blueprint("history", __name__)


def _client_id():
    value = request.headers.get("X-OpsPilot-Client-ID")
    if not value:
        raise OpsPilotError("CLIENT_ID_REQUIRED", "缺少匿名客户端编号", 400)
    return validate_uuid(value, "INVALID_CLIENT_ID", "匿名客户端编号必须是 UUID")


def _repository():
    return MySqlHistoryRepository(current_app.config)


def _mysql_enabled():
    return bool(
        current_app.config["MYSQL_HISTORY_ENABLED"]
        and current_app.config["MYSQL_HOST"]
        and current_app.config["MYSQL_DATABASE"]
        and current_app.config["MYSQL_USER"]
    )


@history_bp.get("/api/history")
def list_history():
    client_id = _client_id()
    if not _mysql_enabled():
        return {"success": True, "data": {"enabled": False, "records": []}}
    records = _repository().list(client_id, limit=20)
    return {"success": True, "data": {"enabled": True, "records": records}}


@history_bp.post("/api/history")
def save_history():
    client_id = _client_id()
    record = sanitize_record(request.get_json(silent=True))
    if not _mysql_enabled():
        return {
            "success": True,
            "data": {"enabled": False, "synced": False, "reason": "MYSQL_DISABLED"},
        }
    saved = _repository().upsert(client_id, record)
    return {"success": True, "data": {"enabled": True, "synced": True, "record": saved}}, 201


@history_bp.patch("/api/history/<project_id>")
def rename_history(project_id):
    client_id = _client_id()
    project_id = validate_uuid(project_id, "INVALID_PROJECT_ID", "项目编号必须是 UUID")
    payload = request.get_json(silent=True)
    name = str(payload.get("name", "")).strip()[:120] if isinstance(payload, dict) else ""
    if not name:
        raise OpsPilotError("PROJECT_NAME_REQUIRED", "项目名称不能为空", 400)
    if not _mysql_enabled():
        return {"success": True, "data": {"enabled": False, "synced": False, "reason": "MYSQL_DISABLED"}}
    renamed = _repository().rename(client_id, project_id, name)
    return {"success": True, "data": {"enabled": True, "renamed": renamed}}


@history_bp.delete("/api/history/<project_id>")
def delete_history(project_id):
    client_id = _client_id()
    project_id = validate_uuid(project_id, "INVALID_PROJECT_ID", "项目编号必须是 UUID")
    if not _mysql_enabled():
        return {"success": True, "data": {"enabled": False, "synced": False, "reason": "MYSQL_DISABLED"}}
    deleted = _repository().delete(client_id, project_id)
    return {"success": True, "data": {"enabled": True, "deleted": deleted}}
