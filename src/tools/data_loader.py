"""模拟数据加载。数据文件由 data/generate_mock_data.py 生成。"""

import json
from functools import lru_cache

from config import DATA_DIR


def _load(name: str) -> list[dict]:
    path = DATA_DIR / name
    if not path.exists():
        raise FileNotFoundError(
            f"缺少数据文件 {path},请先运行:python data/generate_mock_data.py"
        )
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_products() -> list[dict]:
    return _load("products.json")


@lru_cache(maxsize=1)
def load_users() -> list[dict]:
    return _load("users.json")


@lru_cache(maxsize=1)
def load_behaviors() -> list[dict]:
    return _load("behaviors.json")


@lru_cache(maxsize=1)
def load_daily_metrics() -> list[dict]:
    return _load("daily_metrics.json")


def get_user(user_id: str) -> dict:
    for user in load_users():
        if user["user_id"] == user_id:
            return user
    raise KeyError(f"用户不存在: {user_id}")


def get_user_behaviors(user_id: str) -> list[dict]:
    return [b for b in load_behaviors() if b["user_id"] == user_id]


def get_metrics_by_date(target_date: str | None = None) -> tuple[dict, list[dict]]:
    """返回(目标日指标, 全量历史)。target_date 为空时取最近一天。"""
    metrics = load_daily_metrics()
    if target_date is None:
        return metrics[-1], metrics
    for m in metrics:
        if m["date"] == target_date:
            return m, metrics
    available = f"{metrics[0]['date']} ~ {metrics[-1]['date']}"
    raise KeyError(f"无该日期数据: {target_date}(可用范围 {available})")


def index_products() -> dict[str, dict]:
    return {p["product_id"]: p for p in load_products()}
