"""生成可复现的模拟数据:商品库、用户、行为流水、店铺日度经营指标。

场景为淘宝女装牛仔裤店铺,数值按该类目的真实经营特征建模
(退货率偏高、推广占比大、爆款集中度高)。
"""

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import BEHAVIOR_DAYS, DATA_DIR, MOCK_DATA_SEED

STYLES = ["直筒", "微喇", "小脚", "阔腿", "锥形", "紧身"]
WASHES = ["深蓝", "浅蓝", "水洗白", "黑色", "灰蓝"]
SIZES = ["S", "M", "L", "XL", "XXL"]
FITS = ["高腰", "中腰", "低腰"]
TRAFFIC_SOURCES = ["手淘搜索", "直通车", "手淘推荐", "淘宝客", "店铺收藏", "万相台"]

# 不同风格的退货率基线:版型越贴身,尺码纠纷越多
STYLE_REFUND_BASE = {
    "直筒": 0.22,
    "微喇": 0.26,
    "小脚": 0.31,
    "阔腿": 0.20,
    "锥形": 0.27,
    "紧身": 0.36,
}

PRICE_BANDS = [(69, 99), (99, 159), (159, 239), (239, 359)]


def _round2(x: float) -> float:
    return round(x + 1e-9, 2)


def _round4(x: float) -> float:
    return round(x + 1e-9, 4)


def gen_products(rng: random.Random, n: int = 40) -> list[dict]:
    products = []
    for i in range(1, n + 1):
        style = rng.choice(STYLES)
        wash = rng.choice(WASHES)
        fit = rng.choice(FITS)
        low, high = rng.choice(PRICE_BANDS)
        price = float(rng.randrange(low, high, 10) + 9)
        # 女装牛仔裤成本率通常 30%-45%
        cost = _round2(price * rng.uniform(0.30, 0.45))

        # 销量服从长尾分布:少数爆款贡献大部分销量
        if i <= 4:
            sales_30d = rng.randint(280, 620)
        elif i <= 14:
            sales_30d = rng.randint(60, 220)
        else:
            sales_30d = rng.randint(0, 45)

        refund_rate = _round2(
            min(0.55, max(0.08, rng.gauss(STYLE_REFUND_BASE[style], 0.05)))
        )
        rating = _round2(min(5.0, max(3.2, rng.gauss(4.6, 0.25))))

        # 滞销款往往压着高库存
        if sales_30d < 20:
            stock = rng.randint(150, 900)
        else:
            stock = rng.randint(int(sales_30d * 0.3), int(sales_30d * 3.5) + 20)

        products.append(
            {
                "product_id": f"P{i:03d}",
                "title": f"{fit}{wash}{style}牛仔裤",
                "style": style,
                "wash": wash,
                "fit": fit,
                "price": price,
                "cost": cost,
                "stock": stock,
                "sales_30d": sales_30d,
                "refund_rate": refund_rate,
                "rating": rating,
                "review_count": int(sales_30d * rng.uniform(0.12, 0.35)),
                "sizes": rng.sample(SIZES, k=rng.randint(3, 5)),
                "listed_days": rng.randint(15, 400),
            }
        )
    return products


def gen_users(rng: random.Random, n: int = 30) -> list[dict]:
    users = []
    for i in range(1, n + 1):
        band = rng.choice(PRICE_BANDS)
        users.append(
            {
                "user_id": f"U{i:03d}",
                "nickname": f"买家{i:03d}",
                "size": rng.choice(SIZES),
                "register_days": rng.randint(10, 1200),
                "city_tier": rng.choice(["一线", "新一线", "二线", "三线及以下"]),
                # 记录真实偏好用于生成行为,画像 Agent 需要从行为反推
                "_true_style": rng.choice(STYLES),
                "_true_price_band": list(band),
            }
        )
    return users


