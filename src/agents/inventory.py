"""库存预警 Agent:断货风险、库存积压、滞销识别与处置建议。"""

import json
import time

from src.llm import chat_json
from src.state import AgentState
from src.tools.data_loader import load_products
from src.tools.metrics import detect_inventory_alerts

SYSTEM = """你是电商库存管理顾问,服务淘宝女装牛仔裤店铺。

根据库存预警清单,给出处置优先级和具体动作。要求:
- 区分"必须今天处理"和"本周内处理"
- 补货建议要给出数量级,清仓建议要给出方式
- 语言简洁,店主能直接照做

只返回 JSON:
{
  "summary": "库存整体状况一句话",
  "urgent_actions": ["今天要做的事1", "事2"],
  "weekly_actions": ["本周内要做的事1", "事2"],
  "capital_note": "资金占用相关提醒"
}"""


def inventory_agent(state: AgentState) -> dict:
    started = time.time()
    products = load_products()
    alerts = detect_inventory_alerts(products)

    by_type: dict[str, list[dict]] = {}
    for alert in alerts:
        by_type.setdefault(alert["type"], []).append(alert)

    frozen_capital = sum(
        p["cost"] * p["stock"]
        for p in products
        if p["sales_30d"] < 5 and p["stock"] > 100
    )

    payload = {
        "断货风险": [a["message"] for a in by_type.get("stockout_risk", [])],
        "库存积压": [a["message"] for a in by_type.get("overstock", [])[:5]],
        "滞销商品": [a["message"] for a in by_type.get("slow_moving", [])[:5]],
        "滞销资金占用": round(frozen_capital, 2),
    }

    llm_result = chat_json(
        SYSTEM,
        json.dumps(payload, ensure_ascii=False, indent=2),
        mock=_mock_inventory(by_type, frozen_capital),
    )

    return {
        "inventory_alerts": {
            "alerts": alerts,
            "counts": {k: len(v) for k, v in by_type.items()},
            "frozen_capital": round(frozen_capital, 2),
            **llm_result,
        },
        "trace": [
            {
                "agent": "inventory",
                "alerts": len(alerts),
                "started_at": started,
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }


def _mock_inventory(by_type: dict[str, list[dict]], frozen_capital: float) -> dict:
    stockout = by_type.get("stockout_risk", [])
    overstock = by_type.get("overstock", [])
    slow = by_type.get("slow_moving", [])

    urgent = [a["suggestion"] for a in stockout[:3]] or ["无紧急补货需求"]
    weekly = []
    if overstock:
        weekly.append(f"{len(overstock)} 款商品库存周转超 90 天,安排降价或搭配销售")
    if slow:
        weekly.append(f"{len(slow)} 款滞销商品建议下架或做清仓专场")
    if not weekly:
        weekly.append("库存结构健康,维持当前补货节奏")

    return {
        "summary": (
            f"断货风险 {len(stockout)} 款,积压 {len(overstock)} 款,滞销 {len(slow)} 款"
        ),
        "urgent_actions": urgent,
        "weekly_actions": weekly,
        "capital_note": f"滞销商品占用资金约 {frozen_capital:,.0f} 元,建议优先释放",
    }
