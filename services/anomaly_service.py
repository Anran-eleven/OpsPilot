from __future__ import annotations


STAGE_LABELS = {
    "visitCount": "访问",
    "cartCount": "加购",
    "checkoutCount": "结算",
    "payCount": "支付",
}


def _anomaly(code, severity, fact, possible_causes, suggestions):
    return {
        "code": code,
        "severity": severity,
        "fact": fact,
        "possibleCauses": possible_causes,
        "suggestions": suggestions,
    }


def build_anomalies(result, settings=None):
    settings = settings or {}
    anomalies = []
    decline_threshold = abs(float(settings.get("declineThreshold", 10)))

    for key, label, code in (
        ("totalSales", "总销售额", "TOTAL_SALES_DECLINE"),
        ("validOrders", "有效订单", "VALID_ORDERS_DECLINE"),
    ):
        comparison = result["comparisons"].get(key, {})
        change = comparison.get("changeRate")
        if comparison.get("available") and change is not None and change <= -decline_threshold:
            anomalies.append(
                _anomaly(
                    code,
                    "high" if change <= -30 else "medium",
                    f"{label}较上一相同时长周期下降 {abs(change):.1f}%（由后端周期对比计算）。",
                    ["可能与流量规模、渠道结构或商品供给变化有关，当前数据不能确定原因。"],
                    ["按渠道和商品拆分对比两个周期，核对活动、库存和投放记录。"],
                )
            )

    aov_comparison = result["comparisons"].get("averageOrderValue", {})
    aov_change = aov_comparison.get("changeRate")
    aov_threshold = abs(float(settings.get("aovChangeThreshold", 30)))
    if aov_comparison.get("available") and aov_change is not None and abs(aov_change) >= aov_threshold:
        direction = "上升" if aov_change > 0 else "下降"
        anomalies.append(
            _anomaly(
                "AOV_ABNORMAL_CHANGE",
                "medium",
                f"平均客单价较上一相同时长周期{direction} {abs(aov_change):.1f}%。",
                ["可能与商品组合、折扣或高金额订单占比变化有关。"],
                ["检查商品排行和金额分布，确认是否存在活动或异常订单。"],
            )
        )

    traffic_comparison = result["comparisons"].get("visitCount", {})
    conversion_comparison = result["comparisons"].get("conversionRate", {})
    traffic_change = traffic_comparison.get("changeRate")
    conversion_change = conversion_comparison.get("changeRate")
    if (
        traffic_comparison.get("available")
        and conversion_comparison.get("available")
        and traffic_change is not None
        and conversion_change is not None
        and traffic_change >= decline_threshold
        and conversion_change <= -decline_threshold
    ):
        anomalies.append(
            _anomaly(
                "TRAFFIC_UP_CONVERSION_DOWN",
                "high" if conversion_change <= -30 else "medium",
                f"访问次数上涨 {traffic_change:.1f}%，但转化率下降 {abs(conversion_change):.1f}%（均为同长度周期对比）。",
                ["可能与新增流量意图偏弱、渠道结构变化或转化链路问题有关，汇总数据不能确定原因。"],
                ["按渠道拆分访问与支付变化，并核对落地页、商品和支付环节。"],
            )
        )

    conversion = result["metrics"].get("conversionRate", {})
    if conversion.get("available") and conversion.get("value") is not None:
        overall = conversion["value"]
        deviation_threshold = abs(float(settings.get("channelDeviationThreshold", 20)))
        for channel in result.get("channels", []):
            channel_conversion = channel.get("conversionRate")
            if overall and channel_conversion is not None:
                gap_rate = (overall - channel_conversion) / overall * 100
                if gap_rate >= deviation_threshold:
                    anomalies.append(
                        _anomaly(
                            "CHANNEL_LOW_CONVERSION",
                            "medium",
                            f"渠道 {channel['name']} 转化率为 {channel_conversion:.2f}%，低于整体水平 {gap_rate:.1f}%。",
                            ["可能与该渠道流量意图、落地页或投放定向有关。"],
                            ["核对该渠道访问口径，并检查从访问到支付的主要流失环节。"],
                        )
                    )

    funnel = result.get("funnel", [])
    losses = []
    for current, following in zip(funnel, funnel[1:]):
        if current["value"] > 0 and following["value"] <= current["value"]:
            loss_count = current["value"] - following["value"]
            loss_rate = (current["value"] - following["value"]) / current["value"] * 100
            losses.append((loss_count, loss_rate, current, following))
    if losses:
        _loss_count, loss_rate, current, following = max(losses, key=lambda item: item[0])
        if loss_rate >= abs(float(settings.get("funnelLossThreshold", 20))):
            from_label = STAGE_LABELS.get(current["stage"], current["stage"])
            to_label = STAGE_LABELS.get(following["stage"], following["stage"])
            anomalies.append(
                _anomaly(
                    "FUNNEL_MAX_LOSS",
                    "high" if loss_rate >= 50 else "medium",
                    f"漏斗最大流失发生在{from_label}到{to_label}，观察流失率为 {loss_rate:.1f}%。",
                    ["可能与页面体验、商品吸引力或支付流程有关；汇总数据无法确定原因。"],
                    [f"优先核对{from_label}与{to_label}口径，并检查对应页面和业务流程。"],
                )
            )

    quality_score = result.get("quality", {}).get("score")
    quality_threshold = float(settings.get("qualityThreshold", 80))
    if quality_score is not None and quality_score < quality_threshold:
        anomalies.append(
            _anomaly(
                "LOW_DATA_QUALITY",
                "high" if quality_score < 60 else "medium",
                f"数据质量评分为 {quality_score:.1f} / 100，低于阈值 {quality_threshold:.1f}。",
                ["日期、金额、必需字段缺失或重复订单可能降低结论可信度。"],
                ["先查看质量统计，修正源文件后重新分析并对比结果。"],
            )
        )
    return anomalies
