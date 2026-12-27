# Personal Agent 主动推荐选稿

2026 年 12 月 28 日起生效。保留 RSI 主线，每期从一个真实决策开始。比如用户刚刚放弃搜索，应该马上提醒、暂缓，还是等新证据再行动？把系统能看见的信号、采用的策略、漏判或误判的代价和下一轮试验分开写清楚。

## 先召回，再比较

每天先看七天和四周的阅读分布，再检查全部动态入口。七个领域各 20 个重点源。新增的主动推荐与用户发现用 `proactive` 表示。其他六个领域继续追踪，周重点只影响质量接近的选择。

```bash
python3 balance.py --date YYYY-MM-DD
python3 poll_sources.py --date YYYY-MM-DD
```

每月首次轮询加 `--audit-all`。轮询还会生成 `research/recall/日期-rsi.json`，按七组关键词列出机器命中、具体检索词和来源。标题未命中时也要补查。逐组做公开检索，回原文确认，留意不同项目对一次曝光、可发送时刻和错失机会的定义。不要把同一论文的预印本、会议版、新闻和博客重复算成多个发现。

| 检索族 | 具体检索词 |
| --- | --- |
| initiative · 主动助手何时开口 | "proactive agent" OR "proactive assistant" OR "ambient agent" OR "always-on assistant" / "always-on assistant" "speak up" evaluation |
| timing · 通知时机与打扰成本 | "notification timing" OR "receptivity" OR "interruption cost" OR "when not to notify" / "when not to notify" OR "interruption cost" push experiment |
| discovery · 用户意图与轨迹挖掘 | "intent discovery" OR "intent mining" OR "user modeling" OR "user modelling" / "user modeling" OR "behavior mining" "agent swarm" implicit intent |
| policy · 推送策略与探索 | "push recommendation" OR "contextual bandit for notification" OR "contextual bandit notification" OR "send-time optimization" / "send-time optimization" OR "push recommendation" bandit notifications |
| evaluation · 离线评价与代理指标 | "offline evaluation misleading" OR "off-policy evaluation" OR "off policy evaluation" OR "counterfactual evaluation" / "off-policy evaluation" recommendation OR "label leakage" proxy reward alignment |
| intervention · 漏推与误推 | "missed intervention" OR "false intervention" OR "over-proactivity" OR "overproactivity" / "missed intervention" OR "false intervention" OR "over-proactivity" evaluation |
| production · 工业实测与复盘 | proactive recommendation system production A/B test postmortem / "push notifications" production experiment holdout opt-out engineering blog |

还要查 arXiv 的 cs.IR、cs.HC、cs.AI、cs.CL、cs.MA、cs.SE 和 cs.LG，检索 intent mining、trajectory mining、user modeling、notification receptivity、contextual bandit for notification、遗漏干预、误推和标签泄漏。另查 ACM Transactions on Recommender Systems、User Modeling and User-Adapted Interaction 各自最新 100 条题录，以及 Courier、eBay、Instacart 和 Booking.com。会议入口在 Crossref 查询近一年 ACM 题录，每会最多返回 1,000 项，再按会名核对。若达到上限、空结果或访问受限，按主题补查会议程序、作者原文和期刊新作。工业材料优先产品团队、通知平台及工程博客。留意控制组是否真的不发、标签成熟窗口和同期策略变化。

## 比较记录

在 `research/reviews/日期-rsi.json` 中保留原有 poll_sha256、source_reviews 和 candidates。再写 searches 数组，每组一条，填 family、query 和 result，记录实际检索式及结果或失败原因。没有可核实日期的线索写进 source_reviews 或 searches，不算已比较候选。

每条候选要有 title、url、首发 date、source_type、reviewed_at、decision、evidence_level、reason，保留 discovered_via。来源类型限论文、工程博客、产品复盘、观点。shortlist 必须核过原文、摘要或访谈文字稿，工业一手必须是 full_text。候选通常至少 30 条，确实不足写 shortfall_reason。优先近 14 天，最多 30 天。旧文被重新引用或复现时，选本次新材料，原作只作有链接的背景。

