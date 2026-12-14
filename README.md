# me-ai-workshop

ME Enterprise AI Workshop Toolkit — Skills, MCP, BigQuery, AI Agents and hands-on learning resources for cross-border e-commerce businesses.

出海企业 AI 转型实战工作坊 · A1 初始化骨架

状态：**研发与分项客户测试进行中，非全链路验收通过。** 研发验收截止 2026-12-18，活动 2026-12-24（深圳）；当天具体议程待定。

## 实战路径

- Build an Agent：安装 Antigravity → 安装 PPT Skill → WP02 模拟历史数据导入 BigQuery → WP03 Shopify MCP 只读查询（可跳过）→ 安装经营分析 Skill → 在 Anti 使用 BQ 或已授权 Shopify MCP 创建经营分析 Agent、注册至 GE；仅需双源时同时接入 → 学员在 GE 体验 → 将分析结果带回 Anti 生成 PPT。
- AI 场景咨询（下午场）：在 Anti 安装 aidea-ai-consulting（WP06）→ 沿用原技能的需求调研与方案确认 → 生成 HTML 落地建议方案 → 按反馈修改 → 脱敏分享与专家初步建议。

客户首次云端任务前 [一次确认环境与授权](00-environment/setup-prompt.md)，保存本地 workshop-context/environment.md；数据、Runtime、日常 GE 门户分别核验，通用指令不写死维护者项目。授权内连续执行，PPT 方案保留一次确认，登录和真实权限阻断由客户/管理员处理。

分析 Agent 支持 BQ-only、Shopify-only 或按需双源；至少一个已授权来源即可，Shopify MCP 接入不强制。BQ-only 不要求 MCP 或其密钥，Shopify-only 不要求 BQ 数据集或导入记录；仅配置和验证实际启用的来源。各 WP 在同一工作空间复用交接，必要 Google 登录由用户手动完成。经营分析 Agent 按 WP05 在 GE 体验；下午场场景咨询直接在 Anti 完成并交付 HTML。

## Antigravity 统一实战 Prompt 入口

[**完整实战 Prompt 手册**](prompts/ANTIGRAVITY-PROMPTS.md) · [状态与维护说明](prompts/README.md)

统一跟练的研发、安装及部署 Prompt 均在 Antigravity 中输入；WP05 发布后在 GE 中体验自建经营分析 Agent，下午场使用 WP06 在 Anti 咨询并生成 HTML。模块研发资料与学员指令分开管理；草案及待研发项清晰标注，真实平台通过后再冻结发布。

## 目录索引

- [Antigravity 环境](00-environment/README.md) — 安装入口、系统兼容性、账号授权和环境检查。
- [PPT Skill](01-ppt-skill/README.md) — 已审核的 GitHub 来源、固定版本、安装 Prompt 和 PPTX 验收。
- [Shopify MCP（WP03，可选）](02-shopify-mcp/README.md) — 远程只读连接与商品查询；跳过不阻塞 BQ 分析与 Agent 创建。
- [模拟历史数据](03-demo-data/README.md) — 脱敏或合成历史数据、数据字典、预设经营问题与数据来源说明。
- [BigQuery 入仓与查询（WP02）](04-bigquery/README.md) — 数据导入 Prompt/脚本、表结构、记录数校验及 BQ 查询连接。
- [ME 电商经营分析 Skill](05-data-analysis/README.md) — V0.2.3 教学 Skill、安装指令、单源/双源分析规则及指标口径。
- [数据分析 Agent](06-agent-builder/README.md) — 选择 BQ、Shopify MCP 或双源创建并注册 GE Agent；只配置与验证启用来源。
- [Anti AI 场景咨询与 HTML 方案](08-ai-consulting/README.md) — WP06：安装复制改造版 Skill，沿用咨询流程，最终交付 HTML；无需下午场 GE 部署。
- [测试与验收](08-testing/README.md) — 测试用例、预期结果、环境/版本、结果记录、备用方案。标准答案发布前审查。
- [学员与讲师指引](09-workshop-guide/README.md) — 按任务顺序组织操作；具体时刻和时长待确认；分享脱敏、专家初步反馈。

## 发布边界

研发仓库默认 Private。学员分发采用独立净化仓库或经审查的发布包；不通过同仓库不同分支隔离私有知识。不得提交密钥、令牌、真实客户数据、私有 GE Prompt/知识库。第三方资源须记录来源、版本及许可，审核后再分发。

## A1 验收

- [x] 规划目录与模块边界
- [x] 初始化 README、资源登记模板和安全约定
- [x] 创建 GitHub 空仓库并授权
- [x] 提交骨架并回读确认目录（2026-11-25）

分项真实结果、历史阻断及本轮待复测项见 [测试日志](08-testing/2026-12-03-customer-workflow-retest.md)。

## 客户现场轻量执行

Anti 自动创建或复用工程、安装项目依赖、配置工具并修复兼容性；无需维护者工程模板或交接文档。Prompt 与 Skill 保留客户环境、按需数据路由及结果口径。WP05 现场仅做 Runtime 简单对话和一个所选来源支持的 GE 问题；不要求联合问题或未启用来源，不重复完整研发验收。WP06 现场只安装咨询 Skill，之后在 Anti 内咨询并生成 HTML；安装阶段不启动客户咨询或运行旧应用构建。新 HTML 版本的 Anti 端到端仍待实测。必要登录由客户手动完成，真实权限/许可证/凭证阻断集中报告；代码与项目依赖问题由 Anti 在授权内自动解决。新版未完成实际客户联调，详见[12月4日修订日志](08-testing/2026-12-04-lightweight-prompts-and-analysis.md)。

最新[同事测试反馈与自主部署修订](08-testing/2026-12-04-autonomous-agent-deployment.md)已撤销模板前置限制；旧版文档中的模板要求以此次更正为准。
