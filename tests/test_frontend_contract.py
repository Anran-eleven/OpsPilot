from pathlib import Path


def test_index_contains_upload_wizard_filters_and_accessible_status(client):
    html = client.get("/").get_data(as_text=True)

    assert 'id="upload-dialog"' in html
    assert 'id="mapping-form"' in html
    assert 'data-step="1"' in html
    assert 'data-step="2"' in html
    assert 'data-step="3"' in html
    assert 'id="filter-form"' in html
    assert 'id="error-region"' in html
    assert 'role="alert"' in html
    assert 'aria-live="polite"' in html


def test_index_has_backend_driven_metrics_charts_and_text_summaries(client):
    html = client.get("/").get_data(as_text=True)

    for metric in ("totalSales", "validOrders", "payingUsers", "averageOrderValue"):
        assert f'data-metric="{metric}"' in html
    for chart in ("trend-chart", "channel-chart", "product-chart", "funnel-chart"):
        assert f'id="{chart}"' in html
    for summary in ("trend-summary", "channel-summary", "product-summary", "funnel-summary"):
        assert f'id="{summary}"' in html


def test_echarts_is_vendored_and_no_external_script_is_required(client):
    html = client.get("/").get_data(as_text=True)
    vendor = Path("static/vendor/echarts.min.js")

    assert vendor.exists()
    assert vendor.stat().st_size > 900_000
    assert "vendor/echarts.min.js" in html
    assert "https://" not in html


def test_index_exposes_ai_and_editable_report_workflows(client):
    html = client.get("/").get_data(as_text=True)

    assert 'id="generate-insight"' in html
    assert 'id="insight-source"' in html
    assert 'id="generate-report"' in html
    assert 'id="report-editor"' in html
    assert 'id="copy-report"' in html
    assert 'id="download-report"' in html


def test_index_exposes_local_history_and_reanalysis_settings(client):
    html = client.get("/").get_data(as_text=True)

    assert 'id="history-panel"' in html
    assert 'id="history-list"' in html
    assert 'id="history-count"' in html
    assert 'id="settings-panel"' in html
    assert 'id="project-settings-form"' in html
    assert 'id="reopen-mapping"' in html
    assert 'id="mobile-nav"' in html
