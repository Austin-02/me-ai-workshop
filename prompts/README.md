# Antigravity 实战 Prompt 中心

[打开完整 Prompt 手册 V0.9.1](ANTIGRAVITY-PROMPTS.md)

客户在 Anti 复制对应任务即可。使用同一工作空间，各任务可开新会话；环境在首次需要时确认一次，后续复用。Anti 自主实现与排错，不要求工程模板，不逐项确认技术方案。

当前工作包连续编号为 WP01–WP06；WP00 为按需环境准备，WP03 可选。目录前缀沿用已有路径，不等同于工作包编号。

| 工作包 | 目标 |
|---|---|
| WP00（可提前执行） | 确认客户云项目、GE 门户和使用范围 |
| WP01 | 安装 PPT Skill，确认方案后生成 PPT |
| WP02 | 导入 BQ 教学数据并校验 |
| WP03（可选） | 接入 Shopify MCP 并查询；跳过不影响 BQ 分析与 Agent 创建 |
| WP04 | 安装分析 Skill，按问题选择 BQ/MCP |
| WP05 | 选择 BQ、Shopify MCP 或双源创建 Agent，部署到 Runtime 并发布 GE；单源可用 |
| WP06（下午场） | [安装 aidea-ai-consulting 到 Anti](../08-ai-consulting/install-prompt.md)，直接咨询并交付 HTML 方案 |

客户侧仅保留必要登录、授权、数据保护和结果检查。详细指标规则留在 Skill；技术参考与扩展验收不是现场执行门槛。工程、依赖和兼容性由 Anti 解决，失败时按实际问题排查。

本次手册长度减少约59%，WP05 减少约55%，见[精简记录](../08-testing/2026-12-04-prompt-simplification.md)。文字缩短不等于已证明提速或保证零错误；各环节实际结果见[测试日志](../08-testing/README.md)，新版完整客户流程待实测。

维护时同步集中手册与模块 Prompt；只记录真实结果，不把静态检查当平台运行通过。更新 GitHub 不会自动修改用户已安装 Skill 或现有云端 Agent。

## WP00-02 可选本地增强

[上下文查看器与客户端简体中文](../00-environment/context-viewer-prompt.md)：复制该指令到 Anti 执行；不需要 GCP，不阻塞其他工作包。持久安装、当前窗口加载和中文配置分别报告，实际客户端待测。

## 下午场 HTML 方案

新增 [WP06 安装与使用提示词](../08-ai-consulting/install-prompt.md)，与集中手册中的 WP06-01 / WP06-02 同步。模块位于 `08-ai-consulting/`，原 `08-testing/` 保留。原版咨询流程据用户反馈已测试；新 HTML 渲染器的本地检查与 Anti 实际运行状态分别记录。

## 历史资料

[旧版 WP06：AI 场景 Agent 安装到 GE](archive/WP06-GE-SCENARIO-INSTALL.md) 已归档，其编号仅供历史查阅；当前 WP06 为上方 Anti 咨询与 HTML 方案。
