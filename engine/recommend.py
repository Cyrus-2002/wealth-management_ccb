"""推荐主入口：先硬过滤，再评分、生成解释并按契约返回。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .filter import filter_products
from .reason import build_reason_data
from .score import DEFAULT_WEIGHTS, resolve_weights, score_products

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "recommendation.json"


def now_cn() -> datetime:
    """返回带中国标准时区的当前时间对象。"""
    return datetime.now(timezone(timedelta(hours=8)))


def load_configuration() -> tuple[dict[str, float], list[str], int]:
    """读取本地评分配置，缺失或非法时使用默认权重并返回告警。"""
    warnings = []
    stale_hours = 168
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as handle:
            config = json.load(handle)
        weights, warning = resolve_weights(config.get("weights"))
        if warning:
            warnings.append(warning)
        candidate_stale = config.get("stale_hours", 168)
        if isinstance(candidate_stale, (int, float)) and candidate_stale > 0:
            stale_hours = int(candidate_stale)
    except (OSError, json.JSONDecodeError, AttributeError):
        weights = dict(DEFAULT_WEIGHTS)
        warnings.append("推荐权重配置无效，已使用默认权重。")
    return weights, warnings, stale_hours


def build_data_meta(products: list[dict[str, Any]], warnings: list[str], stale_hours: int) -> dict[str, Any]:
    """根据实际输入统计公开、模拟、过期及配置降级状态。"""
    public_count = sum(product.get("source_type") == "public" for product in products)
    builtin_count = sum(product.get("source_type") == "builtin" for product in products)
    timestamps = [product["collected_at"] for product in products if product.get("source_type") == "public" and product.get("collected_at")]
    latest = max(timestamps) if timestamps else None
    is_stale = False
    if latest:
        collected = datetime.fromisoformat(latest.replace("Z", "+00:00"))
        is_stale = now_cn() - collected > timedelta(hours=stale_hours)
    if public_count == len(products) and products:
        mode = "public"
    elif public_count == 0:
        mode = "fallback"
    else:
        mode = "mixed"
    messages = list(warnings)
    if mode == "mixed":
        messages.append("当前结果包含内置模拟产品，模拟记录以 MOCK- 编码标识。")
    elif mode == "fallback" and products:
        messages.append("正在使用内置模拟产品数据。")
    if is_stale:
        messages.append(f"公开产品快照已超过 {stale_hours} 小时，结果仅用于离线演示。")
    return {
        "mode": mode,
        "schema_version": "1.0.0",
        "product_count": len(products),
        "public_count": public_count,
        "builtin_count": builtin_count,
        "latest_collected_at": latest,
        "is_stale": is_stale,
        "warnings": messages,
    }


def recommend(user: dict[str, Any], products: list[dict[str, Any]], top_n: int = 8) -> dict[str, Any]:
    """按推荐结果 schema 返回前 N 项，合格产品不足 N 时全部返回。"""
    if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n < 1:
        raise ValueError("top_n 必须是大于等于 1 的整数")
    weights, warnings, stale_hours = load_configuration()
    eligible, excluded_summary = filter_products(user, products)
    scored = score_products(user, eligible, weights)
    scored.sort(key=lambda item: (-item["score"], item["product"]["product_code"]))
    items = []
    for rank, entry in enumerate(scored[:top_n], 1):
        reasons, matched_rules = build_reason_data(user, entry["product"], entry["score_breakdown"])
        items.append({
            "rank": rank,
            "product": entry["product"],
            "score": entry["score"],
            "score_breakdown": entry["score_breakdown"],
            "recommendation_reasons": reasons,
            "matched_rules": matched_rules,
        })
    returned = len(items)
    message = f"已按适当性规则筛选，返回 {returned} 项推荐。" if returned else "暂无符合风险、在售状态和起购金额要求的产品。"
    return {
        "user_id": user["user_id"],
        "risk_level": user["risk_level"],
        "generated_at": now_cn().isoformat(timespec="seconds"),
        "limit": top_n,
        "candidate_count": len(products),
        "eligible_count": len(eligible),
        "excluded_summary": excluded_summary,
        "items": items,
        "result_message": message,
        "data_meta": build_data_meta(products, warnings, stale_hours),
    }
