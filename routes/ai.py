from collections import deque
from threading import Lock
import time

from flask import Blueprint, current_app, request

from services.ai_service import generate
from services.errors import OpsPilotError


ai_bp = Blueprint("ai", __name__)
_rate_lock = Lock()


@ai_bp.before_request
def limit_ai_requests():
    limit = int(current_app.config.get("AI_RATE_LIMIT_PER_MINUTE", 10))
    if limit <= 0:
        return None
    now = time.monotonic()
    key = request.remote_addr or "unknown"
    with _rate_lock:
        buckets = current_app.extensions.setdefault("ai_rate_buckets", {})
        bucket = buckets.setdefault(key, deque())
        while bucket and bucket[0] <= now - 60:
            bucket.popleft()
        if len(bucket) >= limit:
            raise OpsPilotError(
                "AI_RATE_LIMIT_EXCEEDED",
                "AI 生成请求过于频繁，请稍后再试；核心分析不受影响",
                429,
            )
        bucket.append(now)
    return None


def _body():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise OpsPilotError("INVALID_JSON", "请求体必须是 JSON 对象")
    if "summary" not in payload:
        raise OpsPilotError("AI_SUMMARY_REQUIRED", "缺少后端分析汇总")
    return payload


@ai_bp.post("/api/ai/insight")
def insight():
    payload = _body()
    return {
        "success": True,
        "data": generate(
            current_app.config,
            payload["summary"],
            task="insight",
            max_retries=payload.get("maxRetries"),
        ),
    }


@ai_bp.post("/api/ai/report")
def report():
    payload = _body()
    report_type = payload.get("reportType", "brief")
    if report_type not in {"brief", "detailed"}:
        raise OpsPilotError("INVALID_REPORT_TYPE", "周报类型必须是 brief 或 detailed", 400)
    return {
        "success": True,
        "data": generate(
            current_app.config,
            payload["summary"],
            task="report",
            report_type=report_type,
            max_retries=payload.get("maxRetries"),
        ),
    }
