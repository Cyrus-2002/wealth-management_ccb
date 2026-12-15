"""适当性与可推荐性硬过滤，任何评分都不得绕过本模块。"""

from __future__ import annotations

from typing import Any

from validate_data import validate_product

EXCLUSION_RULES = [
    "INVALID_REQUIRED_DATA",
    "NOT_ON_SALE",
    "RISK_ABOVE_USER",
    "INSUFFICIENT_AMOUNT",
]


def risk_number(level: str) -> int:
    """把 R1–R5 或 C1–C5 转换为可比较的 1–5 整数。"""
    if not isinstance(level, str) or len(level) != 2 or level[1] not in "12345":
        raise ValueError(f"无效风险等级：{level}")
    return int(level[1])


def filter_products(user: dict[str, Any], products: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """按固定顺序过滤产品，并按首个失败原因返回完整排除统计。"""
    eligible = []
    counts = {rule_id: 0 for rule_id in EXCLUSION_RULES}
    user_risk = risk_number(user["risk_level"])
    available_amount = user["available_amount"]
    for product in products:
        if validate_product(product):
            counts["INVALID_REQUIRED_DATA"] += 1
            continue
        if product["sale_status"] != "on_sale":
            counts["NOT_ON_SALE"] += 1
            continue
        if risk_number(product["risk_level"]) > user_risk:
            counts["RISK_ABOVE_USER"] += 1
            continue
        if product["min_purchase_amount"] > available_amount:
            counts["INSUFFICIENT_AMOUNT"] += 1
            continue
        eligible.append(product)
    summary = [{"rule_id": rule_id, "count": counts[rule_id]} for rule_id in EXCLUSION_RULES]
    return eligible, summary
