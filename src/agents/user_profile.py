"""用户画像 Agent:从行为流水反推买家偏好。

统计部分用确定性聚合(可复现),LLM 只负责把数字翻译成可读的画像标签。
"""

import json
import time

from src.llm import chat_json
from src.state import AgentState
from src.tools.data_loader import get_user, get_user_behaviors, index_products
from src.tools.recall import build_user_stats

SYSTEM = """你是电商用户画像分析师。根据用户的真实行为统计,归纳出画像标签。

只返回 JSON:
{
  "persona": "一句话人群概括,如'价格敏感的通勤基础款买家'",
  "style_summary": "偏好风格描述",
  "price_sensitivity": "高|中|低",
  "lifecycle": "新客|活跃老客|沉睡客|高价值客",
  "tags": ["标签1", "标签2", "标签3"],
  "risk_note": "需要注意的风险,如退货率偏高则提醒尺码引导"
}"""


def user_profile_agent(state: AgentState) -> dict:
    started = time.time()
    user_id = state.get("user_id")
    if not user_id:
        raise ValueError("consumer 链路需要 --user-id")

    user = get_user(user_id)
    behaviors = get_user_behaviors(user_id)
    stats = build_user_stats(behaviors, index_products())

    facts = {
        "用户ID": user_id,
        "尺码": user["size"],
        "城市层级": user["city_tier"],
        "注册天数": user["register_days"],
        "风格偏好得分": stats["style_preference"],
        "价格带": f"{stats['price_low']}~{stats['price_high']}元(均价{stats['price_avg']})",
        "行为次数": stats["action_counts"],
        "浏览转下单率": stats["view_to_order_rate"],
        "历史退款率": stats["refund_rate"],
    }

    llm_result = chat_json(
        SYSTEM,
        f"用户行为统计:\n{json.dumps(facts, ensure_ascii=False, indent=2)}",
        mock=_mock_profile(stats, user),
    )

    profile = {
        "user_id": user_id,
        "size": user["size"],
        "city_tier": user["city_tier"],
        "stats": stats,
        **llm_result,
    }
    return {
        "user_profile": profile,
        "trace": [
            {
                "agent": "user_profile",
                "user_id": user_id,
                "behaviors": len(behaviors),
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }


def _mock_profile(stats: dict, user: dict) -> dict:
    top_style = stats["top_style"] or "未知"
    avg = stats["price_avg"]
    sensitivity = "高" if avg < 120 else ("中" if avg < 200 else "低")
    orders = stats["action_counts"].get("order", 0)

    if orders == 0:
        lifecycle = "新客"
    elif orders >= 5:
        lifecycle = "高价值客"
    elif user["register_days"] > 365:
        lifecycle = "活跃老客"
    else:
        lifecycle = "新客"

    risk = (
        f"历史退款率 {stats['refund_rate']:.1%},推荐时需强化尺码引导"
        if stats["refund_rate"] > 0.3
        else "退款表现正常"
    )
    return {
        "persona": f"偏好{top_style}版型、客单价约{avg}元的{lifecycle}",
        "style_summary": f"行为集中在{top_style}款式",
        "price_sensitivity": sensitivity,
        "lifecycle": lifecycle,
        "tags": [top_style, f"{sensitivity}价格敏感", lifecycle],
        "risk_note": risk,
    }
