"""营销建议 Agent:汇入数据分析、定价、库存三路结果,给出投放与活动建议。

这是 B 端并行分支的第一个汇聚点。
"""

import json
import time

from config import ROI_BREAKEVEN, ROI_HEALTHY
from src.llm import chat_json
from src.state import AgentState

SYSTEM = """你是电商营销顾问,服务淘宝女装牛仔裤店铺。

已有数据分析、定价、库存三方面的结论,请给出营销侧的动作建议。要求:
- 推广预算怎么调(加投/收缩/换计划),必须说清理由
- 活动怎么配合库存(清仓款做什么活动,爆款做什么)
- 只给能落地的动作,不讲空话

只返回 JSON:
{
  "summary": "营销策略一句话总结",
  "ad_actions": ["推广动作1", "动作2"],
  "campaign_actions": ["活动动作1", "动作2"],
  "budget_note": "预算调整建议"
}"""


def marketing_agent(state: AgentState) -> dict:
    started = time.time()
    analysis = state.get("data_analysis", {})
    pricing = state.get("pricing_advice", {})
    inventory = state.get("inventory_alerts", {})

    metrics = analysis.get("metrics", {})
    payload = {
        "经营结论": analysis.get("conclusion"),
        "异常清单": [a["message"] for a in analysis.get("anomalies", [])],
        "推广数据": {
            "推广花费": metrics.get("ad_cost"),
            "付费成交额": metrics.get("paid_gmv"),
            "投产比": metrics.get("roi"),
            "盈亏线": ROI_BREAKEVEN,
            "健康线": ROI_HEALTHY,
        },
        "流量结构": metrics.get("traffic_sources"),
        "定价结论": pricing.get("summary"),
        "库存结论": inventory.get("summary"),
        "滞销资金占用": inventory.get("frozen_capital"),
    }

    llm_result = chat_json(
        SYSTEM,
        json.dumps(payload, ensure_ascii=False, indent=2),
        mock=_mock_marketing(metrics, analysis, inventory),
    )

    return {
        "marketing_advice": llm_result,
        "trace": [
            {
                "agent": "marketing",
                "started_at": started,
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }


def _mock_marketing(metrics: dict, analysis: dict, inventory: dict) -> dict:
    roi = metrics.get("roi", 0)
    ad_actions = []

    if roi < ROI_BREAKEVEN:
        ad_actions.append(
            f"投产比 {roi} 已亏损,今天先把推广日限额下调 30%,停掉转化最差的计划"
        )
        ad_actions.append("检查直通车关键词报告,砍掉高花费零成交的词")
    elif roi < ROI_HEALTHY:
        ad_actions.append(f"投产比 {roi} 偏弱,保持预算不加投,优化创意和落地页")
    else:
        ad_actions.append(f"投产比 {roi} 健康,可对表现好的计划小幅加投 10%-20%")

    sources = metrics.get("traffic_sources") or {}
    if sources:
        top_source = max(sources, key=sources.get)
        ad_actions.append(f"当前流量主要来自{top_source},注意渠道过于集中的风险")

    campaigns = []
    counts = inventory.get("counts", {})
    if counts.get("slow_moving"):
        campaigns.append(f"{counts['slow_moving']} 款滞销品做打包清仓,搭配爆款引流")
    if counts.get("stockout_risk"):
        campaigns.append("断货风险款先降低推广权重,避免流量浪费在无货商品上")
    if not campaigns:
        campaigns.append("库存结构健康,按常规节奏推进日常活动")

    if analysis.get("anomalies"):
        budget = "异常未消除前不建议加预算,先把转化和退款问题解决"
    else:
        budget = "各项指标正常,可按当前预算节奏继续投放"

    return {
        "summary": f"当前投产比 {roi},营销侧以{'控损' if roi < ROI_BREAKEVEN else '优化'}为主",
        "ad_actions": ad_actions,
        "campaign_actions": campaigns,
        "budget_note": budget,
    }
