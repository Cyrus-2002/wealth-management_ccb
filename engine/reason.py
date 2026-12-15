"""仅根据已有用户、产品及评分明细生成中文推荐理由和命中规则。"""

from __future__ import annotations

from typing import Any

TERM_LABELS = {"any": "不限", "short": "短期（0–90 天）", "medium": "中期（91–365 天）", "long": "长期（365 天以上）"}


def format_amount(value: float | int) -> str:
    """按契约格式化人民币金额，整数使用千分位且不显示小数。"""
    if float(value).is_integer():
        return f"{value:,.0f}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def generate_reasons(user: dict[str, Any], product: dict[str, Any], breakdown: dict[str, Any]) -> tuple[list[str], list[dict[str, str]]]:
    """生成 2–5 条理由及软命中规则，空值基准不会进入理由。"""
    user_risk = user["risk_level"]
    product_risk = product["risk_level"]
    minimum = format_amount(product["min_purchase_amount"])
    available = format_amount(user["available_amount"])
    reasons = [
        f"产品风险等级 {product_risk}，不高于您的风险测评等级 {user_risk}，符合适当性要求。",
        f"起购金额为 {minimum} 元，不超过您的可投资金额 {available} 元。",
    ]
    soft_rules = []
    if breakdown["term_fit"]["raw_score"] == 1.0:
        preference = user["term_preference"]
        if preference == "any":
            reason = f"您的期限偏好为不限，产品开放规则为“{product['open_rule']}”。"
        elif product["term_type"] == "fixed":
            reason = f"产品期限为 {product['term_days']} 天，符合您的{TERM_LABELS[preference]}期限偏好。"
        else:
            reason = f"产品开放规则为“{product['open_rule']}”，最低持有 {product['min_holding_days']} 天，符合您的{TERM_LABELS[preference]}期限偏好。"
        reasons.append(reason)
        soft_rules.append({
            "rule_id": "TERM_PREFERENCE_MATCH",
            "rule_type": "score",
            "description": "产品期限或开放规则符合用户期限偏好。",
        })
    if breakdown["goal_fit"]["raw_score"] >= 0.8:
        reasons.append(f"产品投资性质为“{product['investment_nature']}”，与您的“{user['investment_goal']}”目标相匹配。")
        soft_rules.append({
            "rule_id": "INVESTMENT_GOAL_MATCH",
            "rule_type": "score",
            "description": f"产品投资性质“{product['investment_nature']}”与“{user['investment_goal']}”目标匹配。",
        })
    if product["benchmark_display"] is not None and breakdown["benchmark_fit"]["raw_score"] >= 0.8:
        reasons.append(f"产品披露的业绩比较基准为“{product['benchmark_display']}”，仅作展示，不代表实际收益。")
        soft_rules.append({
            "rule_id": "BENCHMARK_RELATIVE_HIGH",
            "rule_type": "score",
            "description": "产品业绩比较基准相对评分不低于 0.8；基准不代表实际收益。",
        })
    available_amount = user["available_amount"]
    ratio = 0.0 if available_amount == 0 else product["min_purchase_amount"] / available_amount
    if ratio <= 0.10:
        soft_rules.append({
            "rule_id": "LOW_PURCHASE_BURDEN",
            "rule_type": "score",
            "description": "产品起购金额不超过用户可投资金额的 10%。",
        })
    return reasons, soft_rules


def build_reason_data(user: dict[str, Any], product: dict[str, Any], breakdown: dict[str, Any]) -> tuple[list[str], list[dict[str, str]]]:
    """组合四项硬过滤通过记录和按固定顺序排列的软规则。"""
    reasons, soft_rules = generate_reasons(user, product, breakdown)
    minimum = format_amount(product["min_purchase_amount"])
    available = format_amount(user["available_amount"])
    hard_rules = [
        {"rule_id": "DATA_VALID", "rule_type": "hard_filter", "description": "产品必填字段完整且通过契约校验。"},
        {"rule_id": "PRODUCT_ON_SALE", "rule_type": "hard_filter", "description": "产品当前状态为在售。"},
        {"rule_id": "RISK_WITHIN_LIMIT", "rule_type": "hard_filter", "description": f"产品风险等级 {product['risk_level']} 不高于用户测评等级 {user['risk_level']}。"},
        {"rule_id": "AMOUNT_AFFORDABLE", "rule_type": "hard_filter", "description": f"产品起购金额 {minimum} 元不超过可投资金额 {available} 元。"},
    ]
    return reasons, hard_rules + soft_rules
