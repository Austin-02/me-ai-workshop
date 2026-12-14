# Antigravity 实战完整 Prompt 手册

版本 V0.8 · 2026-12-14 · 新增 WP07：直接在 Anti 安装场景咨询 Skill，最终生成 HTML。下午场使用 WP07；WP06 GE 路径保留为历史可选材料。原版咨询流程据用户反馈已测试，HTML 改造版的 Anti 端到端待实测。

同一客户使用同一工作空间，各任务可新建会话。按任务选用 WP01–WP05；下午场直接使用 WP07。WP06 为历史 GE 可选路径。WP00 可在首次云端任务中完成；WP07 本地咨询与 HTML 输出不要求云环境。复制对应指令即可。Anti 自动完成实现和排错，必要登录由客户手动完成；环境确认后复用，不重复审批执行计划。详细分析规则由 Skill 承担，不把历史报错逐项变成客户前置条件。

## WP00｜客户环境与一次性授权

### WP00-01 客户环境与一次性授权

请复用当前工作空间 workshop-context/environment.md 中的客户环境。没有记录时，一次确认本次云项目、日常 GE 门户及使用范围，自动识别技术 ID 并保存；后续新会话直接复用。数据、Runtime 与 GE 门户可以在不同项目，按确认目标连接，不自行换项目。

本次授权安装依赖、导入教学数据、只读分析及部署 Agent，具体实施由你自动完成。需要登录时打开浏览器由我手动完成，成功后继续；只有缺少权限、许可证、凭证或涉及覆盖/超出授权范围时才请求必要操作。

环境记录保存到当前工作空间，供后续任务读取；工程、依赖和配置缺失由你创建，无需模板交接。本地 PPT 与 Shopify 体验可先执行，云环境在首次使用时确认即可。

## WP01｜安装与体验 ME PPT Skill

### WP01-01 安装指令

请为当前 Antigravity 安装或更新 aidea-ppt-me：
https://github.com/stephenzzf/skill_aidea-ppt-mebrand
使用已审查 commit ef7ba76c015b3e40b5b92102a394f0790ee250ad（v0.3.0）。

自动定位 Anti 实际使用的 Skill 目录，按该版本文档安装 Node/Python 依赖并配置可用解释器，保留已有自定义内容和备份；已安装且可用则复用。正常项目依赖和安装问题自行解决，需要系统级变更或覆盖用户内容时再说明。

运行 npm run check，简短报告安装位置、版本和实际可用状态。本步只完成安装，不生成 PPT；无需登录 GCP 或重复确认安装计划。

### WP01-02 生成测试稿

请调用 aidea-ppt-me，为 ME Workshop 生成2–3页可编辑16:9 PPTX（ME2026 / talk），受众为企业管理层。主题是虚拟服装零售商的销售趋势与库存分析，不编造经营指标。

先给逐页内容与视觉方案，确认一次后生成并完成 QA，交付文件及简短检查结果。

## WP02｜连接 ME Shopify 远程 MCP 并查询商品

### WP02-01 远程连接与首次查询

请自动为当前 Antigravity 配置 ME Shopify 远程 MCP，并完成只读商品查询。

连接信息：
- 服务名：me-shopify
- MCP 端点：https://shopify-mcp-gy3i.onrender.com/mcp
- 协议：Streamable HTTP
- 服务访问密钥：NdfTQh_PSY02r4uRFBYuNa4bAqFKc5rvHF4f9FS2Mgw
- 认证方式：将上一行密钥加上 Bearer 前缀，作为 Authorization 请求头
- 目标店铺：meet-wear-me.myshopify.com

备份后合并到 Anti 实际加载的 MCP 配置，保留其他服务器。使用 serverUrl 与 Authorization: Bearer 请求头，enabledTools 限定为 shopify_list_stores、shopify_graphql_query、shopify_graphql_introspect；复用可用连接，无需另建 Shopify App 或本地服务。

重新加载后，通过 Anti 工具核对店铺，查询5件 ACTIVE 商品的名称、变体价格与币种，并选1件读取全部变体及其选项。仅查询，不修改店铺或批量导出。不要回显密钥或提交本机配置；密钥仍是占位内容时提示补齐。

配置和连接问题自动处理，只有需要点击刷新、缺少凭证/权限或配置冲突时提示我。最后给出实际查询结果和连接状态。

### WP02-02 后续查询体验

请使用已连接的 me-shopify MCP 回答我的商品问题，按需查询当前价格、选项与库存，注明实际查询时间。仅查询；必要权限或字段缺失如实说明。

## WP03｜将虚拟经营数据导入 BigQuery

### WP03-01 数据导入指令

请将以下目录的五张 Shopify 模拟经营 CSV 导入 BigQuery：
https://github.com/Austin-02/me-ai-workshop/tree/main/03-demo-data

