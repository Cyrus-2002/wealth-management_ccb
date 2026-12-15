"""使用 Playwright 采集公开募集产品，并以人工 JSON 或显式模拟数据降级。"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from validate_data import DISCLAIMER, validate_document, validate_product

ROOT = Path(__file__).resolve().parent
CHINAWEALTH_QUERY = "https://www.chinawealth.com.cn/lcweb/management/proScreen"
CCB_PRODUCTS = "https://finance.ccb.com/chn/finance/products/self/product_list.shtml"
WEALTHCCB_PRODUCTS = "https://www.wealthccb.com/#/product"
WEALTHCCB_DETAIL = "https://www.wealthccb.com/#/product-detail?id={code}"


def now_cn() -> str:
    """返回带中国标准时区的当前时间。"""
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def pause(minimum: float = 0.8, maximum: float = 1.8) -> None:
    """在公开页面操作之间加入随机延时，降低访问频率。"""
    time.sleep(random.uniform(minimum, maximum))


def goto_with_retry(page: Any, url: str, attempts: int = 3) -> None:
    """用无头浏览器打开页面，失败时按抖动间隔重试。"""
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            page.goto(url, wait_until="networkidle", timeout=60000)
            return
        except Exception as exc:  # 浏览器超时、证书和站点拦截统一降级
            last_error = exc
            print(f"页面访问第 {attempt} 次失败：{url}；{exc}")
            if attempt < attempts:
                pause(1.5 * attempt, 3.0 * attempt)
    raise RuntimeError(f"页面重试后仍不可用：{url}") from last_error


def query_chinawealth(page: Any, issuer_keyword: str) -> dict[str, dict[str, str]]:
    """检索中国理财网募集产品，返回可用于交叉核对的产品表。"""
    goto_with_retry(page, CHINAWEALTH_QUERY)
    notice = page.get_by_text("我知道了", exact=True)
    if notice.count() and notice.first.is_visible():
        notice.first.click()
    issuer = page.locator(".el-form-item").filter(
        has=page.locator('label:text-is("发行机构：")')
    ).locator("input")
    issuer.fill(issuer_keyword)
    page.get_by_text("查询", exact=True).first.click()
    page.wait_for_timeout(2000)
    observations: dict[str, dict[str, str]] = {}
    for row in page.locator("table").last.locator("tbody tr").all():
        cells = [cell.strip() for cell in row.locator("td").all_inner_texts()]
        if len(cells) < 8:
            continue
        name, registration_code, issuer_name = cells[1].strip(), cells[2].strip(), cells[3].strip()
        if issuer_keyword == "建信理财" and issuer_name != "建信理财有限责任公司":
            continue
        if issuer_keyword == "中国建设银行" and issuer_name != "中国建设银行股份有限公司":
            continue
        observations[name] = {
            "registration_code": registration_code,
            "issuer": issuer_name,
            "term_text": cells[6].strip(),
            "risk_text": cells[7].strip(),
        }
    print(f"中国理财网检索 {issuer_keyword}：{len(observations)} 条募集产品")
    pause()
    return observations


def inspect_ccb_channel(page: Any) -> int:
    """访问建行公开理财频道并读取可见产品数量，不访问登录功能。"""
    goto_with_retry(page, CCB_PRODUCTS)
    body = page.locator("body").inner_text()
    match = re.search(r"共找到\s*(\d+)\s*只", body)
    count = int(match.group(1)) if match else 0
    print(f"建行官网理财频道：页面显示 {count} 只符合默认区域条件的产品")
    pause()
    return count


def collect_wealthccb_rows(page: Any) -> list[dict[str, Any]]:
    """筛选建信理财官网的募集状态，并逐页读取浏览器已接收的列表数据。"""
    goto_with_retry(page, WEALTHCCB_PRODUCTS)
    with page.expect_response(lambda response: response.url.endswith("/website/v1/api/product/list"), timeout=30000) as pending:
        page.get_by_text("募集", exact=True).last.click()
    payload = pending.value.json()
    data = payload.get("data", {})
    rows = list(data.get("content", []))
    total_pages = data.get("totalPages", 1)
    for page_number in range(2, total_pages + 1):
        pause()
        with page.expect_response(lambda response: response.url.endswith("/website/v1/api/product/list"), timeout=30000) as pending:
            page.locator(".el-pager").get_by_text(str(page_number), exact=True).click()
        rows.extend(pending.value.json().get("data", {}).get("content", []))
    print(f"建信理财官网募集列表：{len(rows)} 条")
    return rows


def parse_benchmark(raw: Any) -> tuple[str, float | None, float | None, str | None]:
    """仅解析公开业绩比较基准，不把七日年化或成立以来收益混作基准。"""
    if raw is None or not str(raw).strip():
        return "none", None, None, None
    text = str(raw).strip()
    values = re.findall(r"(?<!\d)(\d+(?:\.\d+)?)\s*%", text)
    if not values:
        return "other", None, None, text
    numbers = [float(value) for value in values[:2]]
    if len(numbers) == 1:
        return "fixed", numbers[0], numbers[0], text
    return "range", min(numbers), max(numbers), text


def infer_nature(name: str) -> str | None:
    """按公开产品名称中的投资性质用词映射到冻结枚举。"""
    if "现金管理" in name:
        return "现金管理"
    if "混合" in name:
        return "混合"
    if "权益" in name and "固收" not in name:
        return "权益"
    if "固收+" in name or "固收增强" in name:
        return "固收+"
    if "固收" in name or "固定收益" in name:
        return "固收"
    return None


def normalize_wealthccb(row: dict[str, Any], collected_at: str) -> dict[str, Any] | None:
    """将建信理财公开列表记录转换为产品契约，不填补未公开必填值。"""
    name = str(row.get("name") or "").strip()
    code = str(row.get("ecd") or "").strip()
    risk_level = row.get("riskLevel")
    amount = row.get("lwrAmt")
    nature = infer_nature(name)
    if not name or not code or risk_level not in {f"R{i}" for i in range(1, 6)}:
        return None
    if amount is None or nature is None or "美元" in name or "港币" in name:
        return None

    raw_term = row.get("trm")
    try:
        days = int(raw_term) if raw_term not in (None, "", "无固定期限") else None
    except (TypeError, ValueError):
        days = None
    if days and days > 0:
        term_type, term_days, holding_days = "fixed", days, days
        open_rule = f"公开披露为封闭式产品，产品期限 {days} 天。"
    elif "最低持有" in name:
        match = re.search(r"最低持有\s*(\d+)\s*天", name)
        if not match:
            return None
        holding_days = int(match.group(1))
        term_type, term_days = "periodic_open", None
        open_rule = f"公开披露为开放式产品，最低持有 {holding_days} 天。"
    elif "按日" in name or "每日" in name:
        term_type, term_days, holding_days = "open_ended", None, 0
        open_rule = "公开披露为按日开放式产品，具体交易规则以产品说明书为准。"
    else:
        return None

    benchmark_type, benchmark_min, benchmark_max, benchmark_display = parse_benchmark(
        row.get("fndPerfcmprbssAmt")
    )
    return {
        "product_code": code,
        "product_name": name,
        "issuer": "建信理财有限责任公司",
        "risk_level": risk_level,
        "benchmark_type": benchmark_type,
        "benchmark_min": benchmark_min,
        "benchmark_max": benchmark_max,
        "benchmark_display": benchmark_display,
        "term_type": term_type,
        "term_days": term_days,
        "min_holding_days": holding_days,
        "open_rule": open_rule,
        "min_purchase_amount": float(amount),
        "investment_nature": nature,
        "currency": "CNY",
        "sale_status": "on_sale",
        "source_type": "public",
        "source_name": "建信理财官网",
        "source_url": WEALTHCCB_DETAIL.format(code=code),
        "collected_at": collected_at,
    }


def collect_public_products() -> list[dict[str, Any]]:
    """用同一无头浏览器访问三个公开渠道，失败时返回已验证记录。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("未安装 Playwright，公开采集降级。")
        return []

    products: list[dict[str, Any]] = []
    try:
        with sync_playwright() as playwright:
            launch_options: dict[str, Any] = {"headless": True, "args": ["--no-sandbox"]}
            chromium = os.environ.get("CHROMIUM_PATH", "/usr/bin/chromium")
            if Path(chromium).exists():
                launch_options["executable_path"] = chromium
            browser = playwright.chromium.launch(**launch_options)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            for keyword in ("建信理财", "中国建设银行"):
                try:
                    query_chinawealth(page, keyword)
                except Exception as exc:
                    print(f"中国理财网检索降级：{exc}")
            try:
                inspect_ccb_channel(page)
            except Exception as exc:
                print(f"建行官网访问降级：{exc}")
            try:
                rows = collect_wealthccb_rows(page)
                collected_at = now_cn()
                for row in rows:
                    product = normalize_wealthccb(row, collected_at)
                    if product and not validate_product(product):
                        products.append(product)
            except Exception as exc:
                print(f"建信理财官网采集降级：{exc}")
            browser.close()
    except Exception as exc:
        print(f"无头浏览器启动或访问失败：{exc}")
    return products


