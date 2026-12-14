# 已归档｜旧版 WP06 AI化营销场景识别互动版

[历史安装 Prompt](../prompts/archive/WP06-GE-SCENARIO-INSTALL.md) · [材料与两条路径](aidea-scenario-interactive/README.md) · [完整手册](../prompts/ANTIGRAVITY-PROMPTS.md)

以下为历史实现说明，已退出当前 workshop。当前下午场使用 [WP06：Anti 咨询与 HTML 方案](../08-ai-consulting/install-prompt.md)。

历史流程：客户复制 WP06-01。Antigravity 在客户自己的 GCP 项目部署两个私有 Cloud Run（`aidea-scenario-agent` 和 `aidea-ppt-renderer`），用这次的服务地址生成 Agent Card，注册到客户的 Gemini Enterprise，并把 `sharingConfig.scope` 设为 `ALL_USERS`。

材料在 [aidea-scenario-interactive](aidea-scenario-interactive/README.md)。教学环境 `aidea-scenario-agent-00019-qdx`（`data-test-me`，当时 100% 流量）只说明源码版本，不作为客户共享运行时。

现场交回客户 GE 的打开链接、已配置内容和剩余事项。客户安装不跑 pytest、对话冒烟、Top 3 或卡片/PPT 检查。客户侧端到端尚未验证。

可选路径 B 在 `aidea-scenario-interactive/knowledge-agent-v0.5.2/`：只有文字问答，没有互动表单、规则引擎和 PPT 链路，明确弱于路径 A。