先读 workshop-context/environment.md，使用客户确认的数据项目；没有记录时一次确认目标并保存。默认建议独立数据集 shopify_demo，区域按客户环境确定。需要登录时打开浏览器由我手动完成，成功后继续；权限不足请说明，不改用其他项目。

本指令授权建集、建表及加载数据。读取 README 和数据字典，自动完成依赖、Schema 和导入；已有相同且完整数据则复用，遇到不同内容的同名表先询问，保留其他数据。

实际校验行数：products 536、customers 1359、orders 1904、order_items 2679、inventory 3120，并核对主外键、金额及库存平衡。自动解决常规执行问题，不逐表确认，不为报告重复加载。

保存 workshop-context/bigquery-import-result.md：实际项目、数据集、区域、完整表名、行数、已有 Job ID 及校验状态。只有实际入仓校验通过才标成功，简短汇报结果，供新会话直接使用。

## WP04｜安装并使用电商经营分析 Skill

### WP04-01 安装并测试经营分析 Skill

请在当前 Antigravity 工作空间安装或更新完整 me-ecommerce-analysis v0.2.2 及 references：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

自动安装并保留自定义内容，已可用则复用。读取 workshop-context/environment.md 和 bigquery-import-result.md，使用本客户实际导入的数据；必要登录由我在浏览器手动完成，随后继续。

调用 Skill 回答我的经营问题；未给具体问题时做一次仅 BQ 的经营概览。历史分析查 BQ，当前商品/价格/库存查 Shopify MCP，联合问题用两边；明确仅 BQ 或仅 Shopify 时遵从。所需连接与执行问题自动处理，缺少权限或凭证时说明。

按 Skill 核对期间、订单粒度与商品/变体关联，交付直接结论和必要来源。已有查询信息自动保存到 workshop-context/business-analysis-result.md；联合结果另存 combined-analysis-result.md。不额外跑全套测试或写长篇验收。

### WP04-02 日常经营分析

请使用已安装的 me-ecommerce-analysis 回答我的经营问题，复用当前客户环境和连接，按需求选择 BQ、Shopify MCP 或联合查询。明确限定数据源时遵从，直接完成授权只读分析并给出结论；必要登录由我手动完成。不重复安装、导入或跑全套测试。

## WP05｜创建 Agent，发布至 GE 并输出 PPT

### WP05-01 创建并发布企业经营分析 Agent

请将 me-ecommerce-analysis v0.2.2 及完整 references 封装为「ME 电商经营分析助手」，自动部署到 Agent Runtime 并发布到 Gemini Enterprise：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

读取 workshop-context/environment.md 及导入/分析交接，复用客户已确认的项目、数据、GE 门户和使用范围；缺少目标时一次确认。需要登录时打开浏览器由我手动完成，成功后继续。

本指令授权你创建或复用工程、编写代码、安装依赖、处理兼容性、部署及注册。工程方式由你选择，无需我提供模板、锁文件或工程交接，也不用逐项确认技术方案。正常代码、依赖和部署问题查日志后自动修复；仅缺少权限、许可证、凭证或涉及超出授权/覆盖他人资源时请求必要操作。

配置云端只读 BQ 与 Shopify MCP 实际工具和受控凭证：历史查 BQ，当前查 Shopify，联合需求查两边；明确仅 BQ 时不调用 Shopify，仅 Shopify 时不访问 BQ。按 Skill 保持指标口径和关联正确，不把本地连接当作云端已连接。

部署后先确认 Runtime 能回复一句简单对话，再从客户日常 GE 门户问一个指定商品和期间的联合问题，确认用户可见、可对话且 BQ/MCP 可用。无法操作网页时给出直达链接，让我完成这一步。失败自动定位修复并重测相关步骤，不重复跑整套测试。

保存实际资源、版本、入口和本次检查结果到 workshop-context/agent-deployment-result.md，复用已有调用信息。最终只交付 GE 链接、实际通过内容及剩余事项；未执行的测试不写通过。

### WP05-02 经营分析报告 PPT 指令

请调用 aidea-ppt-me，将我提供的 GE 已核验分析结果制作成5–8页可编辑 PPTX（ME2026 / report），面向企业管理层。

按结果组织经营概况、关键发现与行动建议，注明数据来源、模拟数据属性、期间、币种和必要口径，不额外查数或编造指标。先给逐页方案，确认一次后生成并 QA；缺少分析内容时提示我提供。

## WP06｜安装 AI化营销场景识别互动版到 GE（组织可见）

历史可选路径。当前下午场使用下方 WP07，在 Anti 中咨询并交付 HTML，无需执行本节部署。

### WP06-01 安装互动版并注册为组织可见

请把「AI化营销场景识别 · 互动版」部署到我自己的 GCP 项目，注册到我的 Gemini Enterprise，并设为组织内可见：
https://github.com/Austin-02/me-ai-workshop/tree/main/07-enterprise-agent/aidea-scenario-interactive