def load_manual_products(directory: Path | None) -> list[dict[str, Any]]:
    """读取人工说明书经逐条外部抽取后的完整 JSON，不自行增加备注字段。"""
    if not directory or not directory.exists():
        return []
    products = []
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            candidates = payload.get("items", []) if isinstance(payload, dict) and "items" in payload else [payload]
            for candidate in candidates:
                errors = validate_product(candidate, str(path))
                if errors:
                    print(f"人工抽取文件未通过，已跳过：{path}；{'; '.join(errors)}")
                else:
                    products.append(candidate)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"人工抽取文件无法读取：{path}；{exc}")
    print(f"人工说明书抽取记录：{len(products)} 条")
    return products


def make_mock_products(count: int) -> list[dict[str, Any]]:
    """生成显式 MOCK 编码、内置来源和模拟名称的演示产品。"""
    natures = ["现金管理", "固收", "固收+", "混合", "权益"]
    terms = [(0, "open_ended"), (30, "periodic_open"), (90, "fixed"), (180, "fixed"), (365, "fixed")]
    products = []
    for index in range(1, count + 1):
        risk_number = (index - 1) % 5 + 1
        days, term_type = terms[(index - 1) % len(terms)]
        minimum = round(1.8 + risk_number * 0.35 + (index % 3) * 0.1, 2)
        if term_type == "fixed":
            term_days, holding_days = days, days
            rule = f"模拟固定期限 {days} 天，仅用于功能演示（模拟数据）。"
        elif term_type == "periodic_open":
            term_days, holding_days = None, days
            rule = f"模拟定期开放，最低持有 {days} 天（模拟数据）。"
        else:
            term_days, holding_days = None, 0
            rule = "模拟每日开放，最低持有 0 天（模拟数据）。"
        products.append({
            "product_code": f"MOCK-{index:03d}",
            "product_name": f"模拟{natures[(index - 1) % 5]}演示产品{index:03d}",
            "issuer": "模拟理财公司",
            "risk_level": f"R{risk_number}",
            "benchmark_type": "range",
            "benchmark_min": minimum,
            "benchmark_max": round(minimum + 0.4, 2),
            "benchmark_display": f"{minimum:.2f}%–{minimum + 0.4:.2f}%（模拟业绩比较基准，不代表收益承诺）",
            "term_type": term_type,
            "term_days": term_days,
            "min_holding_days": holding_days,
            "open_rule": rule,
            "min_purchase_amount": [1, 1000, 10000, 50000, 100000][(index - 1) % 5],
            "investment_nature": natures[(index - 1) % 5],
            "currency": "CNY",
            "sale_status": "on_sale",
            "source_type": "builtin",
            "source_name": "内置样本",
            "source_url": None,
            "collected_at": None,
        })
    return products


