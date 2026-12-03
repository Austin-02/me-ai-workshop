# WP04｜ME 电商经营分析 Skill

Skill ID：me-ecommerce-analysis · v0.2.0 · 已有执行反馈，指标/映射正确性回归及新版完整体验待验收。

- [SKILL.md](me-ecommerce-analysis/SKILL.md)
- [安装并测试 Prompt](install-prompt.md)
- [分析指南及合并 SQL](me-ecommerce-analysis/references/analysis-guide.md)
- [双源关联规则](me-ecommerce-analysis/references/combined-analysis.md)
- [数据字典](me-ecommerce-analysis/references/data_dictionary.md)

按问题选择 BQ 历史、Shopify 当前数据或联合查询。明确“仅 BQ”时不检查 Shopify。安装 Skill 不等于配置连接，已有可用连接不重新安装；仅授权只读分析直接推进，异常时集中报告。认证失效由用户在浏览器手动登录，完成后继续。

新会话先读 workshop-context/environment.md，再核对 bigquery-import-result.md 的成功目标与环境修订一致。客户环境首次一次确认，正常安装和授权只读分析不重复审批；不依赖 CLI 默认项目。BQ-only、Shopify-only、双源分别验收；教学变体 ID 与 Shopify 原始 ID 不直接等同。联合报告按唯一映射或精确 handle＋完整选项核验，缺失或歧义不猜测。

此版本优化执行规则、输出和查询组织，不新增运行依赖，不宣称 40 秒完成。源码已更新不会自动更新用户 Anti 中安装的旧版；使用安装 Prompt 更新到 v0.2.0 后再做客户视角测试。双源规则与合并 SQL 通过静态/本地转换检查，未替代实际 BQ、Shopify 或 GE 测试。

本轮发现过折扣误称退款、P029 映射变化及库存过度确定结论，须以实际查询与映射证据回归，详见[测试日志](../08-testing/2026-12-03-customer-workflow-retest.md)。此次修改安装/使用 Prompt，Skill 源码版本保持 v0.2.0。
