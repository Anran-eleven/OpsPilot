import json

import pytest
import requests


SUMMARY = {
    "meta": {"period": {"start": "2026-01-01", "end": "2026-01-07"}},
    "metrics": {
        "totalSales": {"value": 1200.0, "displayValue": "¥1,200.00", "available": True},
        "validOrders": {"value": 12, "displayValue": "12", "available": True},
        "averageOrderValue": {"value": 100.0, "displayValue": "¥100.00", "available": True},
    },
    "comparisons": {"totalSales": {"changeRate": 20.0, "available": True}},
    "channels": [{"name": "Search", "sales": 800.0, "orders": 8}],
    "products": [{"name": "Alpha", "sales": 600.0, "orders": 6}],
    "funnel": [{"stage": "visitCount", "value": 100}, {"stage": "payCount", "value": 12}],
    "quality": {"score": 96.0, "warnings": []},
    "anomalies": [],
    "previewRows": [{"order_id": "SECRET-ORDER"}],
    "rawCsv": "SECRET-CSV",
}


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


def _ai_payload(content):
    return {"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]}


def _configure_ai(app):
    app.config.update(
        AI_BASE_URL="https://example.invalid/v1",
        AI_API_KEY="test-key",
        AI_MODEL="test-model",
        AI_TIMEOUT_SECONDS=1,
    )


def test_insight_without_configuration_uses_rule_fallback(client):
    response = client.post("/api/ai/insight", json={"summary": SUMMARY})

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["source"] == "rule_fallback"
    assert data["fallbackReason"]["code"] == "AI_NOT_CONFIGURED"
    assert data["content"]["actions"]


def test_ai_success_sends_only_whitelisted_aggregates(client, app, monkeypatch):
    _configure_ai(app)
    captured = {}
    content = {
        "overview": "本周期表现稳定。",
        "highlights": [{"title": "销售额", "fact": "销售额来自后端汇总。", "metricKey": "totalSales", "value": 1200.0}],
        "risks": [],
        "actions": ["继续观察渠道结构。"],
    }

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return FakeResponse(payload=_ai_payload(content))

    monkeypatch.setattr("services.ai_service.requests.post", fake_post)
    response = client.post("/api/ai/insight", json={"summary": SUMMARY})

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["source"] == "ai"
    serialized = json.dumps(captured["json"], ensure_ascii=False)
    assert "SECRET-ORDER" not in serialized
    assert "SECRET-CSV" not in serialized
    assert "previewRows" not in serialized
    assert captured["headers"]["Authorization"] == "Bearer test-key"


@pytest.mark.parametrize(
    ("failure", "expected_code"),
    [
        (requests.Timeout("slow"), "AI_TIMEOUT"),
        (FakeResponse(status_code=429), "AI_RATE_LIMITED"),
        (FakeResponse(status_code=503), "AI_HTTP_ERROR"),
    ],
)
def test_ai_transport_failures_use_safe_rule_fallback(client, app, monkeypatch, failure, expected_code):
    _configure_ai(app)

    def fake_post(*_args, **_kwargs):
        if isinstance(failure, Exception):
            raise failure
        return failure

    monkeypatch.setattr("services.ai_service.requests.post", fake_post)
    response = client.post("/api/ai/insight", json={"summary": SUMMARY})

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["source"] == "rule_fallback"
    assert data["fallbackReason"]["code"] == expected_code


def test_ai_invalid_json_and_metric_rewrite_are_rejected(client, app, monkeypatch):
    _configure_ai(app)
    responses = iter(
        [
            FakeResponse(payload={"choices": [{"message": {"content": "not-json"}}]}),
            FakeResponse(payload=_ai_payload({
                "overview": "错误改写。",
                "highlights": [{"title": "销售额", "fact": "错误数值。", "metricKey": "totalSales", "value": 9999}],
                "risks": [],
                "actions": ["检查。"],
            })),
        ]
    )
    monkeypatch.setattr("services.ai_service.requests.post", lambda *_args, **_kwargs: next(responses))

    invalid_json = client.post("/api/ai/insight", json={"summary": SUMMARY}).get_json()["data"]
    rewritten = client.post("/api/ai/insight", json={"summary": SUMMARY}).get_json()["data"]

    assert invalid_json["fallbackReason"]["code"] == "AI_INVALID_RESPONSE"
    assert rewritten["fallbackReason"]["code"] == "AI_METRIC_MISMATCH"


@pytest.mark.parametrize(
    ("endpoint", "content"),
    [
        (
            "/api/ai/insight",
            {
                "overview": "本周期新增 9999 名用户。",
                "highlights": [],
                "risks": [],
                "actions": ["继续观察。"],
            },
        ),
        (
            "/api/ai/report",
            {
                "title": "运营周报",
                "executiveSummary": "本周期销售额为 9999 元。",
                "sections": [{"heading": "结果", "content": "销售额为 9999 元。"}],
                "markdown": "# 运营周报\n\n销售额为 9999 元。",
            },
        ),
    ],
)
def test_ai_free_text_numbers_must_come_from_backend_summary(client, app, monkeypatch, endpoint, content):
    _configure_ai(app)
    monkeypatch.setattr(
        "services.ai_service.requests.post",
        lambda *_args, **_kwargs: FakeResponse(payload=_ai_payload(content)),
    )

    payload = {"summary": SUMMARY}
    if endpoint.endswith("report"):
        payload["reportType"] = "brief"
    result = client.post(endpoint, json=payload).get_json()["data"]

    assert result["source"] == "rule_fallback"
    assert result["fallbackReason"]["code"] == "AI_METRIC_MISMATCH"


def test_report_is_complete_without_api_key(client):
    response = client.post("/api/ai/report", json={"summary": SUMMARY, "reportType": "detailed"})

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["source"] == "rule_fallback"
    assert data["content"]["title"]
    assert len(data["content"]["sections"]) >= 3
    assert "# " in data["content"]["markdown"]


def test_local_ai_rate_limit_returns_unified_429(client, app):
    app.config["AI_RATE_LIMIT_PER_MINUTE"] = 2

    assert client.post("/api/ai/insight", json={"summary": SUMMARY}).status_code == 200
    assert client.post("/api/ai/report", json={"summary": SUMMARY}).status_code == 200
    limited = client.post("/api/ai/insight", json={"summary": SUMMARY})

    assert limited.status_code == 429
    assert limited.get_json()["error"]["code"] == "AI_RATE_LIMIT_EXCEEDED"


def test_timeout_can_retry_once_when_project_policy_allows(client, app, monkeypatch):
    _configure_ai(app)
    content = {
        "overview": "重试成功。",
        "highlights": [{"title": "销售额", "fact": "引用后端汇总。", "metricKey": "totalSales", "value": 1200.0}],
        "risks": [],
        "actions": ["继续观察。"],
    }
    responses = iter([requests.Timeout("first attempt"), FakeResponse(payload=_ai_payload(content))])

    def fake_post(*_args, **_kwargs):
        response = next(responses)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr("services.ai_service.requests.post", fake_post)
    response = client.post(
        "/api/ai/insight",
        json={"summary": SUMMARY, "maxRetries": 1},
    )

    assert response.status_code == 200
    assert response.get_json()["data"]["source"] == "ai"
