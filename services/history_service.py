from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from services.errors import OpsPilotError
from services.mapping_service import STANDARD_FIELDS


METRIC_KEYS = {
    "totalSales",
    "validOrders",
    "payingUsers",
    "averageOrderValue",
    "conversionRate",
    "repurchaseRate",
}
COMPARISON_KEYS = METRIC_KEYS | {"visitCount"}


def validate_uuid(value, code, message):
    try:
        parsed = UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise OpsPilotError(code, message, 400) from exc
    return str(parsed)


def _short_text(value, limit=240):
    return str(value or "").strip()[:limit]


def _safe_value(field, value):
    if field in {
        "value", "sales", "orders", "averageOrderValue", "visits", "payments",
        "conversionRate", "previousValue", "changeRate", "score", "inputRows",
        "validRows", "invalidDates", "invalidAmounts", "missingRequiredValues",
        "duplicateOrders", "excludedByStatus",
    }:
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    if field == "available":
        return bool(value)
    if field in {"dependencies", "fields", "possibleCauses", "suggestions"}:
        return [_short_text(item, 240) for item in value[:20]] if isinstance(value, list) else []
    return _short_text(value, 500 if field in {"fact", "message"} else 160)


def _metric_map(source):
    output = {}
    if not isinstance(source, dict):
        return output
    for key in METRIC_KEYS:
        item = source.get(key)
        if not isinstance(item, dict):
            continue
        output[key] = {
            field: _safe_value(field, item.get(field))
            for field in (
                "value",
                "displayValue",
                "unit",
                "formula",
                "dependencies",
                "available",
                "unavailableReason",
            )
            if field in item
        }
    return output


def _group_list(source, fields, limit=50):
    if not isinstance(source, list):
        return []
    return [
        {field: _safe_value(field, item.get(field)) for field in fields if field in item}
        for item in source[:limit]
        if isinstance(item, dict)
    ]


def sanitize_analysis(source):
    if not isinstance(source, dict):
        raise OpsPilotError("INVALID_HISTORY_RECORD", "历史记录缺少分析汇总", 400)
    meta = source.get("meta") if isinstance(source.get("meta"), dict) else {}
    quality = source.get("quality") if isinstance(source.get("quality"), dict) else {}
    modules = source.get("modules") if isinstance(source.get("modules"), dict) else {}
    comparisons = source.get("comparisons") if isinstance(source.get("comparisons"), dict) else {}
    mapping = source.get("mapping") if isinstance(source.get("mapping"), dict) else {}
    settings = source.get("settings") if isinstance(source.get("settings"), dict) else {}
    return {
        "status": _short_text(source.get("status"), 20),
        "meta": {
            "source": _short_text(meta.get("source"), 20),
            "generatedAt": _short_text(meta.get("generatedAt"), 40),
            "period": {
                key: _short_text(value, 20)
                for key, value in (meta.get("period") or {}).items()
                if key in {"start", "end"}
            } if isinstance(meta.get("period"), dict) else {},
            "filters": {
                key: [_short_text(item, 120) for item in value[:50]]
                for key, value in (meta.get("filters") or {}).items()
                if key in {"channels", "products"} and isinstance(value, list)
            } if isinstance(meta.get("filters"), dict) else {},
        },
        "mapping": {key: _short_text(value, 120) for key, value in mapping.items() if key in STANDARD_FIELDS},
        "settings": {
            key: value
            for key, value in settings.items()
            if key in {"validStatuses", "dateFrom", "dateTo", "channels", "products", "declineThreshold", "aovChangeThreshold", "qualityThreshold", "reportType", "aiMaxRetries"}
        },
        "metrics": _metric_map(source.get("metrics")),
        "trend": _group_list(source.get("trend"), ("date", "sales", "orders"), 500),
        "channels": _group_list(source.get("channels"), ("name", "sales", "orders", "averageOrderValue", "visits", "payments", "conversionRate"), 50),
        "products": _group_list(source.get("products"), ("name", "sales", "orders", "averageOrderValue"), 10),
        "funnel": _group_list(source.get("funnel"), ("stage", "value"), 10),
        "comparisons": {
            key: {
                field: item.get(field)
                for field in ("previousValue", "changeRate", "available")
                if field in item
            }
            for key, item in comparisons.items()
            if key in COMPARISON_KEYS and isinstance(item, dict)
        },
        "quality": {
            "score": quality.get("score"),
            "statistics": {
                key: _safe_value(key, value)
                for key, value in (quality.get("statistics") or {}).items()
                if key in {"inputRows", "validRows", "invalidDates", "invalidAmounts", "missingRequiredValues", "duplicateOrders", "excludedByStatus"}
            } if isinstance(quality.get("statistics"), dict) else {},
            "warnings": _group_list(quality.get("warnings"), ("code", "message", "fields"), 30),
        },
        "modules": {
            key: {
                field: value.get(field)
                for field in ("available", "dependencies", "unavailableReason")
                if field in value
            }
            for key, value in modules.items()
            if key in {"trend", "channel", "product", "user", "funnel"} and isinstance(value, dict)
        },
        "anomalies": _group_list(source.get("anomalies"), ("code", "severity", "fact", "possibleCauses", "suggestions"), 20),
    }


def sanitize_record(payload):
    if not isinstance(payload, dict):
        raise OpsPilotError("INVALID_HISTORY_RECORD", "历史记录必须是 JSON 对象", 400)
    project_id = validate_uuid(payload.get("projectId"), "INVALID_PROJECT_ID", "项目编号必须是 UUID")
    name = _short_text(payload.get("name"), 120)
    if not name:
        raise OpsPilotError("PROJECT_NAME_REQUIRED", "项目名称不能为空", 400)
    mapping = payload.get("mapping") if isinstance(payload.get("mapping"), dict) else {}
    settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    insight = _sanitize_insight(payload.get("insight"))
    report = payload.get("report") if isinstance(payload.get("report"), dict) else None
    now = datetime.now(timezone.utc).isoformat()
    return {
        "projectId": project_id,
        "name": name,
        "mapping": {key: _short_text(value, 120) for key, value in mapping.items() if key in STANDARD_FIELDS},
        "settings": {key: value for key, value in settings.items() if key in {"validStatuses", "dateFrom", "dateTo", "channels", "products", "declineThreshold", "aovChangeThreshold", "qualityThreshold", "reportType", "aiMaxRetries"}},
        "analysis": sanitize_analysis(payload.get("analysis")),
        "insight": insight,
        "report": {"markdown": _short_text(report.get("markdown"), 100_000)} if report else None,
        "createdAt": _short_text(payload.get("createdAt"), 40) or now,
        "updatedAt": now,
    }


def _sanitize_insight(source):
    if not isinstance(source, dict):
        return None
    content = source.get("content") if isinstance(source.get("content"), dict) else {}
    result = {
        "source": _short_text(source.get("source"), 30),
        "generatedAt": _short_text(source.get("generatedAt"), 40),
        "content": {
            "overview": _short_text(content.get("overview"), 1000),
            "highlights": _group_list(content.get("highlights"), ("title", "fact", "metricKey", "value"), 20),
            "risks": _group_list(content.get("risks"), ("title", "fact", "metricKey", "value"), 20),
            "actions": [_short_text(item, 500) for item in (content.get("actions") or [])[:20] if isinstance(item, str)],
        },
    }
    fallback = source.get("fallbackReason")
    if isinstance(fallback, dict):
        result["fallbackReason"] = {
            "code": _short_text(fallback.get("code"), 60),
            "message": _short_text(fallback.get("message"), 240),
        }
    return result
