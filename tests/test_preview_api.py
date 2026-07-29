import io


def _upload(client, content, filename="orders.csv"):
    return client.post(
        "/api/preview",
        data={"file": (io.BytesIO(content), filename)},
        content_type="multipart/form-data",
    )


def test_preview_requires_a_file(client):
    response = client.post("/api/preview", data={})

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "FILE_REQUIRED"


def test_preview_rejects_non_csv_extension(client):
    response = _upload(client, b"date,order_id,amount\n2026-01-01,A1,10\n", "orders.txt")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_FILE_TYPE"


def test_preview_rejects_empty_csv(client):
    response = _upload(client, b"")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "EMPTY_FILE"


def test_preview_rejects_duplicate_raw_header_before_pandas_mangles_it(client):
    response = client.post(
        "/api/preview",
        data={"file": (io.BytesIO(b"date,order_id,amount,amount\n2026-01-01,A1,10,20\n"), "duplicate.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == {
        "code": "DUPLICATE_COLUMNS",
        "message": "CSV 包含重复列名",
        "details": {"columns": ["amount"]},
    }


def test_preview_supports_gb18030_and_recommends_fields(client):
    csv_text = (
        "日期,订单编号,支付金额,渠道\n"
        "2026-01-01,A-1,19.9,搜索\n"
        "2026-01-02,A-2,30.1,自然\n"
    )
    response = _upload(client, csv_text.encode("gb18030"), "运营数据.CSV")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["success"] is True
    assert payload["data"]["file"]["encoding"] == "gb18030"
    assert payload["data"]["file"]["rowCount"] == 2
    assert payload["data"]["mappingSuggestions"]["date"]["sourceColumn"] == "日期"
    assert payload["data"]["mappingSuggestions"]["orderId"]["sourceColumn"] == "订单编号"
    assert payload["data"]["mappingSuggestions"]["amount"]["sourceColumn"] == "支付金额"
    assert len(payload["data"]["previewRows"]) == 2


def test_preview_limits_rows(client, app):
    app.config["MAX_ROWS"] = 2
    content = b"date,order_id,amount\n2026-01-01,A1,1\n2026-01-02,A2,2\n2026-01-03,A3,3\n"

    response = _upload(client, content)

    assert response.status_code == 413
    assert response.get_json()["error"]["code"] == "ROW_LIMIT_EXCEEDED"


def test_preview_rejects_files_over_configured_limit(client, app):
    app.config["MAX_FILE_SIZE_MB"] = 0
    response = _upload(client, b"date,order_id,amount\n2026-01-01,A1,1\n")

    assert response.status_code == 413
    assert response.get_json()["error"]["code"] == "FILE_TOO_LARGE"
