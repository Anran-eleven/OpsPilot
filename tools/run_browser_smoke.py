from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCAL_BASE_URL = "http://127.0.0.1:5010"
VIEWPORTS = (
    {"name": "desktop", "width": 1440, "height": 1000},
    {"name": "tablet", "width": 768, "height": 1024},
    {"name": "mobile", "width": 390, "height": 844},
)


def wait_for_health(base_url: str, attempts: int = 80) -> None:
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"服务未在规定时间内就绪：{base_url}")


def find_chrome() -> str | None:
    configured = os.getenv("OPSPILOT_CHROME")
    if configured and Path(configured).is_file():
        return configured
    for command in ("chrome", "google-chrome", "chromium", "chromium-browser"):
        resolved = shutil.which(command)
        if resolved:
            return resolved
    if os.name == "nt":
        candidates = (
            Path(os.getenv("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe",
            Path(os.getenv("PROGRAMFILES(X86)", "")) / "Google/Chrome/Application/chrome.exe",
            Path(os.getenv("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        )
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
    return None


def start_local_server() -> subprocess.Popen:
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    smoke_environment = os.environ.copy()
    smoke_environment.update(
        {
            "MYSQL_HISTORY_ENABLED": "false",
            "AI_BASE_URL": "",
            "AI_API_KEY": "",
            "AI_MODEL": "",
        }
    )
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "flask",
            "--app",
            "app",
            "run",
            "--host",
            "127.0.0.1",
            "--port",
            "5010",
            "--no-reload",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
        env=smoke_environment,
    )


def stop_local_server(server: subprocess.Popen | None) -> None:
    if server is None:
        return
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def run_smoke(base_url: str, output_dir: Path, capture_assets: bool) -> list[dict]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright。请先运行：python -m pip install -r requirements-dev.txt"
        ) from error

    output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as playwright:
        launch_options = {"headless": True}
        chrome = find_chrome()
        if chrome:
            launch_options["executable_path"] = chrome
        browser = playwright.chromium.launch(**launch_options)
        try:
            for viewport in VIEWPORTS:
                page = browser.new_page(
                    viewport={"width": viewport["width"], "height": viewport["height"]}
                )
                errors = []
                page.on(
                    "console",
                    lambda message: errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.set_default_timeout(60_000)

                page.goto(base_url, wait_until="networkidle", timeout=120_000)
                page.get_by_role("button", name="使用示例数据").click()
                page.locator("#upload-dialog").wait_for(state="visible")
                page.get_by_role("button", name="下一步").click()
                if capture_assets and viewport["name"] == "desktop":
                    page.locator("#upload-dialog").screenshot(
                        path=output_dir / "mapping-wizard.png"
                    )
                page.get_by_role("button", name="下一步").click()
                page.locator("#confirm-analysis").check()
                page.get_by_role("button", name="开始分析").click()
                page.locator("#status-region h2").filter(
                    has_text="分析完成"
                ).or_(page.locator("#status-region h2").filter(has_text="部分模块可用")).wait_for()
                if capture_assets and viewport["name"] in {"desktop", "mobile"}:
                    page.evaluate("window.scrollTo(0, 0)")
                    page.wait_for_timeout(300)
                    asset_name = (
                        "dashboard-desktop.png"
                        if viewport["name"] == "desktop"
                        else "dashboard-mobile.png"
                    )
                    page.screenshot(path=output_dir / asset_name, full_page=False)
                page.get_by_role("button", name="生成洞察").click()
                page.locator("#insight-source").filter(has_text="规则模板生成").wait_for()
                page.get_by_role("button", name="生成周报").click()
                page.wait_for_function(
                    "() => document.querySelector('#report-editor')?.value.startsWith('# ')"
                )
                page.locator("#report-panel").evaluate(
                    "(element) => element.scrollIntoView({ block: 'start' })"
                )
                page.wait_for_function(
                    "() => document.querySelector('#mobile-nav')?.value === 'report'"
                )

                dimensions = page.evaluate(
                    """() => ({
                        innerWidth: window.innerWidth,
                        scrollWidth: document.documentElement.scrollWidth,
                        totalSales: document.querySelector('[data-metric="totalSales"] strong')?.textContent,
                        chartCanvases: document.querySelectorAll('canvas').length,
                        insightSource: document.querySelector('#insight-source')?.textContent,
                        reportLength: document.querySelector('#report-editor')?.value.length,
                        historyCount: document.querySelector('#history-count')?.textContent,
                        activeNavigation: document.querySelector('.nav-item.active')?.dataset.view,
                        mobileNavigation: document.querySelector('#mobile-nav')?.value
                    })"""
                )
                if not capture_assets:
                    page.screenshot(
                        path=output_dir / f"{viewport['name']}-smoke.png",
                        full_page=True,
                    )
                result = {**viewport, **dimensions, "errors": errors}
                results.append(result)
                page.close()
        finally:
            browser.close()

    failures = [
        item
        for item in results
        if item["errors"]
        or item["scrollWidth"] > item["innerWidth"]
        or item["chartCanvases"] < 4
        or item["totalSales"] == "--"
        or item["insightSource"] != "规则模板生成"
        or item["reportLength"] < 50
        or item["historyCount"] == "0 / 20"
        or item["activeNavigation"] != "report"
        or item["mobileNavigation"] != "report"
    ]
    if failures:
        raise RuntimeError(f"浏览器冒烟验收失败：{json.dumps(failures, ensure_ascii=True)}")
    return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行 OpsPilot 浏览器完整流程验收")
    parser.add_argument("--base-url", help="已有服务地址；省略时自动启动本地 5010 服务")
    parser.add_argument(
        "--capture-assets",
        action="store_true",
        help="将桌面、字段映射和移动端正式截图写入 docs/assets",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    base_url = args.base_url or LOCAL_BASE_URL
    output_dir = ROOT / ("docs/assets" if args.capture_assets else ".codex_tmp/browser-smoke")
    server = None
    try:
        if not args.base_url:
            server = start_local_server()
        wait_for_health(base_url)
        results = run_smoke(base_url, output_dir, args.capture_assets)
        print(json.dumps(results, ensure_ascii=True, indent=2))
        return 0
    except (RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        stop_local_server(server)


if __name__ == "__main__":
    raise SystemExit(main())