def gen_behaviors(
    rng: random.Random, users: list[dict], products: list[dict], days: int
) -> list[dict]:
    """按 浏览 -> 加购 -> 下单 -> 退款 的漏斗生成行为流水。"""
    behaviors = []
    today = date.today()
    by_style: dict[str, list[dict]] = {}
    for p in products:
        by_style.setdefault(p["style"], []).append(p)

    for user in users:
        pref_style = user["_true_style"]
        low, high = user["_true_price_band"]
        n_views = rng.randint(8, 45)

        for _ in range(n_views):
            # 70% 浏览落在偏好风格上,其余随机探索
            if rng.random() < 0.7 and by_style.get(pref_style):
                product = rng.choice(by_style[pref_style])
            else:
                product = rng.choice(products)

            days_ago = rng.randint(0, days - 1)
            ts = (today - timedelta(days=days_ago)).isoformat()
            behaviors.append(
                {
                    "user_id": user["user_id"],
                    "product_id": product["product_id"],
                    "action": "view",
                    "date": ts,
                }
            )

            # 价格落在偏好带内时加购意愿显著更高
            in_band = low <= product["price"] <= high
            cart_p = 0.28 if in_band else 0.08
            if rng.random() >= cart_p:
                continue
            behaviors.append(
                {
                    "user_id": user["user_id"],
                    "product_id": product["product_id"],
                    "action": "cart",
                    "date": ts,
                }
            )

            if rng.random() >= 0.30:
                continue
            behaviors.append(
                {
                    "user_id": user["user_id"],
                    "product_id": product["product_id"],
                    "action": "order",
                    "date": ts,
                    "amount": product["price"],
                }
            )

            if rng.random() < product["refund_rate"]:
                behaviors.append(
                    {
                        "user_id": user["user_id"],
                        "product_id": product["product_id"],
                        "action": "refund",
                        "date": ts,
                        "amount": product["price"],
                    }
                )

    behaviors.sort(key=lambda b: (b["date"], b["user_id"]))
    return behaviors


def gen_daily_metrics(rng: random.Random, days: int) -> list[dict]:
    """生成近 N 天店铺日度经营指标,并在最近一天注入一处可被识别的异常。"""
    metrics = []
    today = date.today()
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        # 周末流量高于工作日
        weekend_boost = 1.25 if d.weekday() >= 5 else 1.0

        visitors = int(rng.gauss(1400, 180) * weekend_boost)
        conversion = max(0.008, rng.gauss(0.028, 0.005))
        orders = max(1, int(visitors * conversion))
        avg_price = rng.gauss(155, 18)
        gmv = _round2(orders * avg_price)
        paid_gmv = _round2(gmv * rng.uniform(0.20, 0.32))
        # 先抽当日 ROI 再反推推广花费,避免两者独立生成导致 ROI 失真
        roi = max(1.2, rng.gauss(3.4, 0.7))
        ad_cost = _round2(paid_gmv / roi)
        refund_rate = max(0.05, rng.gauss(0.26, 0.04))

        metrics.append(
            {
                "date": d.isoformat(),
                "visitors": visitors,
                "orders": orders,
                "gmv": gmv,
                "avg_order_value": _round2(gmv / orders),
                "conversion_rate": _round4(orders / visitors),
                "refund_rate": _round4(refund_rate),
                "refund_amount": _round2(gmv * refund_rate),
                "ad_cost": ad_cost,
                "paid_gmv": paid_gmv,
                "roi": _round2(roi),
                "review_count": int(orders * rng.uniform(0.15, 0.35)),
                "avg_rating": _round2(min(5.0, rng.gauss(4.6, 0.15))),
                "traffic_sources": {
                    src: int(visitors * w)
                    for src, w in zip(
                        TRAFFIC_SOURCES, _split_weights(rng, len(TRAFFIC_SOURCES))
                    )
                },
            }
        )

    # 最近一天注入经营异常:推广加投但转化下滑,ROI 跌破盈亏线、退款率冲上红线
    last = metrics[-1]
    last["ad_cost"] = _round2(last["ad_cost"] * 1.7)
    last["conversion_rate"] = _round4(last["conversion_rate"] * 0.62)
    last["orders"] = max(1, int(last["visitors"] * last["conversion_rate"]))
    last["gmv"] = _round2(last["orders"] * last["avg_order_value"])
    last["paid_gmv"] = _round2(last["gmv"] * 0.26)
    last["roi"] = _round2(last["paid_gmv"] / last["ad_cost"])
    last["refund_rate"] = _round4(min(0.55, last["refund_rate"] * 1.35))
    last["refund_amount"] = _round2(last["gmv"] * last["refund_rate"])

    return metrics


def _split_weights(rng: random.Random, n: int) -> list[float]:
    raw = [rng.uniform(0.5, 2.0) for _ in range(n)]
    total = sum(raw)
    return [x / total for x in raw]


def main() -> None:
    rng = random.Random(MOCK_DATA_SEED)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    products = gen_products(rng)
    users = gen_users(rng)
    behaviors = gen_behaviors(rng, users, products, BEHAVIOR_DAYS)
    daily_metrics = gen_daily_metrics(rng, BEHAVIOR_DAYS)

    for name, payload in [
        ("products.json", products),
        ("users.json", users),
        ("behaviors.json", behaviors),
        ("daily_metrics.json", daily_metrics),
    ]:
        path = DATA_DIR / name
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"已生成 {path.name}: {len(payload)} 条")


if __name__ == "__main__":
    main()
