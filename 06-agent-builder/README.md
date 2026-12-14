# WP05｜经营分析 Agent 自动创建与发布

[部署 Prompt](create-agent-prompt.md) · [完整手册](../prompts/ANTIGRAVITY-PROMPTS.md)

Anti 自主完成工程、依赖、兼容性、部署与注册，无需工程模板或逐项技术方案审批。使用 me-ecommerce-analysis v0.2.3，按客户选择配置 BQ-only、Shopify-only 或双源；至少一个已授权来源即可。Shopify MCP 为可选，不是 BQ 分析 Agent 的依赖。未启用来源的工具、凭据与权限不作为启动或部署前置。

现场只做 Runtime 简单对话与一个所选模式支持的 GE 只读问题；BQ-only 用历史经营问题，Shopify-only 用当前商品/价格问题，仅双源模式用联合问题。未启用来源标为未启用，不强制补接或测试。确认本次实际可用后交付入口，必要登录、授权、凭证或超范围变更再提示。

[权限及扩展验收说明](authorization-checklist.md)仅供技术人员按需参考，不要求客户现场逐项执行。[精简记录](../08-testing/2026-12-04-prompt-simplification.md)包含本次变化，新版完整客户体验待实测。
