"""确定性指标计算:同环比、售罄天数、毛利率、异常判定。

这一层不调用 LLM,保证结果可复现、可单测。
"""

from config import (
    CONVERSION_RATE_ALERT,
    GROSS_MARGIN_FLOOR,
    OVERSTOCK_DAYS_ALERT,
    REFUND_RATE_ALERT,
    ROI_BREAKEVEN,
    ROI_HEALTHY,
    SLOW_MOVING_SALES,
    STOCKOUT_DAYS_ALERT,
)

COMPARE_FIELDS = [
    ("visitors", "访客数"),
    ("orders", "订单数"),
    ("gmv", "成交额"),
    ("avg_order_value", "客单价"),
    ("conversion_rate", "支付转化率"),
    ("refund_rate", "退款率"),
    ("ad_cost", "推广花费"),
    ("roi", "投产比"),
]


def pct_change(current: float, previous: float) -> float | None:
    """环比变化率。基数为 0 时无意义,返回 None 而非 0 或 inf。"""
    if previous == 0:
        return None
    return round((current - previous) / previous, 4)


def gross_margin(price: float, cost: float) -> float:
    if price <= 0:
        return 0.0
    return round((price - cost) / price, 4)


def days_of_supply(stock: int, sales_30d: int) -> float | None:
    """按近 30 天日均销量估算库存可售天数。零销量时不可估算。"""
    if sales_30d <= 0:
        return None
    return round(stock / (sales_30d / 30), 1)


def sell_through_rate(sales_30d: int, stock: int) -> float:
    """售罄率 = 期间销量 / (期间销量 + 期末库存)。"""
    total = sales_30d + stock
    if total == 0:
        return 0.0
    return round(sales_30d / total, 4)


def compare_metrics(target: dict, history: list[dict]) -> dict:
    """计算目标日相对前一日与上周同日的变化。"""
    dates = [m["date"] for m in history]
    idx = dates.index(target["date"])

    prev_day = history[idx - 1] if idx >= 1 else None
    last_week = history[idx - 7] if idx >= 7 else None

    result = {
        "date": target["date"],
        "prev_date": prev_day["date"] if prev_day else None,
        "last_week_date": last_week["date"] if last_week else None,
        "fields": {},
    }
    for key, label in COMPARE_FIELDS:
        result["fields"][key] = {
            "label": label,
            "value": target[key],
            "prev_value": prev_day[key] if prev_day else None,
            "dod": pct_change(target[key], prev_day[key]) if prev_day else None,
            "wow": pct_change(target[key], last_week[key]) if last_week else None,
        }
    return result


def detect_shop_anomalies(target: dict, comparison: dict) -> list[dict]:
    """基于阈值与环比识别店铺级经营异常。"""
    alerts: list[dict] = []
    fields = comparison["fields"]

    roi = target["roi"]
    if roi < ROI_BREAKEVEN:
        alerts.append(
            {
                "type": "roi_below_breakeven",
                "level": "high",
                "metric": "投产比",
                "value": roi,
                "threshold": ROI_BREAKEVEN,
                "message": f"投产比 {roi} 已跌破盈亏线 {ROI_BREAKEVEN},推广处于亏损投放",
            }
        )
    elif roi < ROI_HEALTHY:
        alerts.append(
            {
                "type": "roi_below_healthy",
                "level": "medium",
                "metric": "投产比",
                "value": roi,
                "threshold": ROI_HEALTHY,
                "message": f"投产比 {roi} 低于健康线 {ROI_HEALTHY},推广效率偏弱",
            }
        )

    refund = target["refund_rate"]
    if refund > REFUND_RATE_ALERT:
        alerts.append(
            {
                "type": "refund_rate_high",
                "level": "high",
                "metric": "退款率",
                "value": refund,
                "threshold": REFUND_RATE_ALERT,
                "message": f"退款率 {refund:.1%} 超过红线 {REFUND_RATE_ALERT:.0%}",
            }
        )

    conv = target["conversion_rate"]
    if conv < CONVERSION_RATE_ALERT:
        alerts.append(
            {
                "type": "conversion_low",
                "level": "high",
                "metric": "支付转化率",
                "value": conv,
                "threshold": CONVERSION_RATE_ALERT,
                "message": f"支付转化率 {conv:.2%} 低于下限 {CONVERSION_RATE_ALERT:.0%}",
            }
        )

    ad_dod = fields["ad_cost"]["dod"]
    conv_dod = fields["conversion_rate"]["dod"]
    if ad_dod is not None and conv_dod is not None and ad_dod > 0.3 and conv_dod < -0.15:
        alerts.append(
            {
                "type": "ad_up_conversion_down",
                "level": "high",
                "metric": "推广效率",
                "value": {"ad_cost_dod": ad_dod, "conversion_dod": conv_dod},
                "threshold": None,
                "message": (
                    f"推广花费环比 +{ad_dod:.1%} 但转化率环比 {conv_dod:.1%},"
                    "加投未带来转化,存在无效流量"
                ),
            }
        )

    gmv_dod = fields["gmv"]["dod"]
    if gmv_dod is not None and gmv_dod < -0.2:
        alerts.append(
            {
                "type": "gmv_drop",
                "level": "medium",
                "metric": "成交额",
                "value": gmv_dod,
                "threshold": -0.2,
                "message": f"成交额环比下滑 {gmv_dod:.1%}",
            }
        )

    return alerts


