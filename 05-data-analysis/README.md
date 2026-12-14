# WP04｜ME 电商经营分析 Skill

Skill ID：me-ecommerce-analysis · v0.2.3 · 单源可用与可选 MCP 规则已修订，Anti/GE 新版客户体验待实测。

- [Skill 源码](me-ecommerce-analysis/SKILL.md)
- [安装并使用 Prompt](install-prompt.md)
- [分析指南](me-ecommerce-analysis/references/analysis-guide.md)
- [联合分析](me-ecommerce-analysis/references/combined-analysis.md)
- [数据字典](me-ecommerce-analysis/references/data_dictionary.md)

仅分析用户所问内容，沿用已选 BQ-only、Shopify-only 或双源模式。Shopify MCP 可选；BQ-only 不安装或检查 MCP，Shopify-only 不要求 BQ 导入或权限。只有双源已选且本题需要时才调用两边。Anti 仅在使用 BQ 时读取环境一致的导入记录；云端仅加载已启用来源的配置与授权身份。缺少本题必需字段时如实说明，不把 BQ 快照当作 Shopify 当前数据。

客户侧不默认跑全套回归，不为审计新增查询。使用同一过滤窗口和已有返回数据，核对商品/变体销量与金额、去重订单数；全历史不冒充单月，折扣不当退款，库存覆盖估算注明假设。连接、映射或结果有冲突时只对相关部分定向核查，保留可回答的单源结果。

首次环境确认后正常安装与授权只读查询连续执行；认证失效用户浏览器手动登录，成功继续。输出直接结论和必要来源，已有 Job ID/工具信息自动保存，避免长篇过程报告。

GitHub 源码更新不会自动修改用户本机安装或现有云端部署。Anti 在 WP05 自主创建/复用工程、配置依赖并修复兼容性，不要求维护者模板；客户现场遵循轻量部署 Prompt。见[本次修订日志](../08-testing/2026-12-04-lightweight-prompts-and-analysis.md)。

2026-12-04 后续修订已撤销模板前置限制，见[部署自主执行日志](../08-testing/2026-12-04-autonomous-agent-deployment.md)。
