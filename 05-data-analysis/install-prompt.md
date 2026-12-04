# WP04-01 安装并测试经营分析 Skill

请在当前 Antigravity 工作空间安装或更新完整 me-ecommerce-analysis v0.2.2 及 references：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

自动安装并保留自定义内容，已可用则复用。读取 workshop-context/environment.md 和 bigquery-import-result.md，使用本客户实际导入的数据；必要登录由我在浏览器手动完成，随后继续。

调用 Skill 回答我的经营问题；未给具体问题时做一次仅 BQ 的经营概览。历史分析查 BQ，当前商品/价格/库存查 Shopify MCP，联合问题用两边；明确仅 BQ 或仅 Shopify 时遵从。所需连接与执行问题自动处理，缺少权限或凭证时说明。

按 Skill 核对期间、订单粒度与商品/变体关联，交付直接结论和必要来源。已有查询信息自动保存到 workshop-context/business-analysis-result.md；联合结果另存 combined-analysis-result.md。不额外跑全套测试或写长篇验收。
