"""生成 20 个确定性模拟用户，并写入冻结契约的 users.json。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DISCLAIMER = "仅供学习演示，不构成投资建议。"

PROFILES = [
    ("C3", 100000, "medium", "稳健增值"),
    ("C1", 5000, "short", "流动性管理"),
    ("C2", 50000, "short", "稳健增值"),
    ("C4", 300000, "long", "长期增值"),
    ("C5", 1000000, "long", "长期增值"),
    ("C1", 1000, "short", "流动性管理"),
    ("C1", 20000, "medium", "稳健增值"),
    ("C1", 200000, "long", "均衡配置"),
    ("C2", 3000, "short", "流动性管理"),
    ("C2", 80000, "medium", "稳健增值"),
    ("C2", 500000, "long", "均衡配置"),
    ("C3", 10000, "short", "流动性管理"),
    ("C3", 150000, "medium", "均衡配置"),
    ("C3", 700000, "long", "长期增值"),
    ("C4", 1000, "short", "流动性管理"),
    ("C4", 60000, "medium", "均衡配置"),
    ("C4", 800000, "long", "长期增值"),
    ("C5", 2000, "short", "流动性管理"),
    ("C5", 250000, "medium", "均衡配置"),
    ("C5", 900000, "long", "长期增值"),
]


def now_cn() -> str:
    """返回带中国标准时区的当前时间。"""
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def generate_users() -> list[dict]:
    """按冻结字段生成 C1–C5 各四人的模拟画像。"""
    return [
        {
            "user_id": f"U{index:03d}",
            "display_name": f"演示用户{index:03d}",
            "risk_level": risk_level,
            "available_amount": amount,
            "term_preference": term_preference,
            "investment_goal": investment_goal,
            "assessment_score": None,
            "assessed_at": None,
        }
        for index, (risk_level, amount, term_preference, investment_goal) in enumerate(PROFILES, 1)
    ]


def write_users(path: Path = ROOT / "data" / "users.json") -> None:
    """以 UTF-8 原子写入模拟用户文件。"""
    document = {
        "schema_version": "1.0.0",
        "generated_at": now_cn(),
        "disclaimer": DISCLAIMER,
        "items": generate_users(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temporary, path)


def main() -> None:
    """生成默认用户文件并打印覆盖情况。"""
    path = ROOT / "data" / "users.json"
    write_users(path)
    print(f"已生成 20 个模拟用户：{path}")
    print("风险等级覆盖：C1、C2、C3、C4、C5（各 4 人）")


if __name__ == "__main__":
    main()