def write_document(path: Path, items: list[dict[str, Any]]) -> None:
    """按统一文件信封原子写入 UTF-8 JSON。"""
    document = {
        "schema_version": "1.0.0",
        "generated_at": now_cn(),
        "disclaimer": DISCLAIMER,
        "items": items,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temporary, path)


def main() -> int:
    """执行公开采集、人工记录导入、模拟补足及写前完整校验。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=30, help="最低产品数量，默认 30")
    parser.add_argument("--manual-dir", type=Path, help="人工说明书逐条抽取后的 JSON 目录")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "products.json")
    args = parser.parse_args()
    if args.target < 30:
        parser.error("--target 不得低于 30")

    public_products = collect_public_products()
    manual_products = load_manual_products(args.manual_dir)
    merged: dict[str, dict[str, Any]] = {}
    for product in public_products + manual_products:
        merged.setdefault(product["product_code"], product)
    products = list(merged.values())
    public_count = len(products)
    if len(products) < args.target:
        for mock in make_mock_products(args.target - len(products)):
            products.append(mock)
    products.sort(key=lambda item: item["product_code"])
    document = {
        "schema_version": "1.0.0",
        "generated_at": now_cn(),
        "disclaimer": DISCLAIMER,
        "items": products,
    }
    errors = validate_document(document, "产品")
    if errors:
        for error in errors:
            print(f"校验失败：{error}")
        return 1
    write_document(args.output, products)
    write_document(ROOT / "data" / "fallback" / "products.min.json", make_mock_products(12))
    print(f"公开及人工记录 {public_count} 条，模拟补足 {len(products) - public_count} 条，总计 {len(products)} 条。")
    print(f"已写入：{args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
