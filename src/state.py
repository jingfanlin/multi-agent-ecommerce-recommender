"""多 Agent 共享状态。

每个 Agent 只写自己负责的 key,便于溯源与单独调试。
"""

import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict, total=False):
    # ---- 输入 ----
    mode: str  # consumer / operator / both / auto
    query: str
    user_id: str
    target_date: str

    # ---- 路由 ----
    route: str  # consumer / operator / both
    route_reason: str

    # ---- C 端链路 ----
    user_profile: dict[str, Any]
    matched_products: list[dict[str, Any]]
    recommendations: list[dict[str, Any]]

    # ---- B 端链路(四个 Agent 并行写入,互不冲突)----
    data_analysis: dict[str, Any]
    pricing_advice: dict[str, Any]
    inventory_alerts: dict[str, Any]
    marketing_advice: dict[str, Any]

    # ---- 汇总 ----
    operator_brief: dict[str, Any]

    # 并行分支各自 append,用 operator.add 归并而非互相覆盖
    trace: Annotated[list[dict[str, Any]], operator.add]
