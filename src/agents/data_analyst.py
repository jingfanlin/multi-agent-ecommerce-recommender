"""数据分析 Agent:同环比计算 + 阈值异常识别 + LLM 归因。

指标与异常判定是确定性的,LLM 只负责解释"为什么会这样"。
"""

import json
import time

from src.llm import chat_json
from src.state import AgentState
from src.tools.data_loader import get_metrics_by_date
from src.tools.metrics import compare_metrics, detect_shop_anomalies

SYSTEM = """你是电商店铺的数据分析师,服务对象是淘宝女装店主。

根据给定的指标同环比和已识别的异常,分析原因并给出判断。要求:
- 先说结论,再说原因
- 语言直白,店主能看懂,不堆术语
- 原因要基于给出的数据,不要编造没有的信息

只返回 JSON:
{
  "conclusion": "一句话结论",
  "key_findings": ["发现1", "发现2"],
  "root_causes": ["原因推测1", "原因推测2"],
  "watch_next": ["接下来重点盯的指标1", "指标2"]
}"""


def data_analyst_agent(state: AgentState) -> dict:
    started = time.time()
    target, history = get_metrics_by_date(state.get("target_date"))
    comparison = compare_metrics(target, history)
    anomalies = detect_shop_anomalies(target, comparison)

    payload = {
        "日期": target["date"],
        "核心指标": {
            f["label"]: {
                "当日": f["value"],
                "环比": _fmt_pct(f["dod"]),
                "同比上周": _fmt_pct(f["wow"]),
            }
            for f in comparison["fields"].values()
        },
        "已识别异常": [a["message"] for a in anomalies],
        "流量结构": target["traffic_sources"],
    }

    llm_result = chat_json(
        SYSTEM,
        json.dumps(payload, ensure_ascii=False, indent=2),
        mock=_mock_analysis(target, comparison, anomalies),
    )

    return {
        "data_analysis": {
            "date": target["date"],
            "metrics": target,
            "comparison": comparison,
            "anomalies": anomalies,
            **llm_result,
        },
        "trace": [
            {
                "agent": "data_analyst",
                "date": target["date"],
                "anomalies": len(anomalies),
                "started_at": started,
                "elapsed_ms": int((time.time() - started) * 1000),
            }
        ],
    }


def _fmt_pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.1%}"


def _mock_analysis(target: dict, comparison: dict, anomalies: list[dict]) -> dict:
    fields = comparison["fields"]
    high = [a for a in anomalies if a["level"] == "high"]

    if high:
        conclusion = f"{target['date']} 经营存在 {len(high)} 项高风险异常,需当天处理"
    elif anomalies:
        conclusion = f"{target['date']} 整体平稳,但有 {len(anomalies)} 项指标需要关注"
    else:
        conclusion = f"{target['date']} 各项指标均在正常区间"

    findings = [a["message"] for a in anomalies[:3]]
    if not findings:
        findings = [
            f"成交额 {target['gmv']} 元,环比 {_fmt_pct(fields['gmv']['dod'])}",
            f"投产比 {target['roi']},处于健康区间",
        ]

    causes = []
    ad_dod = fields["ad_cost"]["dod"]
    conv_dod = fields["conversion_rate"]["dod"]
    if ad_dod is not None and ad_dod > 0.3:
        causes.append("推广预算明显加投,但拉来的流量精准度可能下降")
    if conv_dod is not None and conv_dod < -0.15:
        causes.append("转化率下滑,可能是流量结构变化或商品页承接力不足")
    if target["refund_rate"] > 0.3:
        causes.append("退款率偏高,牛仔裤尺码问题是该类目退货主因")
    if not causes:
        causes.append("各项指标波动在正常范围内,无明显异常驱动因素")

    return {
        "conclusion": conclusion,
        "key_findings": findings,
        "root_causes": causes,
        "watch_next": ["支付转化率", "投产比", "退款率"],
    }
