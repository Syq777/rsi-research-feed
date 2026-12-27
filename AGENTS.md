# 维护这个研究仓库


每日定时运行的交付物是当日期刊与 RSS。启动和续接时先读 research/runs/日期-rsi.json，恢复其阶段与下一步；历史对话里已完成的排版请求不是本次选稿目标。用户确实提出新要求时遵从新要求，同时保留未完成的选稿进度。每完成轮询、比较、成稿、发布阶段更新该记录。只有 check_daily.py --date 日期 --live --site-url 实际站点地址 验证当日期刊、首页和 RSS 一致，并且对应 Pages 部署成功，才能报告日更完成。若素材不足或执行未完成，记录原因并明确通知；不能用普通网页构建成功代替新一期。

使用 github-research-feed 技能。先读 site.json、topics/、editorial/、editions/ 和 research/。

## 选题以 Personal Agent 主动推荐的持续改进为主

从 2026 年 12 月 28 日起，先读 docs/personal-agent.md 和 topics/rsi.json。项目规则优先于通用技能中的六领域和无固定日配额说明。按用户问题发现、推送策略评价、潜在买点挖掘、漏推与误推评估四个目标选稿，优先有可复核线上结果、对照、留出和失败记录的一手材料。继续看 topics/rsi-harness.json，区分一次回答、跨任务复用与改进器演化。通用自改方法只能作迁移线索，必须解释对推送决策的实际作用。

每天至少四条直接相关、至少两条工业一手，两类可重叠。可迁移至多四条，系统维护最多两条且写明推送环节。论文最多四成。先补查，直接材料仍不足四条时写具体 direct_gap，去掉自我维护，按真实条数出版并展示缺口。工业一手不足两条则暂不出刊并报告原因。完整字段与样例见 docs/personal-agent.md。

## 每日流程

先轮询，后选稿：读取 sources/rsi.json 的七个领域各自的 Top 20 和完整来源池。每天运行 python3 poll_sources.py --date YYYY-MM-DD，尝试当日已启用的所有公开动态入口（按 active_from 生效），并记录 9 个缺少具体入口的项目；不可找到十篇就停止。背景文章和工具入口不冒充每日来源，完整审计可用 --audit-all。访问失败、登录/付费、可读列表与可读全文必须区分。

轮询会同时写 research/recall/日期-rsi.json。还要逐组执行七族公开检索，记录实际 searches。不得用标题筛选替代检索和原文核对。

在 research/reviews/日期-rsi.json 保存与当日 poll 指纹对应的来源检查和候选比较。机器关键词初筛要标 method，不能记成逐篇精读。通常比较至少 30 个候选，实际不足需说明；每篇写入选/落选理由，入围稿必须读过原文、摘要或访谈文字稿。digest.py 会拒绝缺失来源记录、过期轮询或仅凭列表入围的稿件。

每期用一个自然的名字，体现实际条数，例如“RSI 十条｜模型进步了，工作变好了吗？”，配 3–5 个具体关键词。不用宏大套话。digest.py 增加 --name '本期名字' --keywords 关键词一 关键词二 关键词三。表格 sources.html / sources.csv 区分重要性和实测访问状态。

首页是每日精选，原始采集进入候选归档。只刷新 RSS 时运行 python3 update.py；它不会生成新一期或编造中文概要。

每日编辑需从完整 catalog/ 发现线索，不限于 RSS 端点；优先近期一手文章、工程实践、独立评测、观点访谈，再补论文。打开原文，核对日期，写入 editorial/ 中的 headline、summary、why_read、kind、score、event_id 和 reviewed_at。summary 用一句话交代证据与关键数字，无数据写“无量化证据”。why_read 写可执行的项目动作。不得省略相关性、项目环节、风险与证据类型。

默认每日最多 10 条。在项目配额内按周看均衡：先运行 balance.py --date YYYY-MM-DD，看过去七天的领域、形式、来源与过去四周覆盖。每周根据新进展和近期缺口维护 weeks/YYYY-Www-rsi.json，focus_domains 零至两个、reason 写依据。重点可以每周改变，不机械轮换，也不缩小每天轮询范围。文章填写 domain 与 kind。论文三成只是滚动参考，每日硬上限四成；不为补周配额选低质量稿。候选限近 30 天，过去七天同文同事件不重复。

用 python3 digest.py --date YYYY-MM-DD --name 'RSI 十条｜本期问题' --keywords 词一 词二 词三 --lead '本期导读' 生成带明确日期的 editions/rsi/YYYY-MM-DD.json，再运行测试和 python3 update.py --site-url https://syq777.github.io/rsi-research-feed/。未形成新一期则保留旧一期日期。不得把自动抓取时间当作精选更新时间。

发布已获用户授权。修改前在干净工作树 git pull --ff-only；只提交本轮编辑及生成物，推送 main 并跟到 Pages 部署完成，核验首页、feed.xml 与 latest.json。保留研究记录和原始来源，不把候选数量当作读者价值。

刊名保留临海隶书，长文默认用宋体，尊重读者切换。保持左侧期次、右侧正文与完整概要。
