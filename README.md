# 多 Agent 电商推荐系统

## 1. 项目简介

本项目是一个基于 **LangGraph + Python + DeepSeek API** 构建的多智能体电商推荐系统。

系统用 9 个分工明确的 Agent 协作,同时覆盖两条业务链路:

- **C 端(买家)**:分析用户行为 → 生成画像 → 多路召回匹配商品 → 生成个性化推荐文案
- **B 端(店主)**:分析经营数据 → 定价策略 / 库存预警 / 营销建议 → 汇总成运营决策简报

项目重点展示 **多智能体编排、条件路由、并行执行与结果汇聚** 的工程实现,而非单次 LLM 调用。

---

## 2. 项目背景

这是我在完成「n8n 淘宝店铺运营日报自动化系统」之后的进阶项目。

上一个项目解决的是"把固定流程自动化"——数据 → 计算 → AI 总结 → 推送,是一条**线性工作流**,只调用一次 LLM。

但真实的电商经营决策不是线性的:

- 看店铺问题时,数据分析、定价、库存、营销是**并行**的四个视角,彼此独立又需要最后汇总
- 买家推荐和店主决策是**两套完全不同的逻辑**,需要先判断意图再分流
- 不同环节对"稳定性"的要求不同:指标计算必须每次都一样,而推荐文案可以有创造性

因此本项目改用多 Agent 架构,让每个 Agent 只负责自己擅长的一件事,再通过图编排组织协作关系。

---

## 3. 核心设计:确定性计算与 LLM 生成分离

这是本项目最重要的设计决策。

| 层次 | 由谁负责 | 为什么 |
|---|---|---|
| 指标计算(同环比、售罄天数、毛利率) | **纯 Python** | 必须可复现、可单测,不能每次跑出不同结果 |
| 异常判定(ROI 跌破盈亏线、退款率超红线) | **纯 Python** | 业务阈值是明确规则,不需要也不应该让 LLM 猜 |
| 商品召回与排序 | **纯 Python** | 排序结果需要稳定,且能解释每一路的得分来源 |
| 原因分析、策略建议、推荐文案 | **DeepSeek** | 这些需要语言理解和归纳,是 LLM 真正擅长的部分 |

好处很直接:**数字永远是对的,LLM 只在它可靠的地方发挥作用**。异常判定不会因为模型波动而漏报,推荐排序也不会每次刷新都变。

---

## 4. 技术栈

| 模块 | 技术 / 工具 |
|---|---|
| 多 Agent 编排 | LangGraph (StateGraph) |
| 状态管理 | TypedDict + Annotated Reducer |
| LLM 调用 | DeepSeek API (OpenAI 兼容接口) |
| 数据处理 | Python 标准库 |
| 测试 | pytest |
| 配置管理 | python-dotenv |
| 数据格式 | JSON |

---

## 5. Agent 架构

```mermaid
graph TD;
	__start__([__start__]);
	router(router 意图路由);
	user_profile(user_profile 用户画像);
	product_match(product_match 商品匹配);
	copywriter(copywriter 推荐文案);
	data_analyst(data_analyst 数据分析);
	pricing(pricing 定价策略);
	inventory(inventory 库存预警);
	marketing(marketing 营销建议);
	synthesizer(synthesizer 决策汇总);
	__end__([__end__]);
	__start__ --> router;
	router -.C端.-> user_profile;
	router -.B端.-> data_analyst;
	router -.B端.-> pricing;
	router -.B端.-> inventory;
	user_profile --> product_match;
	product_match --> copywriter;
	copywriter --> __end__;
	data_analyst --> marketing;
	pricing --> marketing;
	inventory --> marketing;
	marketing --> synthesizer;
	synthesizer --> __end__;
```

### 编排要点

**C 端三个 Agent 串行**:画像 → 匹配 → 文案,后一个依赖前一个的输出,必须按顺序执行。

**B 端三个 Agent 并行**:数据分析、定价、库存互不依赖,同时启动;三条边都指向 `marketing` 形成 fan-in,LangGraph 会等三路全部完成后才执行一次 marketing。

实测并行效果:

```text
data_analyst   start_offset=  0.01s  elapsed= 5.80s
inventory      start_offset=  0.01s  elapsed= 5.80s
pricing        start_offset=  0.01s  elapsed= 7.21s

三路耗时之和 : 18.82s
三路墙钟跨度 :  7.21s      <-- 并行生效,节省约 61% 时间
```

**并行写入冲突处理**:三个 Agent 同时向 `trace` 追加执行记录,State 中用 `Annotated[list, operator.add]` 声明归并方式,避免互相覆盖。

---

## 6. 各 Agent 职责