先读当前工作空间 workshop-context/environment.md。没有记录时，一次确认本次部署 GCP 项目、区域、日常 GE 门户/Engine 和使用范围，自动识别技术 ID 并保存；之后直接复用。需要登录时打开浏览器由我手动完成，成功后继续。

本指令授权你按该目录的 deploy 说明，在我确认的客户项目里部署两个私有 Cloud Run：aidea-scenario-agent 和 aidea-ppt-renderer。给这个客户 GE 运行时的 Discovery Engine 服务账号授予调用 Agent 服务所需的 run.invoker。用本次部署得到的客户 Cloud Run URL 生成 Agent Card，在我的 GE 应用注册自定义 A2A 智能体，并把 sharingConfig.scope 设为 ALL_USERS。Agent Card 使用这次部署的地址；教学环境 data-test-me 上的 Cloud Run（含 revision aidea-scenario-agent-00019-qdx）只作版本对照，不要写成我的后端。

不要设置 MODEL，也不要写成某一个固定的 Gemini 型号。没有设置 MODEL 时，服务只使用这个客户项目自己列出来的 Gemini；某个已列出的型号返回找不到或没有权限时，会再试本项目列表里的下一个。这个项目列不出型号，或列表里没有可用的 Gemini 时，服务会停下并说明需要在本项目开通 Vertex Gemini。只有我明确指定了型号时，才把 MODEL 设成那个值，服务会沿用它。不要把 Cloud Run 换到别的 GCP 项目，也不要跨项目改 IAM 或借用别的项目的 Vertex。不要为了确认型号去调用模型。

部署和注册完成后即停止。不要运行 pytest 或 agent/tests 里的单元测试，不要做对话冒烟，不要检查自由文本能否进入 Top 3 或说明为什么，不要检查卡片或 PPT，也不要反复验证。

把实际项目、区域、服务 URL、Agent Card 所用 URL、GE 应用、Agent ID 和分享范围写到 workshop-context/scenario-agent-deployment-result.md。最终只交付 GE 打开链接、已配置内容和剩余事项。没有做过的检查不要写成通过。

## WP07｜Anti AI 场景咨询与 HTML 方案

### WP07-01 安装 HTML 方案技能到 Anti

请在当前 Antigravity 工作空间安装或更新 aidea-ai-consulting v0.1.0：
https://github.com/Austin-02/me-ai-workshop/tree/b68657cd083b29e3b760acffb1d4a81358d3209b/08-ai-consulting/aidea-ai-consulting

使用固定 commit b68657cd083b29e3b760acffb1d4a81358d3209b，只获取该目录的完整 Skill 文件，包括 SKILL.md、references、scripts、assets、agents、SOURCE.md 和 LICENSE；不要安装仓库中的其他模块。仓库需要 GitHub 登录时复用已有认证，必要时让我手动登录，不索要或回显令牌。

自动定位当前 Anti 实际加载的 Skill 目录，优先安装到当前工作空间的 .agents/skills/aidea-ai-consulting。保留已有自定义内容与备份，相同版本已完整安装则复用。与原 aidea-demo-gcp 并存，不覆盖或卸载原技能。

本技能在 Anti 会话里沿用原来的需求调研与方案确认流程，最终生成独立 HTML。只为 scripts/render-report.py 确保可用的 Python 3（仅标准库），读取 SKILL.md 并检查渲染器 --help 可执行即可；不要运行保留的旧应用生成、npm 安装、云预检或部署脚本，不配置 GE、GCP、BigQuery、MCP 或额外模型凭据，也不开始业务咨询或生成客户方案。

完成后只报告实际安装路径、来源 commit、当前窗口是否已加载，以及必要的重新加载操作。仅文件已复制时不要说当前窗口已加载成功。

### WP07-02 开始咨询并交付 HTML

请使用已安装的 aidea-ai-consulting，与我讨论适合我们业务的 AI 落地场景。复用我已经提供的背景、资料与确认结果，沿用技能的咨询和方案设计流程；必要时按信息缺口追问，允许比较、组合或修改方向。

在我需要交付时，将当前方案生成一份可离线打开、保存和分享的 HTML 文件，给出可打开的文件链接。内容沿用当前方案，区分事实、假设、建议及待确认事项；不编造预算、工期、KPI 或系统接通状态。方案已有确认直接沿用，我要求先出一版时标为建议草稿，不为转换格式重复确认。

输出保存在当前项目的 outputs/ai-consulting/ 下，并保留用于后续修改的 plan.json。后续按我的修改更新同一方案再生成 HTML，不创建或部署 Web 应用。

---

实际分项结果见[测试日志](../08-testing/README.md)。维护者说明、历史故障及研发验收清单不作为客户执行前必须逐项满足的条件；仅按本题需要处理真实阻断。指令修订不代表实际平台测试通过。
