import io
import json


VALID_MAPPING = {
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


def _analyze(client, text, mapping=None, settings=None):
    return client.post(
        "/api/analyze",
        data={
            "file": (io.BytesIO(text.encode("utf-8")), "orders.csv"),
            "mapping": json.dumps(mapping or VALID_MAPPING, ensure_ascii=False),
            "settings": json.dumps(settings or {}, ensure_ascii=False),
        },
        content_type="multipart/form-data",
    )


def test_analyze_rejects_missing_required_mapping(client):
    csv_text = "date,order_id,amount\n2026-01-01,A1,10\n"
    mapping = {"date": "date", "orderId": "order_id"}

    response = _analyze(client, csv_text, mapping)

    assert response.status_code == 422
    error = response.get_json()["error"]
    assert error["code"] == "MISSING_REQUIRED_FIELD"
    assert error["details"]["fields"] == ["amount"]


def test_analyze_rejects_duplicate_source_mapping(client):
    csv_text = "date,order_id,amount\n2026-01-01,A1,10\n"
    mapping = {"date": "date", "orderId": "order_id", "amount": "order_id"}

    response = _analyze(client, csv_text, mapping)

    assert response.status_code == 422
    assert response.get_json()["error"]["code"] == "DUPLICATE_FIELD_MAPPING"


def test_analyze_calculates_metrics_after_valid_filter_and_deduplication(client):
    csv_text = """date,order_id,user_id,amount,channel,product,status,visit_count,cart_count,pay_count
2026-01-01,A1,U1,100,Search,P1,paid,100,40,10
2026-01-02,A2,U1,50,Search,P2,completed,80,30,8
2026-01-03,A3,U2,999,Social,P1,cancelled,70,20,0
2026-01-02,A2,U1,60,Search,P2,completed,80,30,8
bad-date,A4,U3,40,Social,P3,paid,50,10,5
2026-01-04,A5,U4,not-a-number,Social,P3,paid,50,10,5
"""

    response = _analyze(client, csv_text)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["status"] == "success"
    assert data["metrics"]["totalSales"]["value"] == 160.0
    assert data["metrics"]["validOrders"]["value"] == 2
    assert data["metrics"]["payingUsers"]["value"] == 1
    assert data["metrics"]["averageOrderValue"]["value"] == 80.0
    assert data["metrics"]["repurchaseRate"]["value"] == 100.0
    assert data["quality"]["statistics"]["duplicateOrders"] == 1
    assert data["quality"]["statistics"]["invalidDates"] == 1
    assert data["quality"]["statistics"]["invalidAmounts"] == 1
    assert data["quality"]["statistics"]["excludedByStatus"] == 1
    assert all(
        {"value", "displayValue", "unit", "formula", "dependencies", "available"}
        <= metric.keys()
        for metric in data["metrics"].values()
    )


def test_analyze_without_optional_fields_is_partial_but_core_metrics_work(client):
    csv_text = "date,order_id,amount\n2026-01-01,A1,10\n2026-01-02,A2,20\n"
    mapping = {"date": "date", "orderId": "order_id", "amount": "amount"}

    response = _analyze(client, csv_text, mapping)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["status"] == "partial"
    assert data["metrics"]["totalSales"]["value"] == 30.0
    assert data["metrics"]["payingUsers"]["available"] is False
    assert data["metrics"]["repurchaseRate"]["available"] is False
    assert data["modules"]["channel"]["available"] is False
    assert data["modules"]["product"]["available"] is False


def test_analyze_returns_empty_result_when_no_valid_orders(client):
    csv_text = "date,order_id,amount,status\n2026-01-01,A1,10,cancelled\n"
    mapping = {
        "date": "date",
        "orderId": "order_id",
        "amount": "amount",
        "status": "status",
    }

    response = _analyze(client, csv_text, mapping)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["status"] == "empty"
    assert data["metrics"]["validOrders"]["value"] == 0
    assert data["metrics"]["averageOrderValue"]["available"] is False


def test_demo_uses_the_analysis_pipeline(client):
    response = client.get("/api/demo")

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["meta"]["source"] == "demo"
    assert data["metrics"]["validOrders"]["value"] > 0
    assert data["trend"]
    assert data["channels"]
    assert data["products"]


def test_analyze_applies_backend_filters_and_same_length_period_comparison(client):
    csv_text = """date,order_id,user_id,amount,channel,product,status
2026-01-01,P1,U1,50,Search,Alpha,paid
2026-01-02,P2,U2,50,Social,Beta,paid
2026-01-03,C1,U1,100,Search,Alpha,paid
2026-01-04,C2,U2,200,Social,Beta,paid
"""
    mapping = {key: value for key, value in VALID_MAPPING.items() if value in csv_text.splitlines()[0].split(",")}
    settings = {
        "dateFrom": "2026-01-03",
        "dateTo": "2026-01-04",
        "channels": ["Search"],
        "products": ["Alpha"],
    }

    response = _analyze(client, csv_text, mapping, settings)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["metrics"]["totalSales"]["value"] == 100.0
    assert data["metrics"]["validOrders"]["value"] == 1
    assert data["comparisons"]["totalSales"] == {
        "previousValue": 50.0,
        "changeRate": 100.0,
        "available": True,
    }
    assert data["meta"]["filters"] == {"channels": ["Search"], "products": ["Alpha"]}
