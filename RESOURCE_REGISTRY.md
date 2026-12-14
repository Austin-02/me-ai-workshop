# 资源登记表

资源按实际状态登记；来源确认不代表已经安装或通过测试。

| 模块 | 来源 URL / 版本 | 许可 | 安装或访问方式 | 负责人 | 测试结果 |
|---|---|---|---|---|---|
| Antigravity 环境 | 待确认 | 待确认 | 待补充 | 待分配 | 未验证 |
| PPT Skill | [aidea-ppt-me](https://github.com/stephenzzf/skill_aidea-ppt-mebrand) · main / v0.3.0 / ef7ba76 | 无开源许可；外部使用授权待确认 | [安装 Prompt](01-ppt-skill/install-prompt.md) | 待分配 | 用户确认安装6–8分钟、PPT创建7–10分钟通过；新交互规则待复测 |
| Shopify MCP | [ME 远程服务](https://shopify-mcp-gy3i.onrender.com/mcp) · 服务自报 1.30.0 | 内部教学访问；源码许可待核实 | [WP03 可选连接 Prompt](02-shopify-mcp/install-prompt.md) | 待分配 | 2026-12-03 协议/认证/商品读取通过；用户确认 Anti 连接成功；客户端逐项查询/库存/GE 待实测 |
| 模拟历史数据 | 待确认 | 待确认 | 待补充 | 待分配 | 未验证 |
| BigQuery 入仓与查询 | [五表教学数据](03-demo-data/README.md) | 教学用途 | [WP02-01 数据导入指令](prompts/ANTIGRAVITY-PROMPTS.md#wp02-01-数据导入指令) | 待分配 | 2026-12-03 实际导入与 BQ SQL 校验通过（用户作业报告）；修订版登录/交接流程待复测 |
| 电商经营分析 Skill | [me-ecommerce-analysis](05-data-analysis/me-ecommerce-analysis/SKILL.md) · v0.2.3 | 内部教学；对外授权待确认 | [WP04-01 安装](05-data-analysis/install-prompt.md) | 待分配 | 按需双源、同窗口/合计检查及轻量现场规则已修订；v0.2.3 Anti/GE 待实测 |
| 数据分析 Agent | Google Agents CLI / ADK，实际版本待确认 | 按官方工具及组织权限确认 | [WP05-01 Prompt](06-agent-builder/create-agent-prompt.md) · [授权清单](06-agent-builder/authorization-checklist.md)；选择 BQ、Shopify MCP 或双源，MCP 不强制 | 待分配 | 2026-12-14 修订为只配置、启动及验证所选来源；BQ-only / Shopify-only 不要求另一来源，Anti/GE 实际部署待测 |
| Anti AI 场景咨询与 HTML 方案 | [aidea-ai-consulting](08-ai-consulting/aidea-ai-consulting/SKILL.md) · v0.1.0 · commit `b68657cd083b29e3b760acffb1d4a81358d3209b`；上游 `adabe2dc5e54b4f2e380f1e20e989235e50f20e6` | MIT 通用代码/文档；品牌与依赖边界见 [SOURCE](08-ai-consulting/aidea-ai-consulting/SOURCE.md) | [WP06-01 安装到 Anti](08-ai-consulting/install-prompt.md) | 待分配 | 用户反馈原版咨询流程无问题；改造版本地检查见 [验证记录](08-ai-consulting/VALIDATION.md)，Anti 端到端待实测 |
| 测试与验收 | 待确认 | 待确认 | 待补充 | 待分配 | 未验证 |
| 学员与讲师指引 | 待确认 | 待确认 | 待补充 | 待分配 | 未验证 |

## 可选本地增强

| 资源 | 来源/核对版本 | 许可 | 指令 | 状态 |
|---|---|---|---|---|
| Antigravity Context Viewer | https://github.com/elviscjn-cjn/antigravity-context-viewer · package v0.9.9 · 核对 commit e8e167a06e4481fa9a899061c685c500db05bde3 | MIT（上游声明） | [WP00-02](00-environment/context-viewer-prompt.md) | README/AGENTS/CLI 命令已核对；未实际安装，Windows/macOS客户端待测 |

## 已归档资源（不在当前议程）

| 模块 | 来源 URL / 版本 | 许可 | 历史安装方式 | 负责人 | 历史状态 |
|---|---|---|---|---|---|
| GE 互动场景 Agent | [aidea-scenario-interactive](07-enterprise-agent/aidea-scenario-interactive/README.md) · 源快照 2026-12-08 · 行为对照教学 revision `aidea-scenario-agent-00019-qdx`（版本参照；客户各自部署 Cloud Run） | 内部教学；PPT 素材授权待确认（见 [VENDOR_NOTICE](07-enterprise-agent/aidea-scenario-interactive/ppt_service/VENDOR_NOTICE.md)） | [历史 WP06-01](prompts/archive/WP06-GE-SCENARIO-INSTALL.md) · 客户自有项目部署 Cloud Run 后注册 GE，`sharingConfig.scope=ALL_USERS` | 待分配 | 客户端到端未验证；教学环境仅作版本参照 |
