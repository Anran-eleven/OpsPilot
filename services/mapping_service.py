from __future__ import annotations

import re

from services.errors import OpsPilotError


REQUIRED_FIELDS = ("date", "orderId", "amount")
OPTIONAL_FIELDS = (
    "userId",
    "channel",
    "product",
    "status",
    "visitCount",
    "cartCount",
    "checkoutCount",
    "payCount",
)
STANDARD_FIELDS = REQUIRED_FIELDS + OPTIONAL_FIELDS

ALIASES = {
    "date": {"date", "日期", "订单日期", "支付日期", "createdat", "paydate"},
    "orderId": {"orderid", "order_id", "订单编号", "订单号", "订单id"},
    "amount": {"amount", "支付金额", "实付金额", "销售额", "gmv", "payamount"},
    "userId": {"userid", "user_id", "用户编号", "用户id", "客户编号"},
    "channel": {"channel", "渠道", "来源渠道", "source"},
    "product": {"product", "商品", "商品名称", "产品", "sku"},
    "status": {"status", "订单状态", "支付状态", "状态"},
    "visitCount": {"visitcount", "visit_count", "访问数", "访客数", "uv"},
    "cartCount": {"cartcount", "cart_count", "加购数", "加购人数"},
    "checkoutCount": {"checkoutcount", "checkout_count", "结算数", "结算人数"},
    "payCount": {"paycount", "pay_count", "支付数", "支付人数"},
}


def _normalized(value):
    return re.sub(r"[\s\-_]+", "", str(value).strip().lower())


def suggest_mapping(columns):
    suggestions = {}
    for field in STANDARD_FIELDS:
        best = None
        normalized_aliases = {_normalized(alias) for alias in ALIASES[field]}
        for column in columns:
            normalized_column = _normalized(column)
            if normalized_column in normalized_aliases:
                confidence = 1.0 if normalized_column == _normalized(field) else 0.95
                best = {
                    "sourceColumn": column,
                    "confidence": confidence,
                    "reason": "字段名精确匹配" if confidence == 1.0 else "字段别名匹配",
                }
                break
        suggestions[field] = best
    return suggestions


def validate_mapping(mapping, columns):
    if not isinstance(mapping, dict):
        raise OpsPilotError("INVALID_MAPPING", "字段映射必须是 JSON 对象", 422)
    cleaned = {
        field: str(source).strip()
        for field, source in mapping.items()
        if field in STANDARD_FIELDS and source not in (None, "")
    }
    missing = [field for field in REQUIRED_FIELDS if not cleaned.get(field)]
    if missing:
        raise OpsPilotError(
            "MISSING_REQUIRED_FIELD",
            "缺少必需字段映射",
            422,
            {"fields": missing},
        )
    unknown = [source for source in cleaned.values() if source not in columns]
    if unknown:
        raise OpsPilotError(
            "UNKNOWN_SOURCE_COLUMN", "映射引用了不存在的列", 422, {"columns": unknown}
        )
    sources = list(cleaned.values())
    duplicates = sorted({source for source in sources if sources.count(source) > 1})
    if duplicates:
        raise OpsPilotError(
            "DUPLICATE_FIELD_MAPPING",
            "同一上传列不能映射到多个标准字段",
            422,
            {"columns": duplicates},
        )
    return cleaned

