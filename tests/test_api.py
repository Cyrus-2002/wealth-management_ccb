"""FastAPI 正常路径、404、数据缺失及响应字段契约测试。"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app, store
from validate_data import PRODUCT_FIELDS, USER_FIELDS

ROOT = Path(__file__).resolve().parent.parent
TOP_LEVEL_FIELDS = {"code", "message", "data", "disclaimer"}
RECOMMENDATION_FIELDS = {
    "user_id", "risk_level", "generated_at", "limit", "candidate_count",
    "eligible_count", "excluded_summary", "items", "result_message", "data_meta",
}
ITEM_FIELDS = {"rank", "product", "score", "score_breakdown", "recommendation_reasons", "matched_rules"}
DATA_META_FIELDS = {
    "mode", "schema_version", "product_count", "public_count", "builtin_count",
    "latest_collected_at", "is_stale", "warnings",
}


@pytest.fixture
def client(tmp_path: Path):
    """为每个用例复制独立数据目录，避免测评写回污染真实样本。"""
    data_dir = tmp_path / "data"
    shutil.copytree(ROOT / "data", data_dir)
    store.configure(data_dir)
    with TestClient(app) as test_client:
        yield test_client


def test_users_normal_path_and_exact_fields(client: TestClient) -> None:
    """用户列表返回 20 人且用户字段与契约逐项一致。"""
    response = client.get("/api/v1/users")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == TOP_LEVEL_FIELDS
    assert set(payload["data"]) == {"source", "total", "items"}
    assert payload["data"]["total"] == 20
    assert all(set(user) == USER_FIELDS for user in payload["data"]["items"])


def test_products_normal_path_and_exact_fields(client: TestClient) -> None:
    """产品分页响应、产品和 data_meta 均无多余或缺失字段。"""
    response = client.get("/api/v1/products", params={"page": 1, "page_size": 2})
    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == {"page", "page_size", "total", "items", "data_meta"}
    assert len(data["items"]) == 2
    assert all(set(product) == PRODUCT_FIELDS for product in data["items"])
    assert set(data["data_meta"]) == DATA_META_FIELDS


def test_recommendation_response_matches_contract(client: TestClient) -> None:
    """推荐响应、推荐项、五维分数和命中规则逐字段符合契约。"""
    response = client.get("/api/v1/users/U003/recommendations", params={"limit": 8})
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == TOP_LEVEL_FIELDS
    data = payload["data"]
    assert set(data) == RECOMMENDATION_FIELDS
    assert set(data["data_meta"]) == DATA_META_FIELDS
    assert len(data["items"]) == 8
    for item in data["items"]:
        assert set(item) == ITEM_FIELDS
        assert set(item["product"]) == PRODUCT_FIELDS
        assert set(item["score_breakdown"]) == {"risk_fit", "term_fit", "goal_fit", "benchmark_fit", "purchase_fit"}
        assert all(set(detail) == {"raw_score", "weight", "weighted_points"} for detail in item["score_breakdown"].values())
        assert all(set(rule) == {"rule_id", "rule_type", "description"} for rule in item["matched_rules"])
        assert int(item["product"]["risk_level"][1]) <= 2
        assert item["product"]["min_purchase_amount"] <= 50000


def test_unknown_user_returns_chinese_404(client: TestClient) -> None:
    """不存在的 user_id 返回 404、40401 和中文错误消息。"""
    response = client.get("/api/v1/users/UNKNOWN/recommendations")
    assert response.status_code == 404
    payload = response.json()
    assert set(payload) == TOP_LEVEL_FIELDS
    assert payload["code"] == 40401
    assert payload["data"] is None
    assert "用户不存在" in payload["message"]


def test_assessment_returns_level_and_persists(client: TestClient) -> None:
    """五个 A 答案得到 5 分 C1，响应和写回字段保持契约。"""
    answers = [{"question_id": f"q{i}", "option_id": "A"} for i in range(1, 6)]
    response = client.post("/api/v1/users/U001/risk-assessment", json={"answers": answers})
    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == {"user_id", "total_score", "risk_level", "assessed_at", "user"}
    assert data["total_score"] == 5
    assert data["risk_level"] == "C1"
    assert data["user"]["assessment_score"] == 5
    assert set(data["user"]) == USER_FIELDS
    refreshed = client.get("/api/v1/users").json()["data"]["items"]
    assert next(user for user in refreshed if user["user_id"] == "U001")["risk_level"] == "C1"


def test_invalid_assessment_returns_422_envelope(client: TestClient) -> None:
    """缺题问卷不部分计分，返回统一 42201 错误。"""
    response = client.post("/api/v1/users/U001/risk-assessment", json={"answers": []})
    assert response.status_code == 422
    assert response.json()["code"] == 42201
    assert set(response.json()) == TOP_LEVEL_FIELDS


def test_missing_all_data_files_identifies_paths(tmp_path: Path) -> None:
    """运行时和内置文件都缺失时，错误明确指出涉及的数据文件。"""
    store.configure(tmp_path / "missing-data")
    with TestClient(app) as test_client:
        products = test_client.get("/api/v1/products")
        users = test_client.get("/api/v1/users")
    assert products.status_code == 503
    assert products.json()["code"] == 50301
    assert "products.json" in products.json()["message"]
    assert users.status_code == 503
    assert users.json()["code"] == 50302
    assert "users.json" in users.json()["message"]
