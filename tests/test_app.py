def test_health_reports_service_status(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.get_json() == {
        "status": "ok",
        "version": "1.0.0",
        "aiConfigured": False,
        "historyBackend": "local",
    }


def test_index_serves_opspilot_shell(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "OpsPilot" in response.get_data(as_text=True)
    assert "上传 CSV" in response.get_data(as_text=True)