| Agent | 输入 | 处理方式 | 输出 |
|---|---|---|---|
| **Router** 意图路由 | 用户 query / mode | 关键词规则优先,无法区分时才调 LLM | `consumer` / `operator` / `both` |
| **UserProfile** 用户画像 | 用户行为流水 | 确定性统计聚合 + LLM 归纳标签 | 偏好风格、价格带、生命周期、风险提示 |
| **ProductMatch** 商品匹配 | 画像 + 商品库 | 纯 Python,四路召回加权融合 | Top-5 商品 + 各路得分明细 |
| **Copywriter** 推荐文案 | 画像 + Top-N | LLM 生成 | 每个商品的个性化推荐理由 |
| **DataAnalyst** 数据分析 | 日度经营指标 | 同环比 + 阈值判定(Python)+ 归因(LLM) | 指标快照、异常清单、原因分析 |
| **Pricing** 定价策略 | 商品库 | 毛利/售罄率/价格分位(Python)+ 建议(LLM) | 提价/降价/维持 + 建议价格 |
| **Inventory** 库存预警 | 商品库 | 售罄天数预测(Python)+ 处置建议(LLM) | 补货/清仓清单、资金占用提醒 |
| **Marketing** 营销建议 | 上游三路结果 | LLM 综合 | 推广调整、活动策划、预算建议 |
| **Synthesizer** 决策汇总 | B 端全部结果 | LLM 整合取舍 | 面向店主的优先动作清单 |

---

## 7. 推荐算法:四路召回加权融合

`ProductMatch` 不调用 LLM,用四路独立召回再加权融合:

| 召回路 | 逻辑 | 权重 |
|---|---|---|
| 风格偏好 | 从行为流水加权统计用户风格倾向(浏览 1 分、加购 3 分、下单 5 分、退款 -4 分) | 0.35 |
| 价格带匹配 | 落在用户历史价格带内满分,越偏离衰减越多 | 0.25 |
| 热销度 | 销量 × 评分 × (1 - 退款率),高退款爆款不无脑推 | 0.20 |
| 协同过滤 | 基于商品共现:买过同款的人还买了什么 | 0.20 |

此外还有一条业务规则:**用户尺码缺货的商品降权 25% 但不剔除**——买家可能接受相近尺码或愿意等补货,直接过滤反而损失机会。

每个推荐结果都会输出四路的原始得分,便于排查"为什么推了这个"。

---

## 8. 运行方式

### 安装

```bash
pip install -r requirements.txt
```

### 生成模拟数据

```bash
python data/generate_mock_data.py
```

### 运行

```bash
python main.py --mode consumer --user-id U001
```

```bash
python main.py --mode operator --date 2026-08-19
```

```bash
python main.py --mode auto --query "帮我看看今天店铺哪里有问题"
```

```bash
python main.py --mode both
```

### 其他参数

| 参数 | 说明 |
|---|---|
| `--mode` | `consumer` / `operator` / `both` / `auto`,auto 时由 Router 判断 |
| `--user-id` | 买家 ID,C 端链路需要,默认 U001 |
| `--date` | 目标日期 YYYY-MM-DD,默认取最近一天 |
| `--query` | 自然语言请求,配合 `--mode auto` |
| `--no-save` | 不写出结果文件 |
| `--export-graph` | 打印 Mermaid 图结构后退出 |

### 测试

```bash
pytest tests/ -v
```

---

## 8.5 运行效果

### 买家推荐链路

用户画像由行为流水反推,商品排序由 Python 完成,推荐理由由 DeepSeek 生成:

![买家推荐链路运行结果](docs/screenshots/consumer.png)

### 店主决策链路

四项经营异常全部被阈值判定识别,Synthesizer 汇总成带优先级和负责人的动作清单。
注意执行轨迹里 `data_analyst` / `inventory` / `pricing` 三路是并行执行的:

![店主决策链路运行结果](docs/screenshots/operator.png)

### 单元测试

确定性计算层的 28 项测试:

![单元测试结果](docs/screenshots/tests.png)

> 截图由 `docs/make_screenshots.py` 从真实运行输出渲染生成(需额外安装 Pillow),不是手工拼接。

---

## 9. Mock 降级机制

**未配置 DeepSeek API Key 时,整条链路仍可完整跑通。**

每个调用 LLM 的 Agent 都提供了兜底实现:用规则生成合理的中文结论,替代 LLM 输出。这样:

- 演示时不会因为 API Key、网络或额度问题卡住
- 调试编排逻辑时不必每次消耗 token
- 别人 clone 项目后可以零配置直接运行

LLM 调用失败(超时、限流、返回非法 JSON)时也会自动降级到兜底结果,不会让整条链路崩溃。

运行时会提示当前模式:

```text
[提示] 未检测到 DEEPSEEK_API_KEY,以 mock 模式运行(流程完整,文案为兜底内容)
```

---

## 10. 模拟数据说明

数据由 `data/generate_mock_data.py` 用固定随机种子生成,保证每次结果一致、可复现。

| 文件 | 内容 |
|---|---|
| `products.json` | 40 款商品:SKU、风格、价格、成本、库存、近 30 天销量、退款率、评分 |
| `users.json` | 30 个买家:尺码、城市层级、注册天数 |
| `behaviors.json` | 约 900 条行为流水:浏览 / 加购 / 下单 / 退款 |
| `daily_metrics.json` | 近 30 天店铺日度经营指标 |

### 建模依据

数据不是随机数,而是按女装牛仔裤类目的真实经营特征建模:

