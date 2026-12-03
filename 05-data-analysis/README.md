# WP04｜ME 电商经营分析 Skill

Skill ID：me-ecommerce-analysis · v0.2.0 · 已修订，运行及性能待实测。

- [SKILL.md](me-ecommerce-analysis/SKILL.md)
- [安装并测试 Prompt](install-prompt.md)
- [分析指南及合并 SQL](me-ecommerce-analysis/references/analysis-guide.md)
- [双源关联规则](me-ecommerce-analysis/references/combined-analysis.md)
- [数据字典](me-ecommerce-analysis/references/data_dictionary.md)

按问题选择 BQ 历史、Shopify 当前数据或联合查询。明确“仅 BQ”时不检查 Shopify。安装 Skill 不等于配置连接，已有可用连接不重新安装；仅授权只读分析直接推进，异常时集中报告。认证失效由用户在浏览器手动登录，完成后继续。

新会话先读取同一工作空间的 workshop-context/bigquery-import-result.md。BQ-only、Shopify-only、双源分别验收；教学变体 ID 与 Shopify 原始 ID 不直接等同。联合报告按唯一映射或精确 handle＋完整选项核验，缺失或歧义不猜测。

此版本优化执行规则、输出和查询组织，不新增运行依赖，不宣称 40 秒完成。源码已更新不会自动更新用户 Anti 中安装的旧版；使用安装 Prompt 更新到 v0.2.0 后再做客户视角测试。双源规则与合并 SQL 通过静态/本地转换检查，未替代实际 BQ、Shopify 或 GE 测试。
