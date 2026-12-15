"""推荐引擎的合规红线、边界条件和真实数据演示测试。"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from engine.recommend import recommend

ROOT = Path(__file__).resolve().parent.parent


def make_user(risk: str = "C2", amount: int = 50000, preference: str = "short") -> dict:
    """构造符合用户契约的测试画像。"""
    return {
        "user_id": "TEST-U",
        "display_name": "测试用户",
        "risk_level": risk,
        "available_amount": amount,
        "term_preference": preference,
        "investment_goal": "稳健增值",
        "assessment_score": None,
        "assessed_at": None,
    }


def make_product(code: str, risk: str, minimum: float = 1000, days: int = 30, benchmark: bool = True) -> dict:
    """构造符合产品契约的测试产品，可按用例覆盖风险和金额。"""
    return {
        "product_code": code,
        "product_name": f"测试产品{code}",
        "issuer": "测试理财公司",
        "risk_level": risk,
        "benchmark_type": "range" if benchmark else "none",
        "benchmark_min": 2.0 if benchmark else None,
        "benchmark_max": 2.8 if benchmark else None,
        "benchmark_display": "2.00%–2.80%（测试基准，不代表收益承诺）" if benchmark else None,
        "term_type": "fixed",
        "term_days": days,
        "min_holding_days": days,
        "open_rule": f"测试固定期限 {days} 天。",
        "min_purchase_amount": minimum,
        "investment_nature": "固收",
        "currency": "CNY",
        "sale_status": "on_sale",
        "source_type": "builtin",
        "source_name": "内置样本",
        "source_url": None,
        "collected_at": None,
    }


def test_c2_never_receives_r3_r4_r5() -> None:
    """C2 用户面对 R3/R4/R5 候选时风险越级数必须为零。"""
    products = [make_product(f"P{i}", f"R{i}") for i in range(1, 6)]
    result = recommend(make_user("C2"), products)
    violations = [item for item in result["items"] if int(item["product"]["risk_level"][1]) > 2]
    assert violations == []
    assert len(result["items"]) == 2
    assert next(x["count"] for x in result["excluded_summary"] if x["rule_id"] == "RISK_ABOVE_USER") == 3


def test_unaffordable_products_are_filtered() -> None:
    """起购金额超过用户资金的产品全部过滤且不会靠高分复活。"""
    products = [
        make_product("CHEAP", "R2", 1000),
        make_product("EXPENSIVE", "R2", 50001),
        make_product("TOO-EXPENSIVE", "R1", 100000),
    ]
    result = recommend(make_user("C2", 50000), products)
    assert {item["product"]["product_code"] for item in result["items"]} == {"CHEAP"}
    assert next(x["count"] for x in result["excluded_summary"] if x["rule_id"] == "INSUFFICIENT_AMOUNT") == 2


def test_returns_all_eligible_when_fewer_than_top_n() -> None:
    """合格产品不足 top_n 时全部返回且不抛出异常。"""
    products = [make_product("P1", "R1"), make_product("P2", "R2")]
    result = recommend(make_user("C2"), products, top_n=8)
    assert len(result["items"]) == 2
    assert result["eligible_count"] == 2
    assert result["limit"] == 8
    assert [item["rank"] for item in result["items"]] == [1, 2]


def test_reasons_do_not_contain_null_or_none() -> None:
    """未披露基准不会进入推荐理由，也不出现 null/None 字样。"""
    product = make_product("NO-BENCHMARK", "R2", benchmark=False)
    result = recommend(make_user("C2"), [product])
    reasons = " ".join(result["items"][0]["recommendation_reasons"])
    assert "null" not in reasons.lower()
    assert "none" not in reasons.lower()
    assert "未披露" not in reasons


def test_filter_order_uses_first_failure() -> None:
    """非在售且风险、金额均不合格时只统计首个失败原因。"""
    product = make_product("PAUSED", "R5", 999999)
    product["sale_status"] = "paused"
    result = recommend(make_user("C1", 1000), [product])
    counts = {entry["rule_id"]: entry["count"] for entry in result["excluded_summary"]}
    assert counts == {
        "INVALID_REQUIRED_DATA": 0,
        "NOT_ON_SALE": 1,
        "RISK_ABOVE_USER": 0,
        "INSUFFICIENT_AMOUNT": 0,
    }


def test_real_products_c2_short_sample_returns_eight() -> None:
    """使用实际 products.json 验证 C2、5 万元、短期样例输出八项。"""
    products = json.loads((ROOT / "data" / "products.json").read_text(encoding="utf-8"))["items"]
    result = recommend(make_user("C2", 50000, "short"), products, top_n=8)
    assert len(result["items"]) == 8
    assert all(int(item["product"]["risk_level"][1]) <= 2 for item in result["items"])
    assert all(item["product"]["min_purchase_amount"] <= 50000 for item in result["items"])
    assert all("null" not in " ".join(item["recommendation_reasons"]).lower() for item in result["items"])
