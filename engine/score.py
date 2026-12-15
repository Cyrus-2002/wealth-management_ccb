"""推荐引擎的五维确定性评分，默认权重集中定义且允许覆盖。"""

from __future__ import annotations

import math
from typing import Any

from .filter import risk_number

DEFAULT_WEIGHTS = {
    "risk_fit": 0.30,
    "term_fit": 0.25,
    "goal_fit": 0.20,
    "benchmark_fit": 0.15,
    "purchase_fit": 0.10,
}
GOAL_MATRIX = {
    "流动性管理": {"现金管理": 1.0, "固收": 0.75, "固收+": 0.35, "混合": 0.2, "权益": 0.1},
    "稳健增值": {"现金管理": 0.75, "固收": 1.0, "固收+": 0.8, "混合": 0.4, "权益": 0.1},
    "均衡配置": {"现金管理": 0.45, "固收": 0.75, "固收+": 1.0, "混合": 0.9, "权益": 0.5},
    "长期增值": {"现金管理": 0.25, "固收": 0.5, "固收+": 0.75, "混合": 0.9, "权益": 1.0},
}


def resolve_weights(weights: dict[str, float] | None = None) -> tuple[dict[str, float], str | None]:
    """校验五维权重；缺失或非法配置回退默认值并给出中文告警。"""
    if weights is None:
        return dict(DEFAULT_WEIGHTS), None
    try:
        if set(weights) != set(DEFAULT_WEIGHTS):
            raise ValueError("权重字段不一致")
        resolved = {key: float(value) for key, value in weights.items()}
        if any(not math.isfinite(value) or not 0 <= value <= 1 for value in resolved.values()):
            raise ValueError("权重超出范围")
        if not math.isclose(sum(resolved.values()), 1.0, abs_tol=0.000001):
            raise ValueError("权重总和不为 1")
        return resolved, None
    except (TypeError, ValueError):
        return dict(DEFAULT_WEIGHTS), "推荐权重配置无效，已使用默认权重。"


def risk_fit(user: dict[str, Any], product: dict[str, Any]) -> float:
    """按用户与产品风险等级差计算风险匹配原始分。"""
    distance = risk_number(user["risk_level"]) - risk_number(product["risk_level"])
    return {0: 1.0, 1: 0.9, 2: 0.75, 3: 0.6, 4: 0.4}[distance]


def effective_holding_days(product: dict[str, Any]) -> int:
    """按期限类型取得用于评分的最短资金占用天数。"""
    return product["term_days"] if product["term_type"] == "fixed" else product["min_holding_days"]


def term_fit(user: dict[str, Any], product: dict[str, Any]) -> float:
    """按短期、中期、长期或不限偏好计算期限匹配原始分。"""
    days = effective_holding_days(product)
    preference = user["term_preference"]
    if preference == "any":
        return 1.0
    if preference == "short":
        return 1.0 if days <= 90 else 0.6 if days <= 180 else 0.2
    if preference == "medium":
        if 91 <= days <= 365:
            return 1.0
        if days <= 90:
            return 0.75
        return 0.6 if days <= 730 else 0.2
    if days > 365:
        return 1.0
    if days >= 181:
        return 0.8
    return 0.6 if days >= 91 else 0.4


def goal_fit(user: dict[str, Any], product: dict[str, Any]) -> float:
    """按冻结启发式矩阵计算投资性质与目标匹配分。"""
    return GOAL_MATRIX[user["investment_goal"]][product["investment_nature"]]


def purchase_fit(user: dict[str, Any], product: dict[str, Any]) -> float:
    """按起购金额占可投资金额比例计算资金占用原始分。"""
    available = user["available_amount"]
    ratio = 0.0 if available == 0 else product["min_purchase_amount"] / available
    if ratio <= 0.01:
        return 1.0
    if ratio <= 0.10:
        return 0.85
    if ratio <= 0.30:
        return 0.65
    if ratio <= 0.50:
        return 0.5
    return 0.3


def benchmark_scores(products: list[dict[str, Any]]) -> list[float]:
    """在同一产品风险等级内计算业绩比较基准中点的相对位置。"""
    scores = [0.5] * len(products)
    groups: dict[str, list[tuple[int, float]]] = {}
    for index, product in enumerate(products):
        if product["benchmark_type"] not in {"fixed", "range"}:
            continue
        midpoint = (product["benchmark_min"] + product["benchmark_max"]) / 2
        groups.setdefault(product["risk_level"], []).append((index, midpoint))
    for group in groups.values():
        values = [value for _, value in group]
        if len(values) < 2 or min(values) == max(values):
            continue
        lowest, highest = min(values), max(values)
        for index, value in group:
            scores[index] = (value - lowest) / (highest - lowest)
    return scores


def score_products(user: dict[str, Any], products: list[dict[str, Any]], weights: dict[str, float]) -> list[dict[str, Any]]:
    """计算五维明细和百分制总分，不执行过滤或最终名次截断。"""
    benchmarks = benchmark_scores(products)
    scored = []
    for index, product in enumerate(products):
        raw = {
            "risk_fit": risk_fit(user, product),
            "term_fit": term_fit(user, product),
            "goal_fit": goal_fit(user, product),
            "benchmark_fit": benchmarks[index],
            "purchase_fit": purchase_fit(user, product),
        }
        total = 100 * sum(raw[key] * weights[key] for key in raw)
        breakdown = {
            key: {
                "raw_score": round(raw[key], 6),
                "weight": weights[key],
                "weighted_points": round(100 * raw[key] * weights[key], 2),
            }
            for key in DEFAULT_WEIGHTS
        }
        scored.append({"product": product, "score": round(total, 2), "score_breakdown": breakdown})
    return scored
