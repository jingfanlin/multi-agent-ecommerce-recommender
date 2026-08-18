"""确定性计算层的单元测试。

这一层不含 LLM,结果必须完全可预期。
"""

import pytest

from config import (
    CONVERSION_RATE_ALERT,
    REFUND_RATE_ALERT,
    ROI_BREAKEVEN,
    STOCKOUT_DAYS_ALERT,
)
from src.tools.metrics import (
    analyze_product,
    compare_metrics,
    days_of_supply,
    detect_inventory_alerts,
    detect_shop_anomalies,
    gross_margin,
    pct_change,
    price_band_percentile,
    sell_through_rate,
)


class TestPctChange:
    def test_growth(self):
        assert pct_change(120, 100) == 0.2

    def test_decline(self):
        assert pct_change(80, 100) == -0.2

    def test_zero_base_returns_none(self):
        # 基数为 0 时环比无意义,必须返回 None 而不是 0 或 inf
        assert pct_change(50, 0) is None


class TestGrossMargin:
    def test_normal(self):
        assert gross_margin(100, 40) == 0.6

    def test_zero_price(self):
        assert gross_margin(0, 40) == 0.0

    def test_cost_above_price(self):
        assert gross_margin(100, 130) == -0.3


class TestDaysOfSupply:
    def test_normal(self):
        # 300 件库存,30 天卖 30 件(日均 1 件)-> 300 天
        assert days_of_supply(300, 30) == 300.0

    def test_zero_sales_returns_none(self):
        assert days_of_supply(500, 0) is None

    def test_zero_stock(self):
        assert days_of_supply(0, 30) == 0.0


class TestSellThroughRate:
    def test_normal(self):
        assert sell_through_rate(60, 40) == 0.6

    def test_no_data(self):
        assert sell_through_rate(0, 0) == 0.0


class TestPriceBandPercentile:
    def test_middle(self):
        products = [{"price": p} for p in (50, 100, 150, 200)]
        assert price_band_percentile(150, products) == 0.5

    def test_lowest(self):
        products = [{"price": p} for p in (50, 100, 150, 200)]
        assert price_band_percentile(50, products) == 0.0


@pytest.fixture
def history():
    """8 天数据,便于同时验证环比(前一日)与同比(上周同日)。"""
    days = []
    for i in range(8):
        days.append(
            {
                "date": f"2026-08-{10 + i:02d}",
                "visitors": 1000,
                "orders": 30,
                "gmv": 4500.0,
                "avg_order_value": 150.0,
                "conversion_rate": 0.03,
                "refund_rate": 0.25,
                "ad_cost": 400.0,
                "paid_gmv": 1400.0,
                "roi": 3.5,
                "traffic_sources": {"手淘搜索": 500, "直通车": 500},
            }
        )
    return days


class TestCompareMetrics:
    def test_flat_history_has_zero_change(self, history):
        result = compare_metrics(history[-1], history)
        assert result["fields"]["gmv"]["dod"] == 0.0
        assert result["fields"]["gmv"]["wow"] == 0.0

    def test_detects_growth(self, history):
        history[-1]["gmv"] = 5400.0
        result = compare_metrics(history[-1], history)
        assert result["fields"]["gmv"]["dod"] == 0.2

    def test_first_day_has_no_baseline(self, history):
        result = compare_metrics(history[0], history)
        assert result["fields"]["gmv"]["dod"] is None
        assert result["fields"]["gmv"]["wow"] is None
        assert result["prev_date"] is None


class TestShopAnomalies:
    def test_healthy_day_has_no_high_alerts(self, history):
        comparison = compare_metrics(history[-1], history)
        alerts = detect_shop_anomalies(history[-1], comparison)
        assert [a for a in alerts if a["level"] == "high"] == []

    def test_roi_below_breakeven(self, history):
        history[-1]["roi"] = ROI_BREAKEVEN - 0.5
        comparison = compare_metrics(history[-1], history)
        types = {a["type"] for a in detect_shop_anomalies(history[-1], comparison)}
        assert "roi_below_breakeven" in types

    def test_refund_rate_over_threshold(self, history):
        history[-1]["refund_rate"] = REFUND_RATE_ALERT + 0.05
        comparison = compare_metrics(history[-1], history)
        types = {a["type"] for a in detect_shop_anomalies(history[-1], comparison)}
        assert "refund_rate_high" in types

    def test_conversion_below_floor(self, history):
        history[-1]["conversion_rate"] = CONVERSION_RATE_ALERT - 0.005
        comparison = compare_metrics(history[-1], history)
        types = {a["type"] for a in detect_shop_anomalies(history[-1], comparison)}
        assert "conversion_low" in types

    def test_ad_up_but_conversion_down(self, history):
        # 推广加投 50% 而转化率跌 40%,应识别为无效流量
        history[-1]["ad_cost"] = 600.0
        history[-1]["conversion_rate"] = 0.018
        comparison = compare_metrics(history[-1], history)
        types = {a["type"] for a in detect_shop_anomalies(history[-1], comparison)}
        assert "ad_up_conversion_down" in types


@pytest.fixture
def product():
    return {
        "product_id": "P001",
        "title": "高腰深蓝直筒牛仔裤",
        "style": "直筒",
        "price": 159.0,
        "cost": 60.0,
        "stock": 300,
        "sales_30d": 90,
        "refund_rate": 0.2,
        "rating": 4.6,
    }


class TestAnalyzeProduct:
    def test_computes_margin_and_supply(self, product):
        snap = analyze_product(product)
        assert snap["gross_margin"] == pytest.approx(0.6226, abs=1e-4)
        assert snap["days_of_supply"] == 100.0
        assert snap["gmv_30d"] == pytest.approx(14310.0)

    def test_profit_excludes_refunds(self, product):
        snap = analyze_product(product)
        # (159-60) * 90 * (1-0.2)
        assert snap["profit_30d"] == pytest.approx(7128.0)


class TestInventoryAlerts:
    def test_stockout_risk(self, product):
        product["stock"] = 10  # 日均 3 件 -> 约 3.3 天售罄
        alerts = detect_inventory_alerts([product])
        assert alerts[0]["type"] == "stockout_risk"
        assert alerts[0]["days_of_supply"] < STOCKOUT_DAYS_ALERT

    def test_overstock(self, product):
        product["stock"] = 900  # 日均 3 件 -> 300 天
        types = {a["type"] for a in detect_inventory_alerts([product])}
        assert "overstock" in types

    def test_slow_moving(self, product):
        product["sales_30d"] = 2
        product["stock"] = 500
        types = {a["type"] for a in detect_inventory_alerts([product])}
        assert "slow_moving" in types

    def test_healthy_product_no_alert(self, product):
        product["stock"] = 150  # 日均 3 件 -> 50 天,落在预警区间之间
        assert detect_inventory_alerts([product]) == []

    def test_high_alerts_sort_first(self, product):
        stockout = {**product, "product_id": "P002", "stock": 10}
        overstock = {**product, "product_id": "P003", "stock": 900}
        alerts = detect_inventory_alerts([overstock, stockout])
        assert alerts[0]["level"] == "high"
