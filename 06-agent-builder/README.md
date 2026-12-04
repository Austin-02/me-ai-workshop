# WP05｜经营分析 Agent 发布与体验

[部署 Prompt](create-agent-prompt.md) · [会前权限与完整研发验收](authorization-checklist.md) · [工程模板交接](template-handoff.md) · [完整手册](../prompts/ANTIGRAVITY-PROMPTS.md)

工程模板由维护者提供并会前验证；Prompt 读取其固定来源、版本与入口，只配置客户环境和工具，不从零生成适配代码或升级依赖。模板未提供时报告缺项，本次提交不代表模板已完成。

客户侧沿用 environment.md 的一次确认与授权，合并必要权限预检，部署后仅做 Runtime 简单对话及 GE 一条 BQ＋Shopify MCP 联合问题；该次 GE 调用同时验证门户可用，不重复四项完整回归或为报告新增查询。无法操作网页时保留最少人工确认，未测模式不写通过。

Agent 复用 me-ecommerce-analysis v0.2.1，按需求选择 BQ、Shopify 或联合，明确仅 BQ 时零 MCP 调用。用同一窗口核对商品/变体合计与订单粒度，库存覆盖只作条件估算。凭证受控注入，云端工具绑定不能只靠提示词。

运行中给简短进度，失败时查最早失败点，修复后只重测受影响步骤；最终返回 GE 链接和简短状态。详细证据仅在失败时展开。

历史报告存在“全通”与数据/用例不一致问题；最新规则见[12月4日复盘](../08-testing/2026-12-04-lightweight-prompts-and-analysis.md)。新版客户体验与工程模板联调待实测。