- **退货率按版型分层**:紧身款基线 36%,阔腿款 20%——版型越贴身,尺码纠纷越多
- **销量长尾分布**:前 4 款是爆款(280-620 件),后 26 款接近滞销(0-45 件)
- **滞销款压高库存**:近 30 天销量低于 20 件的商品,库存反而在 150-900 件区间
- **成本率 30%-45%**:符合该类目的常见毛利结构
- **行为漏斗**:浏览 → 加购约 15%(价格落在偏好带内时提升到 28%)→ 下单 30%
- **ROI 反向推导**:先抽当日投产比再反推推广花费,避免两者独立生成导致数值失真
- **周末流量加成 25%**

最近一天注入了一组可被识别的经营异常(推广加投但转化下滑),用于演示异常检测:

```text
[  high] 投产比 1.15 已跌破盈亏线 2.0,推广处于亏损投放
[  high] 退款率 37.9% 超过红线 30%
[  high] 支付转化率 1.72% 低于下限 2%
[  high] 推广花费环比 +35.2% 但转化率环比 -40.7%,加投未带来转化,存在无效流量
```

---

## 11. 业务阈值

所有判定阈值集中在 `config.py`,便于按不同店铺情况调整:

| 阈值 | 默认值 | 含义 |
|---|---|---|
| `ROI_BREAKEVEN` | 2.0 | 投产比盈亏线,低于此值推广亏损 |
| `ROI_HEALTHY` | 3.0 | 投产比健康线 |
| `REFUND_RATE_ALERT` | 30% | 退款率红线 |
| `CONVERSION_RATE_ALERT` | 2% | 支付转化率下限 |
| `GROSS_MARGIN_FLOOR` | 35% | 毛利率下限 |
| `STOCKOUT_DAYS_ALERT` | 7 天 | 售罄天数低于此值触发补货 |
| `OVERSTOCK_DAYS_ALERT` | 90 天 | 售罄天数高于此值判定积压 |

---

## 12. 项目文件说明

```text
multi-agent-ecommerce-recommender/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── main.py                      # CLI 入口
├── config.py                    # 配置与业务阈值
├── src/
│   ├── state.py                 # 共享 State 定义
│   ├── graph.py                 # LangGraph 编排
│   ├── llm.py                   # DeepSeek 封装 + mock 降级
│   ├── render.py                # 终端输出与 Markdown 渲染
│   ├── agents/                  # 9 个 Agent
│   │   ├── router.py
│   │   ├── user_profile.py
│   │   ├── product_match.py
│   │   ├── copywriter.py
│   │   ├── data_analyst.py
│   │   ├── pricing.py
│   │   ├── inventory.py
│   │   ├── marketing.py
│   │   └── synthesizer.py
│   └── tools/                   # 确定性计算层
│       ├── data_loader.py
│       ├── metrics.py
│       └── recall.py
├── data/
│   ├── generate_mock_data.py
│   └── *.json                   # 生成的模拟数据
├── docs/
│   ├── index.html               # 项目展示页(可直接用于 GitHub Pages)
│   ├── make_screenshots.py      # 从真实运行输出渲染截图(开发辅助)
│   └── screenshots/*.png        # README 中的运行效果图
├── outputs/                     # 运行结果(JSON + Markdown)
└── tests/
    └── test_metrics.py          # 28 项单元测试
```

`docs/index.html` 是一个自包含的静态展示页,汇总了架构图、并行实测数据和真实运行结果,不依赖任何外部资源。在仓库设置里把 GitHub Pages 指向 `/docs` 即可发布。

---

## 13. 安全说明

`.env` 已加入 `.gitignore`,不会提交到仓库。

`.env.example` 中使用占位符:

```text
YOUR_DEEPSEEK_API_KEY
```

代码中的 `LLM_ENABLED` 会把该占位符视同未配置,自动进入 mock 模式,避免误把占位符当成真实 Key 去调用。

注意:真实 API Key 不应上传到 GitHub,也不应公开发送给他人。

---

## 14. 业务价值

- **对店主**:把分散在四个视角的经营分析(数据、定价、库存、营销)汇总成一份带优先级和负责人的动作清单,直接可执行
- **对买家**:基于真实行为而非标签的推荐,每条推荐都有可解释的理由和得分来源
- **对工程**:确定性计算与 LLM 分离的架构,让关键数值可测试、可复现,同时保留 LLM 的表达能力

---

## 15. 可扩展方向

- 接入真实电商平台数据源,替换模拟数据层
- 增加向量检索召回路(商品图文 embedding)
- 引入 Agent 间的多轮协商(如定价 Agent 与营销 Agent 就促销力度反复议价)
- 增加 Human-in-the-loop:高风险动作(大幅调价、清仓)需人工确认后执行
- 用 LangGraph Checkpointer 持久化状态,支持中断续跑
- 封装成 HTTP 服务,由 n8n 等工作流平台调用
- 增加 A/B 实验框架,验证推荐策略的实际转化提升

---

## 16. 项目关键词

```text
LangGraph
多智能体 / Multi-Agent
StateGraph
并行编排
条件路由
DeepSeek
电商推荐系统
多路召回
用户画像
经营异常检测
定价策略
库存预警
确定性计算与 LLM 分离
```
