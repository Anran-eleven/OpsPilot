from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from services.anomaly_service import build_anomalies
from services.errors import OpsPilotError
from services.mapping_service import validate_mapping


VALID_STATUSES = {"paid", "completed"}


def _metric(value, unit, formula, dependencies, available=True, reason=None, decimals=2):
    if not available:
        display = "--"
        value = None
    elif unit == "%":
        display = f"{value:.{decimals}f}%"
    elif unit == "元":
        display = f"¥{value:,.{decimals}f}"
    else:
        display = f"{value:,}"
    result = {
        "value": value,
        "displayValue": display,
        "unit": unit,
        "formula": formula,
        "dependencies": dependencies,
        "available": available,
    }
    if reason:
        result["unavailableReason"] = reason
    return result


def _module(available, dependencies, reason=None):
    result = {"available": available, "dependencies": dependencies}
    if reason:
        result["unavailableReason"] = reason
    return result


def _safe_ratio(numerator, denominator):
    return numerator / denominator * 100 if denominator else None


def _as_list(value):
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def _comparison(current_value, previous_value):
    if previous_value in (None, 0):
        return {"previousValue": previous_value, "changeRate": None, "available": False}
    return {
        "previousValue": previous_value,
        "changeRate": round((current_value - previous_value) / previous_value * 100, 2),
        "available": True,
    }


def _quality_score(total, invalid_dates, invalid_amounts, duplicates, missing_required):
    if not total:
        return 0
    missing_penalty = min(40, missing_required / total * 40)
    invalid_penalty = min(30, (invalid_dates + invalid_amounts) / total * 30)
    duplicate_penalty = min(20, duplicates / total * 20)
    return round(max(0, 100 - missing_penalty - invalid_penalty - duplicate_penalty), 1)


def _numeric_sum(dataframe, field):
    if field not in dataframe:
        return None
    return round(float(pd.to_numeric(dataframe[field], errors="coerce").fillna(0).sum()), 2)


