"""将冻结推荐引擎包装为 FastAPI v1 接口，启动时加载 JSON 到内存。"""

from __future__ import annotations

import copy
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from engine.recommend import recommend
from validate_data import (
    DISCLAIMER,
    ENVELOPE_FIELDS,
    SCHEMA_VERSION,
    USER_RISK_LEVELS,
    validate_product,
    validate_user,
)

ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT / "index.html"
NATURES = {"现金管理", "固收", "固收+", "混合", "权益"}
QUESTION_IDS = {"q1", "q2", "q3", "q4", "q5"}
OPTION_SCORES = {"A": 1, "B": 2, "C": 3, "D": 4}


def now_cn() -> datetime:
    """返回带中国标准时区的当前时间。"""
    return datetime.now(timezone(timedelta(hours=8)))


class APIError(Exception):
    """携带 HTTP 状态、业务码和中文消息的可预期接口错误。"""

    def __init__(self, status_code: int, code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def error_payload(code: int, message: str) -> dict[str, Any]:
    """构造字段不增不减的统一错误信封。"""
    return {"code": code, "message": message, "data": None, "disclaimer": DISCLAIMER}


def success_payload(data: Any) -> dict[str, Any]:
    """构造字段不增不减的统一成功信封。"""
    return {"code": 0, "message": "成功", "data": data, "disclaimer": DISCLAIMER}


class DataStore:
    """维护启动时加载的产品、用户、文件降级状态和测评持久化。"""

    def __init__(self, data_dir: Path):
        self.configure(data_dir)

    def configure(self, data_dir: Path) -> None:
        """设置数据目录，供本地运行及隔离测试使用。"""
        self.data_dir = data_dir
        self.products_path = data_dir / "products.json"
        self.users_path = data_dir / "users.json"
        self.fallback_products_path = data_dir / "fallback" / "products.min.json"
        self.fallback_users_path = data_dir / "fallback" / "users.min.json"
        self.products: list[dict[str, Any]] = []
        self.users: list[dict[str, Any]] = []
        self.product_meta: dict[str, Any] = {}
        self.user_source = "runtime"
        self.product_error: str | None = None
        self.user_error: str | None = None

    def _read_document(self, path: Path, kind: str) -> list[dict[str, Any]]:
        """读取文件信封并逐条校验，拒绝向接口输出残缺记录。"""
        with path.open("r", encoding="utf-8") as handle:
            document = json.load(handle)
        if not isinstance(document, dict) or set(document) != ENVELOPE_FIELDS:
            raise ValueError("文件信封字段不符合契约")
        if document["schema_version"] != SCHEMA_VERSION or document["disclaimer"] != DISCLAIMER:
            raise ValueError("文件版本或声明不符合契约")
        items = document["items"]
        if not isinstance(items, list):
            raise ValueError("items 必须为数组")
        validator = validate_product if kind == "产品" else validate_user
        for index, item in enumerate(items, 1):
            errors = validator(item, f"{kind}[{index}]")
            if errors:
                raise ValueError("；".join(errors))
        return items

    def _build_product_meta(self, warnings: list[str]) -> None:
        """按最终内存集合生成 data_meta，不把模拟数据计为公开数据。"""
        public_count = sum(item["source_type"] == "public" for item in self.products)
        builtin_count = sum(item["source_type"] == "builtin" for item in self.products)
        timestamps = [item["collected_at"] for item in self.products if item["source_type"] == "public"]
        latest = max(timestamps) if timestamps else None
        is_stale = bool(latest and now_cn() - datetime.fromisoformat(latest.replace("Z", "+00:00")) > timedelta(hours=168))
        if public_count == len(self.products) and self.products:
            mode = "public"
        elif public_count == 0:
            mode = "fallback"
        else:
            mode = "mixed"
        messages = list(warnings)
        if mode == "mixed":
            messages.append("当前结果包含内置模拟产品，模拟记录以 MOCK- 编码标识。")
        if is_stale:
            messages.append("公开产品快照已超过 168 小时，结果仅用于离线演示。")
        self.product_meta = {
            "mode": mode,
            "schema_version": SCHEMA_VERSION,
            "product_count": len(self.products),
            "public_count": public_count,
            "builtin_count": builtin_count,
            "latest_collected_at": latest,
            "is_stale": is_stale,
            "warnings": list(dict.fromkeys(messages)),
        }

    def load(self) -> None:
        """启动或测试时重新加载数据；单个数据源失败时尝试内置样本。"""
        self.products, self.users = [], []
        self.product_error = self.user_error = None
        product_warnings: list[str] = []
        runtime_products = None
        try:
            runtime_products = self._read_document(self.products_path, "产品")
        except (OSError, json.JSONDecodeError, ValueError, KeyError) as exc:
            product_warnings.append(f"运行时产品文件不可用，已尝试内置样本：{exc}")
        try:
            fallback_products = self._read_document(self.fallback_products_path, "产品")
        except (OSError, json.JSONDecodeError, ValueError, KeyError):
            fallback_products = None

        if runtime_products is not None and len(runtime_products) >= 12:
            self.products = runtime_products
        elif runtime_products is not None and fallback_products is not None:
            self.products = list(runtime_products)
            codes = {item["product_code"] for item in self.products}
            for item in sorted(fallback_products, key=lambda product: product["product_code"]):
                if len(self.products) >= 12:
                    break
                if item["product_code"] not in codes:
                    self.products.append(item)
                    codes.add(item["product_code"])
            product_warnings.append("有效运行时产品不足 12 个，已使用内置样本补足。")
        elif fallback_products is not None:
            self.products = fallback_products
        else:
            self.product_error = f"缺少或无法读取产品数据文件：{self.products_path}；{self.fallback_products_path}"
        if self.products:
            self._build_product_meta(product_warnings)

        try:
            self.users = self._read_document(self.users_path, "用户")
            self.user_source = "runtime"
        except (OSError, json.JSONDecodeError, ValueError, KeyError):
            try:
                self.users = self._read_document(self.fallback_users_path, "用户")
                self.user_source = "fallback"
            except (OSError, json.JSONDecodeError, ValueError, KeyError):
                self.users = []
                self.user_error = f"缺少或无法读取用户数据文件：{self.users_path}；{self.fallback_users_path}"

    def require_products(self) -> list[dict[str, Any]]:
        """返回内存产品；两档产品文件均不可用时给出明确错误。"""
        if self.product_error or not self.products:
            raise APIError(503, 50301, self.product_error or "产品数据为空，请检查 products.json。")
        return self.products

    def require_users(self) -> list[dict[str, Any]]:
        """返回内存用户；两档用户文件均不可用时给出明确错误。"""
        if self.user_error or not self.users:
            raise APIError(503, 50302, self.user_error or "用户数据为空，请检查 users.json。")
        return self.users

    def get_user(self, user_id: str) -> dict[str, Any]:
        """按 ID 获取用户，不存在时返回契约规定的 40401。"""
        user = next((item for item in self.require_users() if item["user_id"] == user_id), None)
        if user is None:
            raise APIError(404, 40401, f"用户不存在：{user_id}")
        return user

    def persist_users(self) -> None:
        """原子写回完整用户文件，内置模式下不修改内置样本。"""
        document = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": now_cn().isoformat(timespec="seconds"),
            "disclaimer": DISCLAIMER,
            "items": self.users,
        }
        self.users_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.users_path.with_suffix(".json.tmp")
        try:
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(document, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.replace(temporary, self.users_path)
            self.user_source = "runtime"
        except OSError as exc:
            raise APIError(500, 50001, f"用户测评结果无法写入 {self.users_path}：{exc}") from exc


store = DataStore(ROOT / "data")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """应用启动时加载 JSON，关闭时无需外部资源清理。"""
    store.load()
    yield


app = FastAPI(title="建行理财推荐系统引擎", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(APIError)
async def handle_api_error(_: Request, exc: APIError) -> JSONResponse:
    """将可预期业务错误转换为统一中文 JSON。"""
    return JSONResponse(status_code=exc.status_code, content=error_payload(exc.code, exc.message))


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, _: RequestValidationError) -> JSONResponse:
    """区分普通查询参数错误与风险问卷结构错误。"""
    if request.url.path.endswith("/risk-assessment"):
        return JSONResponse(status_code=422, content=error_payload(42201, "风险问卷必须恰好包含 q1–q5，每题选择 A、B、C 或 D。"))
    return JSONResponse(status_code=400, content=error_payload(40001, "请求参数不合法，请检查枚举、分页和 limit 范围。"))


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    """覆盖未知路径等框架 HTTP 错误，避免返回非契约结构。"""
    return JSONResponse(status_code=exc.status_code, content=error_payload(40400 if exc.status_code == 404 else 40000, str(exc.detail)))


@app.get("/api/v1/users")
def get_users() -> dict[str, Any]:
    """返回按用户 ID 升序排列的全部模拟用户。"""
    users = sorted(store.require_users(), key=lambda item: item["user_id"])
    return success_payload({"source": store.user_source, "total": len(users), "items": users})


@app.get("/api/v1/products")
def get_products(
    risk_level: str | None = None,
    investment_nature: str | None = None,
    keyword: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """按精确风险、投资性质和关键词分页筛选产品。"""
    if risk_level is not None and risk_level not in {f"R{i}" for i in range(1, 6)}:
        raise APIError(400, 40001, "risk_level 必须为 R1–R5。")
    if investment_nature is not None and investment_nature not in NATURES:
        raise APIError(400, 40001, "investment_nature 枚举无效。")
    normalized_keyword = keyword.strip().casefold()
    items = []
    for product in store.require_products():
        if risk_level is not None and product["risk_level"] != risk_level:
            continue
        if investment_nature is not None and product["investment_nature"] != investment_nature:
            continue
        searchable = f"{product['product_name']} {product['product_code']} {product['issuer']}".casefold()
        if normalized_keyword and normalized_keyword not in searchable:
            continue
        items.append(product)
    items.sort(key=lambda item: item["product_code"])
    total = len(items)
    start = (page - 1) * page_size
    data = {
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": items[start:start + page_size],
        "data_meta": copy.deepcopy(store.product_meta),
    }
    return success_payload(data)


@app.post("/api/v1/users/{user_id}/risk-assessment")
def submit_assessment(user_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """按五题固定分数计算 C1–C5，并仅写回三个测评字段。"""
    user = store.get_user(user_id)
    answers = payload.get("answers") if set(payload) == {"answers"} else None
    if not isinstance(answers, list) or len(answers) != 5:
        raise APIError(422, 42201, "风险问卷必须恰好包含 q1–q5 各一次。")
    seen = set()
    score = 0
    for answer in answers:
        if not isinstance(answer, dict) or set(answer) != {"question_id", "option_id"}:
            raise APIError(422, 42201, "每题答案只能包含 question_id 和 option_id。")
        question_id, option_id = answer["question_id"], answer["option_id"]
        if question_id not in QUESTION_IDS or question_id in seen or option_id not in OPTION_SCORES:
            raise APIError(422, 42201, "风险问卷存在缺题、重题、未知题目或选项。")
        seen.add(question_id)
        score += OPTION_SCORES[option_id]
    if seen != QUESTION_IDS:
        raise APIError(422, 42201, "风险问卷必须包含 q1–q5。")
    risk_level = "C1" if score <= 7 else "C2" if score <= 10 else "C3" if score <= 13 else "C4" if score <= 16 else "C5"
    previous = {key: user[key] for key in ("risk_level", "assessment_score", "assessed_at")}
    assessed_at = now_cn().isoformat(timespec="seconds")
    user.update({"risk_level": risk_level, "assessment_score": score, "assessed_at": assessed_at})
    try:
        store.persist_users()
    except APIError:
        user.update(previous)
        raise
    data = {
        "user_id": user_id,
        "total_score": score,
        "risk_level": risk_level,
        "assessed_at": assessed_at,
        "user": user,
    }
    return success_payload(data)


@app.get("/api/v1/users/{user_id}/recommendations")
def get_recommendations(user_id: str, limit: int = Query(5, ge=1, le=20)) -> dict[str, Any]:
    """使用最新用户画像调用引擎，并保留仓储级数据来源状态。"""
    user = store.get_user(user_id)
    result = recommend(user, store.require_products(), top_n=limit)
    engine_warnings = result["data_meta"]["warnings"]
    result["data_meta"] = copy.deepcopy(store.product_meta)
    for warning in engine_warnings:
        if warning not in result["data_meta"]["warnings"]:
            result["data_meta"]["warnings"].append(warning)
    return success_payload(result)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """托管单文件演示页面，不引入独立前端服务。"""
    return FileResponse(INDEX_PATH)
