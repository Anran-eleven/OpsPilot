import io
import json


def test_unknown_api_route_uses_unified_error_shape(client):
    response = client.get("/api/not-found")

    assert response.status_code == 404
    assert response.get_json() == {
        "success": False,
        "error": {"code": "NOT_FOUND", "message": "请求的 API 不存在", "details": {}},
    }


def test_analyze_rejects_invalid_or_reversed_date_range(client):
    csv_text = "date,order_id,amount\n2026-01-01,A1,10\n"

    def request_with(settings):
        return client.post(
            "/api/analyze",
            data={
                "file": (io.BytesIO(csv_text.encode()), "orders.csv"),
                "mapping": json.dumps({"date": "date", "orderId": "order_id", "amount": "amount"}),
                "settings": json.dumps(settings),
            },
            content_type="multipart/form-data",
        )

    invalid = request_with({"dateFrom": "not-a-date"})
    reversed_range = request_with({"dateFrom": "2026-02-01", "dateTo": "2026-01-01"})

    assert invalid.status_code == 400
    assert invalid.get_json()["error"]["code"] == "INVALID_DATE_RANGE"
    assert reversed_range.status_code == 400
    assert reversed_range.get_json()["error"]["code"] == "INVALID_DATE_RANGE"


def test_security_headers_are_present(client):
    response = client.get("/")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
