# WP04-01 安装并测试经营分析 Skill

请在当前 Antigravity 工作空间安装或更新完整 me-ecommerce-analysis v0.2.3 及 references：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

自动安装并保留自定义内容，已可用则复用。复用 workshop-context/environment.md 中已确认的数据源：BQ、Shopify MCP 或双源。仅选择 BQ 时读取并核对 bigquery-import-result.md；仅选择 Shopify 时复用已授权 MCP，不要求 BQ 导入记录。未指定时优先使用已就绪的 BQ；仅有已授权 Shopify 可用时使用 Shopify，无可用源才说明缺少什么。必要登录由我手动完成，随后继续。

调用 Skill 回答我的经营问题；未给具体问题时，在所选数据源支持的范围内给出概览。BQ 历史分析不依赖 Shopify MCP；Shopify-only 不依赖 BQ。仅在我选择双源且问题确需关联时使用两边。Shopify MCP 接入是可选项，不为未选择的来源安装工具、索取凭据或执行检查。缺少本题必要字段时说明限制，不把历史快照当实时数据。

按 Skill 核对期间、订单粒度与商品/变体关联，交付直接结论和必要来源。已有查询信息自动保存到 workshop-context/business-analysis-result.md；联合结果另存 combined-analysis-result.md。不额外跑全套测试或写长篇验收。
