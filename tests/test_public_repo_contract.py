import os
from pathlib import Path

from tools import run_browser_smoke


ROOT = Path(__file__).resolve().parents[1]


def test_public_repository_excludes_nested_and_local_workspaces():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")

    assert "Issue-Test/" in gitignore
    for private_path in (".env", ".venv/", "mysql_data/", ".codex_tmp/"):
        assert private_path in gitignore


def test_documented_test_commands_are_machine_portable():
    excluded_parts = {
        ".git",
        ".venv",
        ".codex_tmp",
        ".mysql-server",
        "mysql_data",
        "Issue-Test",
    }
    text_suffixes = {".css", ".csv", ".html", ".js", ".json", ".md", ".mjs", ".py", ".sql", ".txt", ".yaml", ".yml"}
    machine_root = "C:" + "\\Users\\"
    machine_uri = "file:///" + "C:/"

    for current_root, directories, filenames in os.walk(ROOT):
        directories[:] = [name for name in directories if name not in excluded_parts]
        for filename in filenames:
            path = Path(current_root) / filename
            if path.suffix.lower() not in text_suffixes:
                continue
            content = path.read_text(encoding="utf-8")
            assert machine_root not in content, path
            assert machine_uri not in content, path

    assert (ROOT / "requirements-dev.txt").exists()
    assert not (ROOT / "tools" / "browser_smoke.mjs").exists()


def test_readme_exposes_one_minute_portfolio_evidence():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    for section in (
        "在线演示",
        "三步体验",
        "核心流程",
        "项目截图",
        "指标口径",
        "测试与质量",
        "隐私边界",
        "真实完成状态",
    ):
        assert section in readme

    for asset in ("dashboard-desktop.png", "mapping-wizard.png", "dashboard-mobile.png"):
        assert asset in readme
        assert (ROOT / "docs" / "assets" / asset).exists()


def test_demo_and_user_feedback_materials_are_versioned():
    assert (ROOT / "docs" / "DEMO_SCRIPT.md").exists()
    assert (ROOT / "docs" / "USER_FEEDBACK_TEMPLATE.md").exists()


def test_local_browser_smoke_disables_external_backends(monkeypatch):
    captured = {}

    def fake_popen(*args, **kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(run_browser_smoke.subprocess, "Popen", fake_popen)

    run_browser_smoke.start_local_server()

    assert captured["env"]["MYSQL_HISTORY_ENABLED"] == "false"
    assert captured["env"]["AI_API_KEY"] == ""


def test_browser_smoke_console_output_is_ascii_safe():
    runner = (ROOT / "tools" / "run_browser_smoke.py").read_text(encoding="utf-8")

    assert "json.dumps(results, ensure_ascii=True" in runner


def test_render_demo_defaults_to_rule_fallback_and_local_history():
    render_config = (ROOT / "render.yaml").read_text(encoding="utf-8")

    assert "plan: free" in render_config
    assert "region: singapore" in render_config
    assert 'MYSQL_HISTORY_ENABLED\n        value: "false"' in render_config
    assert "AI_API_KEY" not in render_config
    assert "AI_BASE_URL" not in render_config
    assert "healthCheckPath: /api/health" in render_config
