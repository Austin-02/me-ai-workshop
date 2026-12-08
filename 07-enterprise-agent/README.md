# WP06｜AI化营销场景识别互动版

[安装 Prompt](install-prompt.md) · [材料与两条路径](aidea-scenario-interactive/README.md) · [完整手册](../prompts/ANTIGRAVITY-PROMPTS.md)

客户复制 WP06-01。Antigravity 在客户自己的 GCP 项目部署私有 Cloud Run（`aidea-scenario-agent`，方案或 PPT 需要时加上 ppt-renderer），用这次的服务地址生成 Agent Card，注册到客户的 Gemini Enterprise，并把 `sharingConfig.scope` 设为 `ALL_USERS`。

材料在 [aidea-scenario-interactive](aidea-scenario-interactive/README.md)。教学环境 `aidea-scenario-agent-00019-qdx`（`data-test-me`，当时 100% 流量）只说明源码版本，不作为客户共享运行时。

现场交回客户 GE 的打开链接。最小检查是自由文本进入 Top 3 和原因说明；卡片与 PPT 已可用时一并确认。客户侧端到端尚未验证。

可选路径 B 在 `aidea-scenario-interactive/knowledge-agent-v0.5.2/`：只有文字问答，没有互动表单、规则引擎和 PPT 链路，明确弱于路径 A。
