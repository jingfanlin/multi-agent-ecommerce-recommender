"""多路召回与加权排序。

四路召回:风格偏好、价格带匹配、热销度、协同过滤(共现)。
各路输出归一化到 [0,1],再按 config.RECALL_WEIGHTS 融合。
"""

from collections import defaultdict

from config import RECALL_WEIGHTS
from src.tools.data_loader import load_behaviors

ACTION_WEIGHTS = {"view": 1.0, "cart": 3.0, "order": 5.0, "refund": -4.0}


def build_user_stats(behaviors: list[dict], products_by_id: dict[str, dict]) -> dict:
    """从行为流水聚合出用户的确定性统计,作为画像的事实依据。"""
    style_score: dict[str, float] = defaultdict(float)
    prices: list[float] = []
    order_prices: list[float] = []
    action_counts: dict[str, int] = defaultdict(int)
    viewed: set[str] = set()
    ordered: set[str] = set()

    for b in behaviors:
        product = products_by_id.get(b["product_id"])
        if product is None:
            continue
        action = b["action"]
        action_counts[action] += 1
        style_score[product["style"]] += ACTION_WEIGHTS.get(action, 0.0)

        if action == "view":
            viewed.add(b["product_id"])
            prices.append(product["price"])
        elif action == "order":
            ordered.add(b["product_id"])
            order_prices.append(product["price"])

    # 有下单记录时以下单价为准,否则退回浏览价
    basis = order_prices or prices
    if basis:
        ordered_prices = sorted(basis)
        n = len(ordered_prices)
        price_low = ordered_prices[int(n * 0.25)]
        price_high = ordered_prices[min(n - 1, int(n * 0.75))]
        price_avg = round(sum(basis) / n, 2)
    else:
        price_low = price_high = price_avg = 0.0

    views = action_counts["view"]
    orders = action_counts["order"]
    refunds = action_counts["refund"]

    return {
        "style_preference": dict(
            sorted(style_score.items(), key=lambda kv: -kv[1])
        ),
        "top_style": max(style_score, key=style_score.get) if style_score else None,
        "price_low": price_low,
        "price_high": price_high,
        "price_avg": price_avg,
        "action_counts": dict(action_counts),
        "view_to_order_rate": round(orders / views, 4) if views else 0.0,
        "refund_rate": round(refunds / orders, 4) if orders else 0.0,
        "viewed_ids": sorted(viewed),
        "ordered_ids": sorted(ordered),
    }


def _normalize(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    lo, hi = min(scores.values()), max(scores.values())
    if hi == lo:
        return {k: 1.0 for k in scores}
    return {k: (v - lo) / (hi - lo) for k, v in scores.items()}


def recall_by_style(stats: dict, products: list[dict]) -> dict[str, float]:
    prefs = stats["style_preference"]
    if not prefs:
        return {}
    max_score = max(prefs.values()) or 1.0
    return {
        p["product_id"]: max(0.0, prefs.get(p["style"], 0.0)) / max_score
        for p in products
    }


def recall_by_price(stats: dict, products: list[dict]) -> dict[str, float]:
    """价格落在用户历史价格带内得满分,越偏离衰减越多。"""
    low, high = stats["price_low"], stats["price_high"]
    if not low or not high:
        return {}
    span = max(high - low, 1.0)
    scores = {}
    for p in products:
        price = p["price"]
        if low <= price <= high:
            scores[p["product_id"]] = 1.0
        else:
            distance = (low - price) if price < low else (price - high)
            scores[p["product_id"]] = max(0.0, 1.0 - distance / (span * 2))
    return scores


def recall_by_hot(products: list[dict]) -> dict[str, float]:
    """热销度综合销量、评分与退款率——高退款的爆款不应无脑推荐。"""
    raw = {
        p["product_id"]: p["sales_30d"] * (p["rating"] / 5.0) * (1 - p["refund_rate"])
        for p in products
    }
    return _normalize(raw)


def recall_by_cf(stats: dict, products: list[dict]) -> dict[str, float]:
    """基于商品共现的简化协同过滤:买过同款的人还买了什么。"""
    seeds = set(stats["ordered_ids"]) or set(stats["viewed_ids"])
    if not seeds:
        return {}

    user_items: dict[str, set[str]] = defaultdict(set)
    for b in load_behaviors():
        if b["action"] in ("order", "cart"):
            user_items[b["user_id"]].add(b["product_id"])

    cooccur: dict[str, float] = defaultdict(float)
    for items in user_items.values():
        overlap = items & seeds
        if not overlap:
            continue
        # 重合越多说明兴趣越接近,其余商品权重越高
        weight = len(overlap) / len(seeds)
        for item in items - seeds:
            cooccur[item] += weight

    scores = _normalize(dict(cooccur))
    return {p["product_id"]: scores.get(p["product_id"], 0.0) for p in products}


def rank_products(
    stats: dict, products: list[dict], top_n: int, exclude_ordered: bool = True
) -> list[dict]:
    """四路召回加权融合,返回 Top-N 及各路得分明细。"""
    channels = {
        "style": recall_by_style(stats, products),
        "price": recall_by_price(stats, products),
        "hot": recall_by_hot(products),
        "cf": recall_by_cf(stats, products),
    }

    ordered_ids = set(stats["ordered_ids"]) if exclude_ordered else set()
    ranked = []
    for product in products:
        pid = product["product_id"]
        if pid in ordered_ids or product["stock"] <= 0:
            continue

        detail = {name: round(ch.get(pid, 0.0), 4) for name, ch in channels.items()}
        total = sum(RECALL_WEIGHTS[name] * score for name, score in detail.items())
        ranked.append(
            {
                "product_id": pid,
                "title": product["title"],
                "style": product["style"],
                "wash": product["wash"],
                "fit": product["fit"],
                "price": product["price"],
                "rating": product["rating"],
                "sales_30d": product["sales_30d"],
                "refund_rate": product["refund_rate"],
                "sizes": product["sizes"],
                "score": round(total, 4),
                "channel_scores": detail,
            }
        )

    ranked.sort(key=lambda r: -r["score"])
    return ranked[:top_n]
