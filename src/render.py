"""把 Agent 运行结果渲染成终端输出与 Markdown 报告。"""

from src.state import AgentState

LINE = "=" * 62


def render_markdown(state: AgentState) -> str:
    parts: list[str] = []
    route = state.get("route", "")

    parts.append(f"# 多 Agent 电商推荐系统 · 运行结果\n")
    parts.append(f"- 路由:`{route}`")
    parts.append(f"- 路由依据:{state.get('route_reason', '')}\n")

    if state.get("recommendations"):
        parts.append(_md_consumer(state))
    if state.get("operator_brief"):
        parts.append(_md_operator(state))

    parts.append(_md_trace(state))
    return "\n".join(parts)


def _md_consumer(state: AgentState) -> str:
    profile = state["user_profile"]
    out = ["\n## 一、买家推荐(C 端)\n", "### 用户画像\n"]
    out.append(f"- 人群:{profile.get('persona', '')}")
    out.append(f"- 风格:{profile.get('style_summary', '')}")
    out.append(f"- 价格敏感度:{profile.get('price_sensitivity', '')}")
    out.append(f"- 生命周期:{profile.get('lifecycle', '')}")
    out.append(f"- 标签:{'、'.join(profile.get('tags', []))}")
    out.append(f"- 风险提示:{profile.get('risk_note', '')}\n")

    out.append("### 推荐商品\n")
    out.append("| 排名 | 商品 | 价格 | 评分 | 综合分 | 推荐理由 |")
    out.append("|---|---|---|---|---|---|")
    for r in state["recommendations"]:
        out.append(
            f"| {r['rank']} | {r['title']} | ¥{r['price']:.0f} | {r['rating']} "
            f"| {r['score']} | {r['reason']} |"
        )

    out.append("\n### 召回得分明细\n")
    out.append("| 商品 | 风格 | 价格带 | 热销 | 协同 |")
    out.append("|---|---|---|---|---|")
    for r in state["recommendations"]:
        c = r["channel_scores"]
        out.append(
            f"| {r['title']} | {c['style']} | {c['price']} | {c['hot']} | {c['cf']} |"
        )
    return "\n".join(out)


def _md_operator(state: AgentState) -> str:
    brief = state["operator_brief"]
    analysis = state.get("data_analysis", {})
    out = ["\n## 二、运营决策简报(B 端)\n"]
    out.append(f"**{brief.get('headline', '')}**\n")
    out.append(f"{brief.get('situation', '')}\n")

    out.append("### 优先动作\n")
    out.append("| 优先级 | 动作 | 负责人 | 理由 |")
    out.append("|---|---|---|---|")
    for a in brief.get("priority_actions", []):
        out.append(
            f"| {a.get('priority', '')} | {a.get('action', '')} "
            f"| {a.get('owner', '')} | {a.get('reason', '')} |"
        )

    out.append("\n### 风险提示\n")
    for risk in brief.get("risks", []):
        out.append(f"- {risk}")

    comparison = analysis.get("comparison", {})
    if comparison:
        out.append(f"\n### 核心指标({analysis.get('date', '')})\n")
        out.append("| 指标 | 当日 | 环比 | 同比上周 |")
        out.append("|---|---|---|---|")
        for f in comparison["fields"].values():
            out.append(
                f"| {f['label']} | {f['value']} | {_pct(f['dod'])} | {_pct(f['wow'])} |"
            )

    anomalies = analysis.get("anomalies", [])
    if anomalies:
        out.append("\n### 异常清单\n")
        for a in anomalies:
            out.append(f"- **[{a['level']}]** {a['message']}")

    out.append("\n### 各 Agent 结论\n")
    for title, block, keys in [
        ("数据分析", analysis, ["conclusion", "key_findings", "root_causes"]),
        ("定价策略", state.get("pricing_advice", {}), ["summary"]),
        (
            "库存预警",
            state.get("inventory_alerts", {}),
            ["summary", "urgent_actions", "weekly_actions", "capital_note"],
        ),
        (
            "营销建议",
            state.get("marketing_advice", {}),
            ["summary", "ad_actions", "campaign_actions", "budget_note"],
        ),
    ]:
        out.append(f"\n**{title}**\n")
        for key in keys:
            value = block.get(key)
            if isinstance(value, list):
                for item in value:
                    out.append(f"- {item}")
            elif value:
                out.append(f"- {value}")

    pricing_actions = state.get("pricing_advice", {}).get("actions", [])
    if pricing_actions:
        out.append("\n### 调价建议明细\n")
        out.append("| 商品 | 现价 | 动作 | 建议价 | 理由 |")
        out.append("|---|---|---|---|---|")
        for a in pricing_actions:
            out.append(
                f"| {a.get('title', a.get('product_id'))} "
                f"| ¥{a.get('current_price', '')} | {a.get('action', '')} "
                f"| ¥{a.get('suggested_price', '')} | {a.get('reason', '')} |"
            )
    return "\n".join(out)


def _md_trace(state: AgentState) -> str:
    out = ["\n## 三、Agent 执行轨迹\n"]
    out.append("| Agent | 耗时(ms) | 备注 |")
    out.append("|---|---|---|")
    for t in state.get("trace", []):
        extra = {
            k: v
            for k, v in t.items()
            if k not in ("agent", "elapsed_ms", "started_at")
        }
        note = "、".join(f"{k}={v}" for k, v in extra.items()) or "—"
        out.append(f"| {t['agent']} | {t.get('elapsed_ms', '')} | {note} |")
    return "\n".join(out)


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.1%}"


def print_terminal(state: AgentState) -> None:
    route = state.get("route", "")
    print(f"\n{LINE}")
    print(f"  路由: {route}  |  依据: {state.get('route_reason', '')}")
    print(LINE)

    if state.get("recommendations"):
        profile = state["user_profile"]
        print(f"\n【用户画像】{profile['user_id']}")
        print(f"  人群    : {profile.get('persona', '')}")
        print(f"  价格敏感: {profile.get('price_sensitivity', '')}")
        print(f"  生命周期: {profile.get('lifecycle', '')}")
        print(f"  标签    : {'、'.join(profile.get('tags', []))}")
        print(f"  风险    : {profile.get('risk_note', '')}")

        print("\n【推荐商品】")
        for r in state["recommendations"]:
            flag = "" if r["size_available"] else " (尺码缺货)"
            print(f"  {r['rank']}. {r['title']}  ¥{r['price']:.0f}  "
                  f"评分{r['rating']}  综合分{r['score']}{flag}")
            print(f"     {r['reason']}")

    if state.get("operator_brief"):
        brief = state["operator_brief"]
        analysis = state.get("data_analysis", {})
        print(f"\n【运营简报】{analysis.get('date', '')}")
        print(f"  {brief.get('headline', '')}")
        print(f"  {brief.get('situation', '')}")

        anomalies = analysis.get("anomalies", [])
        if anomalies:
            print(f"\n【异常清单】共 {len(anomalies)} 项")
            for a in anomalies:
                print(f"  [{a['level']:>6}] {a['message']}")

        print("\n【优先动作】")
        for a in brief.get("priority_actions", []):
            print(f"  {a.get('priority')}. ({a.get('owner')}) {a.get('action')}")
            print(f"     理由: {a.get('reason')}")

        print("\n【风险提示】")
        for risk in brief.get("risks", []):
            print(f"  - {risk}")

    print(f"\n{LINE}")
    print("  Agent 执行轨迹")
    print(LINE)
    for t in state.get("trace", []):
        print(f"  {t['agent']:<16} {t.get('elapsed_ms', 0):>6} ms")
