"""汇总 Agent:把 B 端四路结论合成一份面向店主的运营决策简报。"""

import json
import time

from src.llm import chat_json
from src.state import AgentState

SYSTEM = """你是电商运营总监,负责把各条线的分析汇总成给店主看的日度决策简报。

要求:
- 先说今天最重要的一件事
- 动作建议按优先级排序,每条都要能直接执行
- 不重复各条线已经说过的原话,做整合和取舍
- 面向不懂技术的店主,语言直白

只返回 JSON:
{
  "headline": "今天最重要的一句话",
  "situation": "整体经营状况 2-3 句",
  "priority_actions": [
    {"priority": 1, "action": "具体动作", "owner": "运营|投手|客服|仓库", "reason": "为什么"}
  ],
  "risks": ["需要警惕的风险1", "风险2"]
}"""


def synthesizer_agent(state: AgentState) -> dict:
    started = time.time()
    analysis = state.get("data_analysis", {})
    pricing = state.get("pricing_advice", {})
    inventory = state.get("inventory_alerts", {})
    marketing = state.get("marketing_advice", {})

    payload = {
        "日期": analysis.get("date"),
        "数据分析": {
            "结论": analysis.get("conclusion"),
            "关键发现": analysis.get("key_findings"),
            "原因推测": analysis.get("root_causes"),
        },
        "定价": {
            "结论": pricing.get("summary"),
            "待调价商品数": len(pricing.get("actions", [])),
        },
        "库存": {
            "结论": inventory.get("summary"),
            "紧急动作": inventory.get("urgent_actions"),
            "资金占用": inventory.get("capital_note"),
        },
        "营销": {
            "结论": marketing.get("summary"),
            "推广动作": marketing.get("ad_actions"),
            "预算建议": marketing.get("budget_note"),
        },
    }

    llm_result = chat_json(
        SYSTEM,
        json.dumps(payload, ensure_ascii=False, indent=2),
        mock=_mock_brief(analysis, pricing, inventory, marketing),
    )

    return {
        "operator_brief": llm_result,
        "trace": [
            {
                "agent": "synthesizer",
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }


def _mock_brief(
    analysis: dict, pricing: dict, inventory: dict, marketing: dict
) -> dict:
    anomalies = analysis.get("anomalies", [])
    high = [a for a in anomalies if a["level"] == "high"]

    if high:
        headline = f"今天有 {len(high)} 项高风险异常:{high[0]['message']}"
    else:
        headline = analysis.get("conclusion", "今日经营平稳")

    metrics = analysis.get("metrics", {})
    situation = (
        f"成交额 {metrics.get('gmv', 0):,.0f} 元,订单 {metrics.get('orders', 0)} 单,"
        f"投产比 {metrics.get('roi', 0)}。"
        f"{analysis.get('conclusion', '')}"
    )

    actions = []
    priority = 1
    for ad_action in (marketing.get("ad_actions") or [])[:2]:
        actions.append(
            {
                "priority": priority,
                "action": ad_action,
                "owner": "投手",
                "reason": "推广效率是当前最直接的止损点",
            }
        )
        priority += 1

    for urgent in (inventory.get("urgent_actions") or [])[:2]:
        actions.append(
            {
                "priority": priority,
                "action": urgent,
                "owner": "仓库",
                "reason": "断货会直接损失已有流量",
            }
        )
        priority += 1

    pricing_actions = pricing.get("actions", [])
    if pricing_actions:
        first = pricing_actions[0]
        actions.append(
            {
                "priority": priority,
                "action": (
                    f"{first.get('title', first.get('product_id', ''))} "
                    f"{first.get('action', '调价')}至 {first.get('suggested_price', '')} 元"
                ),
                "owner": "运营",
                "reason": first.get("reason", ""),
            }
        )

    risks = [a["message"] for a in anomalies] or ["暂无显著风险"]
    if inventory.get("frozen_capital", 0) > 20000:
        risks.append(inventory.get("capital_note", ""))

    return {
        "headline": headline,
        "situation": situation,
        "priority_actions": actions,
        "risks": risks,
    }
