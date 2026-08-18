"""LangGraph 编排。

    router ──┬─→ user_profile → product_match → copywriter ──┐
             │                                               │
             └─→ ┌ data_analyst ┐                            │
                 ├ pricing      ├→ marketing → synthesizer ──┴→ END
                 └ inventory    ┘

C 端三个 Agent 串行(后者依赖前者输出);
B 端 data_analyst / pricing / inventory 三路并行,再汇入 marketing。
"""

from langgraph.graph import END, StateGraph

from src.agents.copywriter import copywriter_agent
from src.agents.data_analyst import data_analyst_agent
from src.agents.inventory import inventory_agent
from src.agents.marketing import marketing_agent
from src.agents.pricing import pricing_agent
from src.agents.product_match import product_match_agent
from src.agents.router import route_agent
from src.agents.synthesizer import synthesizer_agent
from src.agents.user_profile import user_profile_agent
from src.state import AgentState

OPERATOR_PARALLEL = ["data_analyst", "pricing", "inventory"]


def _dispatch(state: AgentState) -> list[str]:
    """路由分发。返回节点列表,LangGraph 会并行启动其中所有节点。"""
    route = state.get("route", "operator")
    targets: list[str] = []
    if route in ("consumer", "both"):
        targets.append("user_profile")
    if route in ("operator", "both"):
        targets.extend(OPERATOR_PARALLEL)
    return targets


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("router", route_agent)
    graph.add_node("user_profile", user_profile_agent)
    graph.add_node("product_match", product_match_agent)
    graph.add_node("copywriter", copywriter_agent)
    graph.add_node("data_analyst", data_analyst_agent)
    graph.add_node("pricing", pricing_agent)
    graph.add_node("inventory", inventory_agent)
    graph.add_node("marketing", marketing_agent)
    graph.add_node("synthesizer", synthesizer_agent)

    graph.set_entry_point("router")
    graph.add_conditional_edges(
        "router",
        _dispatch,
        ["user_profile", *OPERATOR_PARALLEL],
    )

    # C 端串行链路
    graph.add_edge("user_profile", "product_match")
    graph.add_edge("product_match", "copywriter")
    graph.add_edge("copywriter", END)

    # B 端三路并行后汇入 marketing —— 三条边指向同一节点即形成 fan-in,
    # marketing 会等三路全部完成后才执行一次
    for node in OPERATOR_PARALLEL:
        graph.add_edge(node, "marketing")
    graph.add_edge("marketing", "synthesizer")
    graph.add_edge("synthesizer", END)

    return graph.compile()


def export_mermaid() -> str:
    return build_graph().get_graph().draw_mermaid()
