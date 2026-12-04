# WP05｜经营分析 Agent 自动创建与发布

[部署 Prompt](create-agent-prompt.md) · [权限与验收说明](authorization-checklist.md) · [无需模板交接说明](template-handoff.md) · [完整手册](../prompts/ANTIGRAVITY-PROMPTS.md)

Anti 自动完成工程创建或复用、代码、项目依赖安装、版本兼容、工具绑定、Runtime 部署及 GE 注册。无需客户提供工程模板、固定版本、锁文件或工程交接文档；缺文件由 Anti 生成。可选官方脚手架用于加速，不设为外部交付门槛。

复用 environment.md 中已确认环境，不逐项询问技术选择。正常代码修复和项目依赖调整在已授权范围内自动完成；真正缺少登录、权限、许可证或受控凭证时集中请求最少操作，不自动扩权或改其他人的资源。

Agent 复用 me-ecommerce-analysis v0.2.2，按问题选择 BQ、Shopify MCP 或联合，明确仅 BQ 时零 Shopify 调用。保留同期间、订单粒度及变体映射的结果核对，不用工程实施规范限制实现方式。

现场仅 Runtime 简单对话与 GE 一条联合问题，不重复完整回归或为报告取证新增查询。失败查日志后自动修复、重测受影响步骤；交付 GE 入口和简短状态，未测模式不写通过。

[同事测试反馈与本次修订](../08-testing/2026-12-04-autonomous-agent-deployment.md)：此前模板前置要求导致 WP05 阻断，现已撤销，新版尚待同事继续实测。
