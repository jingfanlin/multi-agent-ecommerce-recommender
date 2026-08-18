"""意图路由 Agent:决定走 C 端推荐链路还是 B 端运营链路。

显式指定 mode 时直接放行,只有自然语言 query 才消耗一次 LLM 调用。
"""

import time

from src.llm import chat_json
from src.state import AgentState

CONSUMER_HINTS = ["推荐", "买", "穿", "适合我", "有什么", "款式", "搭配", "尺码"]
OPERATOR_HINTS = [
    "店铺", "经营", "数据", "转化", "退款", "投产", "roi", "库存",
    "补货", "定价", "调价", "推广", "亏", "销量", "问题", "分析",
]

SYSTEM = """你是电商智能体系统的意图路由器。判断用户请求属于哪一类:
- consumer: 买家视角,想要商品推荐、选购建议
- operator: 店主视角,想了解店铺经营状况、数据分析、定价库存推广决策
- both: 两者都涉及

只返回 JSON: {"route": "consumer|operator|both", "reason": "一句话理由"}"""


def route_agent(state: AgentState) -> dict:
    started = time.time()
    mode = state.get("mode", "auto")

    if mode in ("consumer", "operator", "both"):
        return _result(mode, f"用户通过 --mode 显式指定为 {mode}", started)

    query = (state.get("query") or "").strip()
    if not query:
        return _result("operator", "未提供 query,默认走运营决策链路", started)

    lowered = query.lower()
    consumer_hit = sum(1 for k in CONSUMER_HINTS if k in lowered)
    operator_hit = sum(1 for k in OPERATOR_HINTS if k in lowered)

    if consumer_hit and not operator_hit:
        return _result("consumer", f"命中买家意图关键词 {consumer_hit} 个", started)
    if operator_hit and not consumer_hit:
        return _result("operator", f"命中运营意图关键词 {operator_hit} 个", started)

    # 关键词无法区分时才交给 LLM
    result = chat_json(
        SYSTEM,
        f"用户请求:{query}",
        mock={"route": "both", "reason": "关键词无法区分,mock 模式下默认双链路"},
    )
    route = result.get("route", "both")
    if route not in ("consumer", "operator", "both"):
        route = "both"
    return _result(route, result.get("reason", ""), started)


def _result(route: str, reason: str, started: float) -> dict:
    return {
        "route": route,
        "route_reason": reason,
        "trace": [
            {
                "agent": "router",
                "route": route,
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }
