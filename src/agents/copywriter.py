"""推荐文案 Agent:为每个候选商品生成个性化推荐理由。"""

import json
import time

from src.llm import chat_json
from src.state import AgentState

SYSTEM = """你是淘宝女装店铺的推荐文案写手。为每个商品写一句面向该买家的推荐理由。

要求:
- 每条不超过 40 字,口语化,像店主在跟熟客说话
- 必须结合该买家的画像(风格偏好、价格敏感度、尺码)
- 不夸大、不堆砌形容词,说清楚"为什么适合你"
- 如果商品退款率偏高,理由里带一句尺码提醒

只返回 JSON: {"copies": [{"product_id": "P001", "reason": "推荐理由"}]}"""


def copywriter_agent(state: AgentState) -> dict:
    started = time.time()
    profile = state["user_profile"]
    matched = state["matched_products"]

    payload = {
        "买家画像": {
            "人群": profile.get("persona"),
            "偏好风格": profile.get("style_summary"),
            "价格敏感度": profile.get("price_sensitivity"),
            "尺码": profile["size"],
            "标签": profile.get("tags"),
        },
        "候选商品": [
            {
                "product_id": p["product_id"],
                "标题": p["title"],
                "风格": p["style"],
                "价格": p["price"],
                "评分": p["rating"],
                "退款率": p["refund_rate"],
                "尺码有货": p["size_available"],
            }
            for p in matched
        ],
    }

    result = chat_json(
        SYSTEM,
        json.dumps(payload, ensure_ascii=False, indent=2),
        mock={"copies": [_mock_copy(p, profile) for p in matched]},
    )

    reasons = {c.get("product_id"): c.get("reason", "") for c in result.get("copies", [])}
    recommendations = []
    for rank, product in enumerate(matched, start=1):
        recommendations.append(
            {
                **product,
                "rank": rank,
                "reason": reasons.get(product["product_id"])
                or _mock_copy(product, profile)["reason"],
            }
        )

    return {
        "recommendations": recommendations,
        "trace": [
            {
                "agent": "copywriter",
                "generated": len(recommendations),
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }


def _mock_copy(product: dict, profile: dict) -> dict:
    parts = [f"{product['style']}版型贴合你的日常偏好"]
    if product["rating"] >= 4.5:
        parts.append(f"评分{product['rating']}")
    if product["refund_rate"] > 0.3:
        parts.append("这款偏修身,建议拍大一码")
    elif not product["size_available"]:
        parts.append(f"你的{profile['size']}码暂缺,可看相近尺码")
    return {
        "product_id": product["product_id"],
        "reason": ",".join(parts) + "。",
    }
