# WP04｜ME 电商经营分析 Skill

Skill ID：me-ecommerce-analysis · v0.2.2 · 规则修订完成，Anti/GE 新版客户体验待实测。

- [Skill 源码](me-ecommerce-analysis/SKILL.md)
- [安装并使用 Prompt](install-prompt.md)
- [分析指南](me-ecommerce-analysis/references/analysis-guide.md)
- [联合分析](me-ecommerce-analysis/references/combined-analysis.md)
- [数据字典](me-ecommerce-analysis/references/data_dictionary.md)

仅分析用户所问内容。历史走 BQ，当前商品/价格/库存走 Shopify MCP，联合问题调用两边，明确仅 BQ 则不检查 MCP，仅 Shopify 不依赖 BQ。Anti 先读 environment.md 与环境一致的导入记录；云端使用已绑定配置与授权身份。

客户侧不默认跑全套回归，不为审计新增查询。使用同一过滤窗口和已有返回数据，核对商品/变体销量与金额、去重订单数；全历史不冒充单月，折扣不当退款，库存覆盖估算注明假设。连接、映射或结果有冲突时只对相关部分定向核查，保留可回答的单源结果。

首次环境确认后正常安装与授权只读查询连续执行；认证失效用户浏览器手动登录，成功继续。输出直接结论和必要来源，已有 Job ID/工具信息自动保存，避免长篇过程报告。

GitHub 源码更新不会自动修改用户本机安装或现有云端部署。Anti 在 WP05 自主创建/复用工程、配置依赖并修复兼容性，不要求维护者模板；客户现场遵循轻量部署 Prompt。见[本次修订日志](../08-testing/2026-12-04-lightweight-prompts-and-analysis.md)。

2026-12-04 后续修订已撤销模板前置限制，见[部署自主执行日志](../08-testing/2026-12-04-autonomous-agent-deployment.md)。
