from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone

import requests

from services.errors import OpsPilotError


METRIC_KEYS = {
    "totalSales",
    "validOrders",
    "payingUsers",
    "averageOrderValue",
    "conversionRate",
    "repurchaseRate",
}
UNSUPPORTED_CERTAINTY = ("一定是", "必然是", "确定是", "证明了", "导致了")
NUMBER_PATTERN = re.compile(r"(?<![\w])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


class AiResponseError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _text(value, limit=160):
    return str(value or "").strip()[:limit]


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def sanitize_summary(payload):
    if not isinstance(payload, dict):
        raise OpsPilotError("INVALID_AI_SUMMARY", "AI 汇总必须是 JSON 对象", 400)
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    period = meta.get("period") if isinstance(meta.get("period"), dict) else {}
    metrics = {}
    source_metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {}
    for key in METRIC_KEYS:
        metric = source_metrics.get(key)
        if not isinstance(metric, dict):
            continue
        value = metric.get("value")
        if value is not None and not isinstance(value, (int, float)):
            continue
        metrics[key] = {
            "value": value,
            "displayValue": _text(metric.get("displayValue"), 40),
            "available": bool(metric.get("available")),
        }
    if not metrics:
        raise OpsPilotError("INVALID_AI_SUMMARY", "AI 汇总缺少可用指标", 400)

    comparisons = {}
    source_comparisons = payload.get("comparisons") if isinstance(payload.get("comparisons"), dict) else {}
    for key in METRIC_KEYS:
        comparison = source_comparisons.get(key)
        if isinstance(comparison, dict):
            comparisons[key] = {
                "previousValue": _number(comparison.get("previousValue")),
                "changeRate": _number(comparison.get("changeRate")),
                "available": bool(comparison.get("available")),
            }

    def group_items(name, limit):
        output = []
        values = payload.get(name) if isinstance(payload.get(name), list) else []
        for item in values[:limit]:
            if not isinstance(item, dict):
                continue
            output.append(
                {
                    "name": _text(item.get("name"), 80),
                    "sales": _number(item.get("sales")),
                    "orders": _number(item.get("orders")),
                    "conversionRate": _number(item.get("conversionRate")),
                    "averageOrderValue": _number(item.get("averageOrderValue")),
                }
            )
        return output

    funnel = []
    for item in (payload.get("funnel") if isinstance(payload.get("funnel"), list) else [])[:6]:
        if isinstance(item, dict):
            funnel.append({"stage": _text(item.get("stage"), 40), "value": _number(item.get("value"))})
    anomalies = []
    for item in (payload.get("anomalies") if isinstance(payload.get("anomalies"), list) else [])[:10]:
        if isinstance(item, dict):
            anomalies.append(
                {
                    "code": _text(item.get("code"), 60),
                    "severity": _text(item.get("severity"), 20),
                    "fact": _text(item.get("fact"), 240),
                }
            )
    quality = payload.get("quality") if isinstance(payload.get("quality"), dict) else {}
    return {
        "period": {"start": _text(period.get("start"), 20), "end": _text(period.get("end"), 20)},
        "metrics": metrics,
        "comparisons": comparisons,
        "channels": group_items("channels", 10),
        "products": group_items("products", 10),
        "funnel": funnel,
        "quality": {"score": _number(quality.get("score"))},
        "anomalies": anomalies,
    }


def _rule_insight(summary):
    metrics = summary["metrics"]
    highlights = []
    for key, title in (("totalSales", "总销售额"), ("validOrders", "有效订单")):
        metric = metrics.get(key)
        if metric and metric["available"]:
            highlights.append(
                {
                    "title": title,
                    "fact": f"后端汇总的{title}为 {metric['displayValue']}。",
                    "metricKey": key,
                    "value": metric["value"],
                }
            )
    risks = [
        {"title": "规则异常", "fact": item["fact"]}
        for item in summary["anomalies"][:3]
    ]
    actions = ["优先核对达到规则阈值的渠道、商品与漏斗环节。"]
    if not risks:
        actions = ["继续观察下一周期变化，并保持当前字段口径一致。"]
    return {
        "overview": "当前内容由规则模板基于后端汇总生成，未使用原始明细。",
        "highlights": highlights,
        "risks": risks,
        "actions": actions,
    }


def _rule_report(summary, report_type):
    metrics = summary["metrics"]
    period = summary["period"]
    sales = metrics.get("totalSales", {}).get("displayValue", "--")
    orders = metrics.get("validOrders", {}).get("displayValue", "--")
    sections = [
        {"heading": "核心结果", "content": f"本周期总销售额 {sales}，有效订单 {orders}。指标由后端确定性计算。"},
        {"heading": "数据质量", "content": f"数据质量评分为 {summary['quality'].get('score', '--')} / 100。"},
        {"heading": "下周行动", "content": "核对渠道与商品变化，优先检查规则异常所指向的业务环节。"},
    ]
    if report_type == "detailed" and summary["anomalies"]:
        sections.insert(2, {"heading": "风险提示", "content": "；".join(item["fact"] for item in summary["anomalies"][:3])})
    title = f"OpsPilot 运营周报（{period.get('start') or '--'} 至 {period.get('end') or '--'}）"
    markdown = "# " + title + "\n\n" + "\n\n".join(
        f"## {section['heading']}\n\n{section['content']}" for section in sections
    )
    return {"title": title, "executiveSummary": sections[0]["content"], "sections": sections, "markdown": markdown}


def _validate_certainty(content):
    serialized = json.dumps(content, ensure_ascii=False)
    if any(phrase in serialized for phrase in UNSUPPORTED_CERTAINTY):
        raise AiResponseError("AI_UNSUPPORTED_CLAIM", "AI 输出包含未经数据支持的确定性归因")


def _number_tokens(value):
    tokens = set()
    for token in NUMBER_PATTERN.findall(json.dumps(value, ensure_ascii=False)):
        try:
            tokens.add(Decimal(token.replace(",", "")).normalize())
        except InvalidOperation:
            continue
    return tokens


def _validate_numbers(content, summary):
    unknown = _number_tokens(content) - _number_tokens(summary)
    if unknown:
        raise AiResponseError("AI_METRIC_MISMATCH", "AI 输出包含后端汇总中不存在的数字")


def _validate_insight(content, summary):
    if not isinstance(content, dict):
        raise AiResponseError("AI_INVALID_RESPONSE", "AI 输出不是 JSON 对象")
    if not isinstance(content.get("overview"), str):
        raise AiResponseError("AI_INVALID_RESPONSE", "AI 输出缺少 overview")
    for key in ("highlights", "risks", "actions"):
        if not isinstance(content.get(key), list):
            raise AiResponseError("AI_INVALID_RESPONSE", f"AI 输出缺少 {key}")
    for item in content["highlights"] + content["risks"]:
        if not isinstance(item, dict):
            raise AiResponseError("AI_INVALID_RESPONSE", "AI 结论条目结构无效")
        metric_key = item.get("metricKey")
        if metric_key is None:
            continue
        expected = summary["metrics"].get(metric_key, {}).get("value")
        if metric_key not in summary["metrics"] or item.get("value") != expected:
            raise AiResponseError("AI_METRIC_MISMATCH", "AI 引用的指标或数值不在后端汇总中")
    if not all(isinstance(item, str) for item in content["actions"]):
        raise AiResponseError("AI_INVALID_RESPONSE", "AI 行动项结构无效")
    _validate_numbers(content, summary)
    _validate_certainty(content)
    return content


def _validate_report(content, summary):
    if not isinstance(content, dict) or not all(
        isinstance(content.get(key), str) for key in ("title", "executiveSummary", "markdown")
    ):
        raise AiResponseError("AI_INVALID_RESPONSE", "AI 周报结构无效")
    sections = content.get("sections")
    if not isinstance(sections, list) or not sections:
        raise AiResponseError("AI_INVALID_RESPONSE", "AI 周报缺少章节")
    if not all(isinstance(item, dict) and isinstance(item.get("heading"), str) and isinstance(item.get("content"), str) for item in sections):
        raise AiResponseError("AI_INVALID_RESPONSE", "AI 周报章节结构无效")
    _validate_numbers(content, summary)
    _validate_certainty(content)
    return content


def _call_compatible_api(config, summary, task):
    schema_instruction = (
        "仅解释给定的去标识化汇总，不重新计算或修改指标，不作确定性归因。"
        "只返回 JSON。洞察结构为 overview/highlights/risks/actions；"
        "highlights 或 risks 引用指标时必须原样给出 metricKey 和 value。"
        if task == "insight"
        else "仅根据给定去标识化汇总生成周报，不重新计算指标。只返回包含 title、executiveSummary、sections、markdown 的 JSON。"
    )
    response = requests.post(
        f"{config['AI_BASE_URL'].rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {config['AI_API_KEY']}", "Content-Type": "application/json"},
        json={
            "model": config["AI_MODEL"],
            "messages": [
                {"role": "system", "content": schema_instruction},
                {"role": "user", "content": json.dumps(summary, ensure_ascii=False, separators=(",", ":"))},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        },
        timeout=config["AI_TIMEOUT_SECONDS"],
    )
    if response.status_code == 429:
        raise AiResponseError("AI_RATE_LIMITED", "AI 服务触发限流")
    if not 200 <= response.status_code < 300:
        raise AiResponseError("AI_HTTP_ERROR", "AI 服务返回非成功状态")
    try:
        raw_content = response.json()["choices"][0]["message"]["content"]
        return json.loads(raw_content) if isinstance(raw_content, str) else raw_content
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise AiResponseError("AI_INVALID_RESPONSE", "AI 服务返回无法解析的 JSON") from exc


def generate(config, raw_summary, task="insight", report_type="brief", max_retries=None):
    summary = sanitize_summary(raw_summary)
    configured = bool(config.get("AI_BASE_URL") and config.get("AI_API_KEY") and config.get("AI_MODEL"))
    fallback_reason = None
    content = None
    if configured:
        configured_retries = max(0, min(int(config.get("AI_MAX_RETRIES", 1)), 1))
        try:
            requested_retries = configured_retries if max_retries is None else int(max_retries)
        except (TypeError, ValueError):
            requested_retries = 0
        retries = max(0, min(requested_retries, configured_retries, 1))
        for attempt in range(retries + 1):
            try:
                content = _call_compatible_api(config, summary, task)
                content = _validate_insight(content, summary) if task == "insight" else _validate_report(content, summary)
                fallback_reason = None
                break
            except requests.Timeout:
                if attempt < retries:
                    continue
                fallback_reason = {"code": "AI_TIMEOUT", "message": "AI 服务超时，已使用规则模板"}
            except requests.RequestException:
                if attempt < retries:
                    continue
                fallback_reason = {"code": "AI_NETWORK_ERROR", "message": "AI 网络请求失败，已使用规则模板"}
            except AiResponseError as error:
                if error.code == "AI_HTTP_ERROR" and attempt < retries:
                    continue
                fallback_reason = {"code": error.code, "message": f"{error.message}，已使用规则模板"}
            break
    else:
        fallback_reason = {"code": "AI_NOT_CONFIGURED", "message": "未配置 AI，已使用规则模板"}

    if content is None:
        content = _rule_insight(summary) if task == "insight" else _rule_report(summary, report_type)
    result = {
        "source": "ai" if fallback_reason is None else "rule_fallback",
        "content": content,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
    }
    if fallback_reason:
        result["fallbackReason"] = fallback_reason
    return result