## 什么可以入选

- 一期最多 10 条，至少 4 条的原始研究或实践直接涉及下表中的项目决策。可迁移材料最多 4 条。无关背景不可入选，其他非维护背景与可迁移共用四个名额。
- 系统维护上限 2 条，单列为背景。写清该规则、技能或记忆的改动具体如何改变下一轮推送。单纯能自改、改提示词、清理规则或整理记忆不算直接证据。
- 至少 2 条有一手材料的工业复盘。工业来源可同时计入直接或可迁移。优先随机对照和长期结果。用户群差异、前后对比、供应商案例不可写成线上 A/B。论文按实际条数向下取整，最多 40%。同一来源最多 3 条。过去七天同一文章与同一事件跳过。同题续报只选有新增证据的原稿。
- 先扩大检索。仍不足 4 条直接材料时，在比较记录的 direct_gap 填具体原因，去掉所有维护类稿件，缩短期刊。末行自动输出“今日直接相关不足，原因是候选池缺口在…”及各类计数。若工业一手不到两条或没有可发布组合，保留旧期并说明缺口，不能用旧日期或模拟数据补发。

| tasks 编号 | 用原文检验的项目问题 |
| --- | --- |
| 1 发现用户问题 | 没说出口的需求、反复操作、卡点与放弃点如何识别？ |
| 2 评价推送策略 | 何时发或不发、频率、强度、渠道与呈现方式如何选择？ |
| 3 挖掘未发现的买点 | 从行为序列、意图和多智能体分析中发现哪些新机会，怎样验证增量？ |
| 4 查漏推与误推 | 没发的机会怎么评，已发的打扰如何审计，怎样防止标签泄漏？ |

## 每条编辑字段

保留 title、url、date、source、source_id、headline、kind、domain、score、event_id、reviewed_at。标题写清问题，原题与链接可追溯。另按下表录入，不得省略必填字段。可参考[六条试跑样本](../research/pilots/2026-12-27-personal-agent.json)，写入 editorial 时 date 用原文首发日，reviewed_at 用当天实际阅读日期。

| 字段 | 写法 |
| --- | --- |
| relevance | 直接相关、可迁移、背景，三选一。直接相关填 domain 为 proactive，并用 direct_basis 写原文中实际研究的项目决策。其他稿按原六领域归类。 |
| tasks | 依相关性从高到低填不重复的数字数组，如 [4, 2]。 |
| summary | 一句话写清对照、结果和关键数字，没结果数字写“无量化证据”。日期、模型编号和样本量不能冒充效果。 |
| why_read | 一句具体项目动作，写出要改的数据、策略或验证步骤，明确这是编辑建议。 |
| risk | 反例、适用边界或作者承认的局限。 |
| evidence_type | 线上 A/B、离线实验、模拟、案例复盘、观点，按最能支撑该结论的一项填写。 |
| source_type | 论文、工程博客、产品复盘、观点。论文必须为 paper，行业文章复述论文不计工业一手。 |
| industry_firsthand | 布尔值。团队原始报告、参与者直接披露或可核对的客户实测可填 true，记录原始对照和局限。 |
| maintenance | 布尔值。系统自我维护填 true、relevance 为背景，并在 push_step 指明推送策略迭代环节。 |
| topic_id | 细分问题的稳定 ID，不能用日期规避重复。与上期同题必须填 new_evidence，具体写新对照、样本或结论。 |

生成期刊时名称采用“RSI 十条｜本期问题”，少选时按实际条数命名。检查导读、摘要、动作、风险和自检。下游读取 [latest.json](https://syq777.github.io/rsi-research-feed/latest.json)，先核对日期，再筛 items 中的 relevance 与 tasks。finding、action、task_names 分别提供发现、项目动作和有序中文环节名。self_check 是本期计数与缺口。网页和 RSS 也保留这些结论。生效前的历史期刊沿用原字段。
