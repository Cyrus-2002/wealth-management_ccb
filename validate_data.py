"""校验产品、用户 JSON 是否严格符合冻结的 v1 数据契约。"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
SCHEMA_VERSION = "1.0.0"
DISCLAIMER = "仅供学习演示，不构成投资建议。"
ENVELOPE_FIELDS = {"schema_version", "generated_at", "disclaimer", "items"}
PRODUCT_FIELDS = {
    "product_code", "product_name", "issuer", "risk_level", "benchmark_type",
    "benchmark_min", "benchmark_max", "benchmark_display", "term_type",
    "term_days", "min_holding_days", "open_rule", "min_purchase_amount",
    "investment_nature", "currency", "sale_status", "source_type",
    "source_name", "source_url", "collected_at",
}
USER_FIELDS = {
    "user_id", "display_name", "risk_level", "available_amount",
    "term_preference", "investment_goal", "assessment_score", "assessed_at",
}
PRODUCT_NULLABLE = {
    "benchmark_min", "benchmark_max", "benchmark_display", "term_days",
    "source_url", "collected_at",
}
RISK_LEVELS = {f"R{i}" for i in range(1, 6)}
USER_RISK_LEVELS = {f"C{i}" for i in range(1, 6)}
NATURES = {"现金管理", "固收", "固收+", "混合", "权益"}
PUBLIC_SOURCES = {"中国理财网", "建设银行官网", "建信理财官网"}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_datetime(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _check_exact_fields(item: dict[str, Any], expected: set[str], label: str) -> list[str]:
    missing = sorted(expected - set(item))
    extra = sorted(set(item) - expected)
    errors = []
    if missing:
        errors.append(f"{label} 缺少字段：{', '.join(missing)}")
    if extra:
        errors.append(f"{label} 多出字段：{', '.join(extra)}")
    return errors


def validate_product(product: Any, label: str = "产品") -> list[str]:
    """返回单只产品的全部契约错误；空列表表示通过。"""
    if not isinstance(product, dict):
        return [f"{label} 必须是 JSON 对象"]
    errors = _check_exact_fields(product, PRODUCT_FIELDS, label)
    if errors:
        return errors

    for field in PRODUCT_FIELDS - PRODUCT_NULLABLE:
        value = product[field]
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"{label}.{field} 为必填字段，不能为空")

    for field in ("product_code", "product_name", "issuer", "risk_level", "benchmark_type",
                  "term_type", "open_rule", "investment_nature", "currency", "sale_status",
                  "source_type", "source_name"):
        if not isinstance(product[field], str):
            errors.append(f"{label}.{field} 必须是字符串")

    if product["risk_level"] not in RISK_LEVELS:
        errors.append(f"{label}.risk_level 必须为 R1–R5")
    if product["benchmark_type"] not in {"fixed", "range", "other", "none"}:
        errors.append(f"{label}.benchmark_type 枚举无效")
    if product["term_type"] not in {"fixed", "periodic_open", "open_ended"}:
        errors.append(f"{label}.term_type 枚举无效")
    if product["investment_nature"] not in NATURES:
        errors.append(f"{label}.investment_nature 枚举无效")
    if product["currency"] != "CNY":
        errors.append(f"{label}.currency 仅允许 CNY")
    if product["sale_status"] not in {"on_sale", "paused", "sold_out", "closed"}:
        errors.append(f"{label}.sale_status 枚举无效")
    if product["source_type"] not in {"public", "builtin"}:
        errors.append(f"{label}.source_type 枚举无效")

    benchmark_type = product["benchmark_type"]
    minimum = product["benchmark_min"]
    maximum = product["benchmark_max"]
    display = product["benchmark_display"]
    if benchmark_type in {"fixed", "range"}:
        if not _is_number(minimum) or not _is_number(maximum):
            errors.append(f"{label} 数值化基准的上下限必须为有限数值")
        elif minimum < 0 or maximum < minimum:
            errors.append(f"{label} 基准必须满足 0 <= min <= max")
        elif benchmark_type == "fixed" and minimum != maximum:
            errors.append(f"{label} fixed 基准上下限必须相等")
        if not isinstance(display, str) or not display.strip():
            errors.append(f"{label} 数值化基准必须提供 benchmark_display")
    elif benchmark_type == "other":
        if minimum is not None or maximum is not None:
            errors.append(f"{label} other 基准数值必须为 null")
        if not isinstance(display, str) or not display.strip():
            errors.append(f"{label} other 基准必须提供展示文本")
    else:
        if minimum is not None or maximum is not None or display is not None:
            errors.append(f"{label} none 基准的三个展示字段必须为 null")

    term_type = product["term_type"]
    term_days = product["term_days"]
    holding_days = product["min_holding_days"]
    if term_type == "fixed":
        if not _is_int(term_days) or term_days <= 0:
            errors.append(f"{label} 固定期限产品的 term_days 必须为正整数")
        if not _is_int(holding_days) or holding_days != term_days:
            errors.append(f"{label} 固定期限产品的 min_holding_days 必须等于 term_days")
    else:
        if term_days is not None:
            errors.append(f"{label} 非固定期限产品的 term_days 必须为 null")
        if not _is_int(holding_days) or holding_days < 0:
            errors.append(f"{label}.min_holding_days 必须为非负整数")
    if not _is_number(product["min_purchase_amount"]) or product["min_purchase_amount"] < 0:
        errors.append(f"{label}.min_purchase_amount 必须为非负有限数值")

    if product["source_type"] == "public":
        if product["source_name"] not in PUBLIC_SOURCES:
            errors.append(f"{label} 公开来源名称无效")
        if not isinstance(product["source_url"], str) or not product["source_url"].startswith(("http://", "https://")):
            errors.append(f"{label} 公开产品必须有 HTTP/HTTPS source_url")
        if not _valid_datetime(product["collected_at"]):
            errors.append(f"{label} 公开产品必须有带时区的 collected_at")
    else:
        if product["source_name"] != "内置样本":
            errors.append(f"{label} 内置产品 source_name 必须为内置样本")
        if product["source_url"] is not None or product["collected_at"] is not None:
            errors.append(f"{label} 内置产品 source_url 和 collected_at 必须为 null")

    if product["product_code"].startswith("MOCK-"):
        if product["source_type"] != "builtin" or "模拟" not in (product["product_name"] + product["open_rule"]):
            errors.append(f"{label} MOCK 产品必须同时使用内置来源和明确模拟标识")
    return errors


def validate_user(user: Any, label: str = "用户") -> list[str]:
    """返回单个模拟用户的全部契约错误；空列表表示通过。"""
    if not isinstance(user, dict):
        return [f"{label} 必须是 JSON 对象"]
    errors = _check_exact_fields(user, USER_FIELDS, label)
    if errors:
        return errors
    for field in USER_FIELDS - {"assessment_score", "assessed_at"}:
        value = user[field]
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"{label}.{field} 为必填字段，不能为空")
    for field in ("user_id", "display_name", "risk_level", "term_preference", "investment_goal"):
        if not isinstance(user[field], str):
            errors.append(f"{label}.{field} 必须是字符串")
    if user["risk_level"] not in USER_RISK_LEVELS:
        errors.append(f"{label}.risk_level 必须为 C1–C5")
    if not _is_number(user["available_amount"]) or user["available_amount"] < 0:
        errors.append(f"{label}.available_amount 必须为非负有限数值")
    if user["term_preference"] not in {"any", "short", "medium", "long"}:
        errors.append(f"{label}.term_preference 枚举无效")
    if user["investment_goal"] not in {"流动性管理", "稳健增值", "均衡配置", "长期增值"}:
        errors.append(f"{label}.investment_goal 枚举无效")
    score = user["assessment_score"]
    assessed_at = user["assessed_at"]
    if (score is None) != (assessed_at is None):
        errors.append(f"{label} assessment_score 与 assessed_at 必须同时为空或有值")
    if score is not None and (not _is_int(score) or not 5 <= score <= 20):
        errors.append(f"{label}.assessment_score 必须为 5–20 的整数")
    if assessed_at is not None and not _valid_datetime(assessed_at):
        errors.append(f"{label}.assessed_at 必须为带时区时间")
    return errors


def validate_document(document: Any, kind: str) -> list[str]:
    """校验完整文件信封、记录集合及项目数量约束。"""
    if not isinstance(document, dict):
        return [f"{kind}文件顶层必须是对象"]
    errors = _check_exact_fields(document, ENVELOPE_FIELDS, f"{kind}文件")
    if errors:
        return errors
    if document["schema_version"] != SCHEMA_VERSION:
        errors.append(f"{kind}文件 schema_version 必须为 {SCHEMA_VERSION}")
    if document["disclaimer"] != DISCLAIMER:
        errors.append(f"{kind}文件 disclaimer 不符合统一声明")
    if not _valid_datetime(document["generated_at"]):
        errors.append(f"{kind}文件 generated_at 必须为带时区时间")
    items = document["items"]
    if not isinstance(items, list):
        return errors + [f"{kind}文件 items 必须是数组"]

    if kind == "产品":
        for index, item in enumerate(items, 1):
            errors.extend(validate_product(item, f"产品[{index}]"))
        codes = [item.get("product_code") for item in items if isinstance(item, dict)]
        if len(codes) != len(set(codes)):
            errors.append("产品 product_code 存在重复")
        if len(items) < 30:
            errors.append(f"产品数量不足 30，实际为 {len(items)}")
    else:
        for index, item in enumerate(items, 1):
            errors.extend(validate_user(item, f"用户[{index}]"))
        user_ids = [item.get("user_id") for item in items if isinstance(item, dict)]
        if len(user_ids) != len(set(user_ids)):
            errors.append("用户 user_id 存在重复")
        if len(items) != 20:
            errors.append(f"用户数量必须为 20，实际为 {len(items)}")
        counts = Counter(item.get("risk_level") for item in items if isinstance(item, dict))
        for level in sorted(USER_RISK_LEVELS):
            if counts[level] < 3:
                errors.append(f"{level} 用户不足 3 人")
        amounts = [item["available_amount"] for item in items if isinstance(item, dict) and _is_number(item.get("available_amount"))]
        if amounts and (min(amounts) < 1000 or max(amounts) > 1_000_000):
            errors.append("用户可投资金额必须分布在 1 千到 100 万之间")
        preferences = {item.get("term_preference") for item in items if isinstance(item, dict)}
        if not {"short", "medium", "long"}.issubset(preferences):
            errors.append("用户期限偏好必须覆盖短期、中期、长期")
    return errors


def load_and_validate(path: Path, kind: str) -> tuple[Any, list[str]]:
    """读取 UTF-8 JSON 并返回文档及错误列表。"""
    try:
        with path.open("r", encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"无法读取 {path}：{exc}"]
    return document, validate_document(document, kind)


def main() -> int:
    """校验默认数据文件并输出中文验收结果。"""
    products, product_errors = load_and_validate(ROOT / "data" / "products.json", "产品")
    users, user_errors = load_and_validate(ROOT / "data" / "users.json", "用户")
    errors = product_errors + user_errors
    if errors:
        for error in errors:
            print(f"失败：{error}")
        print(f"校验未通过，共 {len(errors)} 个问题。")
        return 1
    public_count = sum(item["source_type"] == "public" for item in products["items"])
    mock_count = sum(item["product_code"].startswith("MOCK-") for item in products["items"])
    risk_counts = Counter(item["risk_level"] for item in users["items"])
    print(f"产品文件：通过（{len(products['items'])} 条，公开 {public_count} 条，模拟 {mock_count} 条）")
    print(f"用户文件：通过（20 条，{dict(sorted(risk_counts.items()))}）")
    print("全部通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
