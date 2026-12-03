# WP05｜经营分析 Agent 发布与体验

- [创建并发布 Agent Prompt](create-agent-prompt.md)
- [权限与验收](authorization-checklist.md)
- [统一手册](../prompts/ANTIGRAVITY-PROMPTS.md)

读取 v0.2.0 Skill 与完整 references、导入/分析交接文件，配置 BQ 与云端可访问的 Shopify 工具，确认一次部署计划后连续部署、注册并验收 GE。运行时按问题选择数据源，不强制所有问题调用两边。

GCP 部署者需要认证时打开浏览器由用户手动登录；云端执行使用获授权运行身份，不上传用户 ADC。缺少运行身份、远程服务权限或 GE 应用时明确报告。分别验证 BQ-only、Shopify-only、联合问题及仅 BQ 限制。Anti、服务端与 GE 的结果不可互相替代。

目标项目/区域/运行身份/费用与资源冲突需要确认，已授权只读查询不逐次请示。BQ 数据 US 位置不直接当 Runtime 区域。GE 返回实际数据后再回 Anti 按 PPT Skill 逐页计划确认和 QA。

状态：指令与 v0.2.0 规则已同步；实际部署、GE 注册、云端双源读取及外部用户访问仍待测试。
