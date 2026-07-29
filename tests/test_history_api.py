import json
import uuid


CLIENT_ID = str(uuid.UUID("11111111-1111-4111-8111-111111111111"))
PROJECT_ID = str(uuid.UUID("22222222-2222-4222-8222-222222222222"))


def _enable_mysql(app):
    app.config.update(MYSQL_HISTORY_ENABLED=True, MYSQL_USER="opspilot_test")


def _record():
    return {
        "projectId": PROJECT_ID,
        "name": "七月运营分析",
        "mapping": {"date": "日期", "orderId": "订单号", "amount": "支付金额"},
        "settings": {"validStatuses": ["paid"]},
        "analysis": {
            "status": "success",
            "meta": {"period": {"start": "2026-07-01", "end": "2026-07-07"}},
            "metrics": {"totalSales": {"value": 100.0, "available": True}},
            "comparisons": {
                "visitCount": {"previousValue": 100, "changeRate": 20.0, "available": True},
                "conversionRate": {"previousValue": 12.0, "changeRate": -10.0, "available": True},
            },
            "trend": [{"date": "2026-07-01", "sales": 100.0, "orders": 1}],
            "previewRows": [{"orderId": "SECRET"}],
            "rawCsv": "SECRET-CSV",
        },
        "insight": {"source": "rule_fallback", "content": {"overview": "汇总说明"}},
        "report": {"markdown": "# 周报"},
    }


def test_history_requires_valid_anonymous_client_id(client):
    missing = client.get("/api/history")
    invalid = client.get("/api/history", headers={"X-OpsPilot-Client-ID": "not-a-uuid"})

    assert missing.status_code == 400
    assert missing.get_json()["error"]["code"] == "CLIENT_ID_REQUIRED"
    assert invalid.status_code == 400
    assert invalid.get_json()["error"]["code"] == "INVALID_CLIENT_ID"


def test_disabled_mysql_history_is_a_non_blocking_noop(client):
    headers = {"X-OpsPilot-Client-ID": CLIENT_ID}

    listed = client.get("/api/history", headers=headers)
    saved = client.post("/api/history", headers=headers, json=_record())

    assert listed.status_code == 200
    assert listed.get_json()["data"] == {"enabled": False, "records": []}
    assert saved.status_code == 200
    assert saved.get_json()["data"]["synced"] is False
    assert saved.get_json()["data"]["reason"] == "MYSQL_DISABLED"


def test_enabled_history_sanitizes_record_before_repository(client, app, monkeypatch):
    _enable_mysql(app)
    captured = {}

    class FakeRepository:
        def __init__(self, _config):
            pass

        def upsert(self, client_id, record):
            captured["client_id"] = client_id
            captured["record"] = record
            return record

    monkeypatch.setattr("routes.history.MySqlHistoryRepository", FakeRepository)
    response = client.post(
        "/api/history",
        headers={"X-OpsPilot-Client-ID": CLIENT_ID},
        json=_record(),
    )

    assert response.status_code == 201
    serialized = json.dumps(captured["record"], ensure_ascii=False)
    assert captured["client_id"] == CLIENT_ID
    assert "SECRET" not in serialized
    assert "previewRows" not in serialized
    assert captured["record"]["analysis"]["metrics"]["totalSales"]["value"] == 100.0
    assert captured["record"]["analysis"]["comparisons"]["visitCount"]["changeRate"] == 20.0


def test_enabled_history_crud_is_scoped_by_client(client, app, monkeypatch):
    _enable_mysql(app)
    calls = []

    class FakeRepository:
        def __init__(self, _config):
            pass

        def list(self, client_id, limit=20):
            calls.append(("list", client_id, limit))
            return [_record()]

        def rename(self, client_id, project_id, name):
            calls.append(("rename", client_id, project_id, name))
            return True

        def delete(self, client_id, project_id):
            calls.append(("delete", client_id, project_id))
            return True

    monkeypatch.setattr("routes.history.MySqlHistoryRepository", FakeRepository)
    headers = {"X-OpsPilot-Client-ID": CLIENT_ID}

    listed = client.get("/api/history", headers=headers)
    renamed = client.patch(f"/api/history/{PROJECT_ID}", headers=headers, json={"name": "新名称"})
    deleted = client.delete(f"/api/history/{PROJECT_ID}", headers=headers)

    assert listed.status_code == 200
    assert renamed.status_code == 200
    assert deleted.status_code == 200
    assert calls == [
        ("list", CLIENT_ID, 20),
        ("rename", CLIENT_ID, PROJECT_ID, "新名称"),
        ("delete", CLIENT_ID, PROJECT_ID),
    ]
