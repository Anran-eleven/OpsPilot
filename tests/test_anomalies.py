from tests.test_analysis_api import VALID_MAPPING, _analyze


def test_sales_decline_anomaly_uses_same_length_previous_period(client):
    csv_text = """date,order_id,user_id,amount,channel,product,status
2026-01-01,P1,U1,200,Search,Alpha,paid
2026-01-02,P2,U2,200,Search,Alpha,paid
2026-01-03,C1,U1,100,Search,Alpha,paid
2026-01-04,C2,U2,100,Search,Alpha,paid
"""
    mapping = {key: value for key, value in VALID_MAPPING.items() if value in csv_text.splitlines()[0].split(",")}

    response = _analyze(
        client,
        csv_text,
        mapping,
        {"dateFrom": "2026-01-03", "dateTo": "2026-01-04", "declineThreshold": 10},
    )

    anomalies = response.get_json()["data"]["anomalies"]
    sales = next(item for item in anomalies if item["code"] == "TOTAL_SALES_DECLINE")
    assert sales["severity"] == "high"
    assert "下降 50.0%" in sales["fact"]
    assert sales["possibleCauses"]
    assert sales["suggestions"]


def test_funnel_anomaly_identifies_largest_observed_loss(client):
    csv_text = """date,order_id,amount,status,visit_count,cart_count,pay_count
2026-01-01,A1,10,paid,100,45,10
"""
    mapping = {key: value for key, value in VALID_MAPPING.items() if value in csv_text.splitlines()[0].split(",")}

    response = _analyze(client, csv_text, mapping)

    anomaly = next(
        item for item in response.get_json()["data"]["anomalies"]
        if item["code"] == "FUNNEL_MAX_LOSS"
    )
    assert "访问到加购" in anomaly["fact"]
    assert "55.0%" in anomaly["fact"]


def test_quality_anomaly_is_fact_only_when_score_is_low(client):
    csv_text = """date,order_id,amount
bad,A1,10
bad,A2,broken
2026-01-01,A3,30
"""
    mapping = {"date": "date", "orderId": "order_id", "amount": "amount"}

    response = _analyze(client, csv_text, mapping)

    anomaly = next(
        item for item in response.get_json()["data"]["anomalies"]
        if item["code"] == "LOW_DATA_QUALITY"
    )
    assert "质量评分" in anomaly["fact"]
    assert "可能" in "".join(anomaly["possibleCauses"])


def test_traffic_growth_with_conversion_decline_is_reported(client):
    csv_text = """date,order_id,amount,status,visit_count,pay_count
2026-01-01,P1,200,paid,100,20
2026-01-02,C1,200,paid,200,20
"""
    mapping = {key: value for key, value in VALID_MAPPING.items() if value in csv_text.splitlines()[0].split(",")}

    response = _analyze(
        client,
        csv_text,
        mapping,
        {"dateFrom": "2026-01-02", "dateTo": "2026-01-02", "declineThreshold": 10},
    )

    result = response.get_json()["data"]
    anomaly = next(item for item in result["anomalies"] if item["code"] == "TRAFFIC_UP_CONVERSION_DOWN")
    assert result["comparisons"]["visitCount"]["changeRate"] == 100.0
    assert result["comparisons"]["conversionRate"]["changeRate"] == -50.0
    assert "访问次数上涨 100.0%" in anomaly["fact"]
    assert "转化率下降 50.0%" in anomaly["fact"]