def analyze_product(product: dict) -> dict:
    """单商品的确定性指标快照。"""
    margin = gross_margin(product["price"], product["cost"])
    dos = days_of_supply(product["stock"], product["sales_30d"])
    return {
        "product_id": product["product_id"],
        "title": product["title"],
        "style": product["style"],
        "price": product["price"],
        "cost": product["cost"],
        "gross_margin": margin,
        "stock": product["stock"],
        "sales_30d": product["sales_30d"],
        "days_of_supply": dos,
        "sell_through_rate": sell_through_rate(product["sales_30d"], product["stock"]),
        "refund_rate": product["refund_rate"],
        "rating": product["rating"],
        "gmv_30d": round(product["price"] * product["sales_30d"], 2),
        "profit_30d": round(
            (product["price"] - product["cost"])
            * product["sales_30d"]
            * (1 - product["refund_rate"]),
            2,
        ),
    }


def detect_inventory_alerts(products: list[dict]) -> list[dict]:
    """库存维度预警:断货风险、积压、滞销。"""
    alerts: list[dict] = []
    for product in products:
        snap = analyze_product(product)
        dos = snap["days_of_supply"]

        if dos is not None and dos < STOCKOUT_DAYS_ALERT:
            alerts.append(
                {
                    "type": "stockout_risk",
                    "level": "high",
                    "product_id": snap["product_id"],
                    "title": snap["title"],
                    "days_of_supply": dos,
                    "stock": snap["stock"],
                    "sales_30d": snap["sales_30d"],
                    "message": f"{snap['title']} 预计 {dos} 天售罄,需立即补货",
                    "suggestion": f"建议补货 {int(snap['sales_30d'] / 30 * 21)} 件(覆盖 3 周)",
                }
            )
        elif dos is not None and dos > OVERSTOCK_DAYS_ALERT:
            alerts.append(
                {
                    "type": "overstock",
                    "level": "medium",
                    "product_id": snap["product_id"],
                    "title": snap["title"],
                    "days_of_supply": dos,
                    "stock": snap["stock"],
                    "sales_30d": snap["sales_30d"],
                    "message": f"{snap['title']} 按当前动销需 {dos} 天才能消化,库存积压",
                    "suggestion": "建议降价促销或搭配清仓",
                }
            )

        if snap["sales_30d"] < SLOW_MOVING_SALES and snap["stock"] > 100:
            alerts.append(
                {
                    "type": "slow_moving",
                    "level": "medium",
                    "product_id": snap["product_id"],
                    "title": snap["title"],
                    "days_of_supply": dos,
                    "stock": snap["stock"],
                    "sales_30d": snap["sales_30d"],
                    "message": (
                        f"{snap['title']} 近 30 天仅售 {snap['sales_30d']} 件,"
                        f"仍压 {snap['stock']} 件库存"
                    ),
                    "suggestion": "建议下架或清仓处理,释放资金占用",
                }
            )

    order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: (order[a["level"]], a.get("days_of_supply") or 0))
    return alerts


def price_band_percentile(price: float, products: list[dict]) -> float:
    """价格在全店商品中的分位,用于判断定价偏高还是偏低。"""
    prices = sorted(p["price"] for p in products)
    if not prices:
        return 0.0
    below = sum(1 for p in prices if p < price)
    return round(below / len(prices), 4)


def build_pricing_candidates(products: list[dict], limit: int = 8) -> list[dict]:
    """挑出定价上最值得调整的商品:毛利过低、高动销低价、滞销高库存。"""
    candidates = []
    for product in products:
        snap = analyze_product(product)
        snap["price_percentile"] = price_band_percentile(product["price"], products)
        reasons = []
        priority = 0

        if snap["gross_margin"] < GROSS_MARGIN_FLOOR:
            reasons.append(f"毛利率 {snap['gross_margin']:.1%} 低于下限 {GROSS_MARGIN_FLOOR:.0%}")
            priority += 3
        if snap["sell_through_rate"] > 0.7 and snap["price_percentile"] < 0.4:
            reasons.append(
                f"售罄率 {snap['sell_through_rate']:.1%} 高但定价处于全店 "
                f"{snap['price_percentile']:.0%} 分位,存在提价空间"
            )
            priority += 2
        if snap["sales_30d"] < SLOW_MOVING_SALES and snap["stock"] > 100:
            reasons.append("动销停滞且库存高,需降价去化")
            priority += 2
        if snap["refund_rate"] > REFUND_RATE_ALERT and snap["sales_30d"] > 50:
            reasons.append(f"退款率 {snap['refund_rate']:.1%} 偏高,实际利润被侵蚀")
            priority += 1

        if reasons:
            snap["reasons"] = reasons
            snap["priority"] = priority
            candidates.append(snap)

    candidates.sort(key=lambda c: (-c["priority"], -c["gmv_30d"]))
    return candidates[:limit]