def analyze_dataframe(dataframe, mapping, settings=None, source="upload"):
    settings = settings or {}
    mapping = validate_mapping(mapping, dataframe.columns.tolist())
    selected = dataframe[list(mapping.values())].copy()
    selected.rename(columns={source_column: field for field, source_column in mapping.items()}, inplace=True)
    for column in selected.columns:
        selected[column] = selected[column].astype(str).str.strip()

    total_rows = len(selected)
    selected["_parsed_date"] = pd.to_datetime(selected["date"], errors="coerce", format="mixed")
    selected["_parsed_amount"] = pd.to_numeric(selected["amount"], errors="coerce")
    invalid_dates = int(selected["_parsed_date"].isna().sum())
    invalid_amounts = int(selected["_parsed_amount"].isna().sum())
    missing_required = int(
        selected[["date", "orderId", "amount"]].eq("").any(axis=1).sum()
    )

    valid = selected[
        selected["_parsed_date"].notna()
        & selected["_parsed_amount"].notna()
        & selected["orderId"].ne("")
    ].copy()
    excluded_by_status = 0
    warnings = []
    if "status" in valid:
        accepted_statuses = {
            str(item).strip().lower()
            for item in settings.get("validStatuses", VALID_STATUSES)
            if str(item).strip()
        } or VALID_STATUSES
        status_mask = valid["status"].str.lower().isin(accepted_statuses)
        excluded_by_status = int((~status_mask).sum())
        valid = valid[status_mask].copy()
    else:
        positive_mask = valid["_parsed_amount"] > 0
        excluded_by_status = int((~positive_mask).sum())
        valid = valid[positive_mask].copy()
        warnings.append(
            {
                "code": "STATUS_FIELD_MISSING",
                "message": "未映射订单状态，已按支付金额大于 0 识别有效订单",
            }
        )

    duplicate_orders = int(valid.duplicated(subset=["orderId"], keep="last").sum())
    valid = valid.drop_duplicates(subset=["orderId"], keep="last")

    channel_filters = _as_list(settings.get("channels"))
    product_filters = _as_list(settings.get("products"))
    if channel_filters and "channel" in valid:
        valid = valid[valid["channel"].isin(channel_filters)].copy()
    if product_filters and "product" in valid:
        valid = valid[valid["product"].isin(product_filters)].copy()

    date_from = settings.get("dateFrom")
    date_to = settings.get("dateTo")
    try:
        requested_start = pd.to_datetime(date_from).normalize() if date_from else None
        requested_end = pd.to_datetime(date_to).normalize() if date_to else None
    except (ValueError, TypeError) as exc:
        raise OpsPilotError("INVALID_DATE_RANGE", "筛选日期格式无效，请使用 YYYY-MM-DD", 400) from exc
    if requested_start is not None and requested_end is not None and requested_start > requested_end:
        raise OpsPilotError("INVALID_DATE_RANGE", "开始日期不能晚于结束日期", 400)
    if not valid.empty:
        latest = valid["_parsed_date"].max().normalize()
        period_end = requested_end if requested_end is not None else latest
        period_start = (
            requested_start
            if requested_start is not None
            else period_end - pd.Timedelta(days=17)
        )
        if period_start > period_end:
            raise OpsPilotError("INVALID_DATE_RANGE", "开始日期不能晚于结束日期", 400)
        current = valid[
            valid["_parsed_date"].between(period_start, period_end, inclusive="both")
        ].copy()
        period_days = (period_end - period_start).days + 1
        previous_end = period_start - pd.Timedelta(days=1)
        previous_start = previous_end - pd.Timedelta(days=period_days - 1)
        previous = valid[
            valid["_parsed_date"].between(previous_start, previous_end, inclusive="both")
        ].copy()
    else:
        period_start = period_end = None
        current = valid.copy()
        previous = valid.copy()

    total_sales = round(float(current["_parsed_amount"].sum()), 2)
    valid_orders = int(current["orderId"].nunique())
    has_user = "userId" in current.columns
    paying_users = int(current.loc[current["userId"].ne(""), "userId"].nunique()) if has_user else None
    aov_available = valid_orders > 0
    average_order_value = round(total_sales / valid_orders, 2) if aov_available else None
    previous_sales = round(float(previous["_parsed_amount"].sum()), 2)
    previous_orders = int(previous["orderId"].nunique())
    previous_aov = round(previous_sales / previous_orders, 2) if previous_orders else None
    repurchase_rate = None
    if has_user and paying_users:
        purchases = current.loc[current["userId"].ne("")].groupby("userId")["orderId"].nunique()
        repurchase_rate = round(_safe_ratio(int((purchases >= 2).sum()), paying_users), 2)

    funnel_fields = [field for field in ("visitCount", "cartCount", "checkoutCount", "payCount") if field in current]
    funnel = []
    for field in funnel_fields:
        value = pd.to_numeric(current[field], errors="coerce").fillna(0).sum()
        funnel.append({"stage": field, "value": round(float(value), 2)})
    current_visits = _numeric_sum(current, "visitCount")
    current_payments = _numeric_sum(current, "payCount")
    previous_visits = _numeric_sum(previous, "visitCount")
    previous_payments = _numeric_sum(previous, "payCount")
    conversion_rate = (
        round(_safe_ratio(current_payments, current_visits), 2)
        if current_visits and current_payments is not None
        else None
    )
    previous_conversion_rate = (
        round(_safe_ratio(previous_payments, previous_visits), 2)
        if previous_visits and previous_payments is not None
        else None
    )

    trend = []
    if not current.empty:
        grouped = current.groupby(current["_parsed_date"].dt.strftime("%Y-%m-%d"), sort=True)
        trend = [
            {
                "date": date,
                "sales": round(float(group["_parsed_amount"].sum()), 2),
                "orders": int(group["orderId"].nunique()),
            }
            for date, group in grouped
        ]

    channels = _group_summary(current, "channel") if "channel" in current else []
    products = _group_summary(current, "product")[:10] if "product" in current else []
    has_core_optional_modules = all(
        field in mapping for field in ("userId", "channel", "product", "status")
    ) and all(field in mapping for field in ("visitCount", "payCount"))
    status = (
        "empty"
        if current.empty
        else "success"
        if has_core_optional_modules
        else "partial"
    )
    quality_statistics = {
        "inputRows": total_rows,
        "validRows": len(current),
        "invalidDates": invalid_dates,
        "invalidAmounts": invalid_amounts,
        "missingRequiredValues": missing_required,
        "duplicateOrders": duplicate_orders,
        "excludedByStatus": excluded_by_status,
    }
    if invalid_dates:
        warnings.append({"code": "INVALID_DATES", "message": f"有 {invalid_dates} 行日期无法解析"})
    if invalid_amounts:
        warnings.append({"code": "INVALID_AMOUNTS", "message": f"有 {invalid_amounts} 行金额无法解析"})

    metrics = {
        "totalSales": _metric(total_sales, "元", "有效订单支付金额之和", ["date", "orderId", "amount"]),
        "validOrders": _metric(valid_orders, "单", "去重后的有效订单编号数量", ["orderId", "amount"]),
        "payingUsers": _metric(paying_users, "人", "有效订单中的去重支付用户数", ["userId"], has_user, "缺少用户编号字段" if not has_user else None, 0),
        "averageOrderValue": _metric(average_order_value, "元", "总销售额 ÷ 有效订单数", ["amount", "orderId"], aov_available, "有效订单数为 0" if not aov_available else None),
        "conversionRate": _metric(conversion_rate, "%", "支付次数 ÷ 访问次数", ["visitCount", "payCount"], conversion_rate is not None, "缺少访问或支付漏斗字段" if conversion_rate is None else None),
        "repurchaseRate": _metric(repurchase_rate, "%", "购买次数不少于 2 的用户数 ÷ 支付用户数", ["userId", "orderId"], repurchase_rate is not None, "缺少用户字段或没有支付用户" if repurchase_rate is None else None),
    }
    result = {
        "status": status,
        "meta": {
            "source": source,
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "period": {
                "start": period_start.strftime("%Y-%m-%d") if period_start is not None else None,
                "end": period_end.strftime("%Y-%m-%d") if period_end is not None else None,
            },
            "filters": {"channels": channel_filters, "products": product_filters},
        },
        "mapping": mapping,
        "settings": {
            "validStatuses": settings.get("validStatuses", sorted(VALID_STATUSES)),
            "dateFrom": date_from,
            "dateTo": date_to,
            "channels": channel_filters,
            "products": product_filters,
            "declineThreshold": settings.get("declineThreshold", 10),
            "aovChangeThreshold": settings.get("aovChangeThreshold", 30),
            "qualityThreshold": settings.get("qualityThreshold", 80),
            "reportType": settings.get("reportType", "brief"),
        },
        "metrics": metrics,
        "trend": trend,
        "channels": channels,
        "products": products,
        "funnel": funnel,
        "comparisons": {
            "totalSales": _comparison(total_sales, previous_sales),
            "validOrders": _comparison(valid_orders, previous_orders),
            "averageOrderValue": _comparison(average_order_value or 0, previous_aov),
            "visitCount": _comparison(current_visits or 0, previous_visits),
            "conversionRate": _comparison(conversion_rate or 0, previous_conversion_rate),
        },
        "quality": {
            "score": _quality_score(total_rows, invalid_dates, invalid_amounts, duplicate_orders, missing_required),
            "statistics": quality_statistics,
            "warnings": warnings,
        },
        "modules": {
            "trend": _module(True, ["date", "amount"]),
            "channel": _module("channel" in mapping, ["channel"], "缺少渠道字段" if "channel" not in mapping else None),
            "product": _module("product" in mapping, ["product"], "缺少商品字段" if "product" not in mapping else None),
            "user": _module("userId" in mapping, ["userId"], "缺少用户编号字段" if "userId" not in mapping else None),
            "funnel": _module(bool(funnel_fields), ["visitCount", "payCount"], "缺少漏斗字段" if not funnel_fields else None),
        },
        "anomalies": [],
    }
    result["anomalies"] = build_anomalies(result, settings)
    # Explicitly drop request-scoped frames before returning aggregate-only data.
    del selected, valid, current, previous
    return result


def _group_summary(dataframe, field):
    if dataframe.empty:
        return []
    results = []
    for name, group in dataframe.groupby(field, dropna=False):
        label = str(name).strip() or "未分类"
        orders = int(group["orderId"].nunique())
        sales = round(float(group["_parsed_amount"].sum()), 2)
        item = {
            "name": label,
            "sales": sales,
            "orders": orders,
            "averageOrderValue": round(sales / orders, 2) if orders else None,
        }
        if "visitCount" in group and "payCount" in group:
            visits = pd.to_numeric(group["visitCount"], errors="coerce").fillna(0).sum()
            payments = pd.to_numeric(group["payCount"], errors="coerce").fillna(0).sum()
            item["visits"] = round(float(visits), 2)
            item["payments"] = round(float(payments), 2)
            item["conversionRate"] = round(_safe_ratio(payments, visits), 2) if visits else None
        results.append(item)
    return sorted(results, key=lambda item: item["sales"], reverse=True)
