"""商品匹配 Agent:纯确定性的多路召回 + 加权排序,不调用 LLM。

排序结果可复现,是推荐链路里最需要稳定的一环。
"""

import time

from config import RECOMMEND_TOP_N, SIZE_UNAVAILABLE_PENALTY
from src.state import AgentState
from src.tools.data_loader import load_products
from src.tools.recall import rank_products


def product_match_agent(state: AgentState) -> dict:
    started = time.time()
    profile = state["user_profile"]
    products = load_products()

    # 多取一批再按尺码重排,避免降权后候选不足
    pool = rank_products(profile["stats"], products, top_n=RECOMMEND_TOP_N * 3)

    # 尺码缺货只降权不剔除:买家可能接受相近尺码或等补货
    user_size = profile["size"]
    for item in pool:
        item["size_available"] = user_size in item["sizes"]
        if not item["size_available"]:
            item["score"] = round(item["score"] * (1 - SIZE_UNAVAILABLE_PENALTY), 4)

    pool.sort(key=lambda r: -r["score"])
    matched = pool[:RECOMMEND_TOP_N]

    return {
        "matched_products": matched,
        "trace": [
            {
                "agent": "product_match",
                "candidates": len(products),
                "pool": len(pool),
                "returned": len(matched),
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }
