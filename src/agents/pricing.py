"""定价策略 Agent:找出定价上最值得调整的商品并给出建议。"""

import json
import time

from config import GROSS_MARGIN_FLOOR
from src.llm import chat_json
from src.state import AgentState
from src.tools.data_loader import load_products
from src.tools.metrics import build_pricing_candidates

SYSTEM = """你是电商定价顾问,服务淘宝女装牛仔裤店铺。

根据商品的毛利率、售罄率、价格分位、退款率,给出调价建议。要求:
- 每个商品明确给出:提价 / 降价 / 维持,以及建议幅度
- 理由必须基于给出的数据
- 提价要考虑是否会伤害动销,降价要考虑是否击穿毛利

只返回 JSON:
{
  "summary": "整体定价策略一句话总结",
  "actions": [
    {"product_id": "P001", "action": "提价|降价|维持", "suggested_price": 159,
     "reason": "理由"}
  ]
}"""


def pricing_agent(state: AgentState) -> dict:
    started = time.time()
    products = load_products()
    candidates = build_pricing_candidates(products)

    payload = {
        "毛利率下限": GROSS_MARGIN_FLOOR,
        "待调价商品": [
            {
                "product_id": c["product_id"],
                "标题": c["title"],
                "现价": c["price"],
                "成本": c["cost"],
                "毛利率": c["gross_margin"],
                "近30天销量": c["sales_30d"],
                "库存": c["stock"],
                "售罄率": c["sell_through_rate"],
                "全店价格分位": c["price_percentile"],
                "退款率": c["refund_rate"],
                "触发原因": c["reasons"],
            }
            for c in candidates
        ],
    }

    llm_result = chat_json(
        SYSTEM,
        json.dumps(payload, ensure_ascii=False, indent=2),
        mock=_mock_pricing(candidates),
    )
    llm_result["actions"] = _enrich_actions(llm_result.get("actions", []), candidates)

    return {
        "pricing_advice": {"candidates": candidates, **llm_result},
        "trace": [
            {
                "agent": "pricing",
                "candidates": len(candidates),
                "started_at": started,
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }


def _enrich_actions(actions: list[dict], candidates: list[dict]) -> list[dict]:
    """LLM 只返回 product_id,这里回填标题与现价,保证下游字段齐全。"""
    by_id = {c["product_id"]: c for c in candidates}
    enriched = []
    for action in actions:
        candidate = by_id.get(action.get("product_id"))
        if candidate is None:
            continue
        enriched.append(
            {
                **action,
                "title": candidate["title"],
                "current_price": candidate["price"],
            }
        )
    return enriched


def _mock_pricing(candidates: list[dict]) -> dict:
    actions = []
    for c in candidates:
        if c["gross_margin"] < GROSS_MARGIN_FLOOR:
            action, price = "提价", round(c["cost"] / (1 - GROSS_MARGIN_FLOOR), -1) + 9
            reason = f"毛利率仅 {c['gross_margin']:.1%},提价至保住 {GROSS_MARGIN_FLOOR:.0%} 毛利线"
        elif c["sales_30d"] < 5 and c["stock"] > 100:
            action, price = "降价", round(c["price"] * 0.8, -1) + 9
            reason = f"近 30 天仅售 {c['sales_30d']} 件,压 {c['stock']} 件库存,降价去化"
        elif c["sell_through_rate"] > 0.7 and c["price_percentile"] < 0.4:
            action, price = "提价", round(c["price"] * 1.1, -1) + 9
            reason = f"售罄率 {c['sell_through_rate']:.1%} 高且定价偏低,有提价空间"
        else:
            action, price = "维持", c["price"]
            reason = "指标接近阈值,建议先观察一周再动价"

        actions.append(
            {
                "product_id": c["product_id"],
                "title": c["title"],
                "current_price": c["price"],
                "action": action,
                "suggested_price": price,
                "reason": reason,
            }
        )

    return {
        "summary": f"共 {len(actions)} 款商品需要调价,优先处理毛利击穿和库存积压两类",
        "actions": actions,
    }
