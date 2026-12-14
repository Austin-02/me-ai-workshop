# 已归档｜旧版 WP06 AI 场景 Agent 安装到 GE

2026-12-14 归档。该场景已退出当前 workshop；以下 WP06 为历史编号，提示词仅供历史查阅。当前 WP06 已用于 Anti 咨询与 HTML 方案，不属于同一个场景。

当前下午场请使用 [WP06：Anti 咨询与 HTML 方案](../../08-ai-consulting/install-prompt.md)。原实现代码仍保留在 [07-enterprise-agent](../../07-enterprise-agent/README.md)。

---

# WP06-01 安装互动版并注册为组织可见

请把「AI化营销场景识别 · 互动版」部署到我自己的 GCP 项目，注册到我的 Gemini Enterprise，并设为组织内可见：
https://github.com/Austin-02/me-ai-workshop/tree/main/07-enterprise-agent/aidea-scenario-interactive

先读当前工作空间 workshop-context/environment.md。没有记录时，一次确认本次部署 GCP 项目、区域、日常 GE 门户/Engine 和使用范围，自动识别技术 ID 并保存；之后直接复用。需要登录时打开浏览器由我手动完成，成功后继续。

本指令授权你按该目录的 deploy 说明，在我确认的客户项目里部署两个私有 Cloud Run：aidea-scenario-agent 和 aidea-ppt-renderer。给这个客户 GE 运行时的 Discovery Engine 服务账号授予调用 Agent 服务所需的 run.invoker。用本次部署得到的客户 Cloud Run URL 生成 Agent Card，在我的 GE 应用注册自定义 A2A 智能体，并把 sharingConfig.scope 设为 ALL_USERS。Agent Card 使用这次部署的地址；教学环境 data-test-me 上的 Cloud Run（含 revision aidea-scenario-agent-00019-qdx）只作版本对照，不要写成我的后端。

不要设置 MODEL，也不要写成某一个固定的 Gemini 型号。没有设置 MODEL 时，服务只使用这个客户项目自己列出来的 Gemini；某个已列出的型号返回找不到或没有权限时，会再试本项目列表里的下一个。这个项目列不出型号，或列表里没有可用的 Gemini 时，服务会停下并说明需要在本项目开通 Vertex Gemini。只有我明确指定了型号时，才把 MODEL 设成那个值，服务会沿用它。不要把 Cloud Run 换到别的 GCP 项目，也不要跨项目改 IAM 或借用别的项目的 Vertex。不要为了确认型号去调用模型。

部署和注册完成后即停止。不要运行 pytest 或 agent/tests 里的单元测试，不要做对话冒烟，不要检查自由文本能否进入 Top 3 或说明为什么，不要检查卡片或 PPT，也不要反复验证。

把实际项目、区域、服务 URL、Agent Card 所用 URL、GE 应用、Agent ID 和分享范围写到 workshop-context/scenario-agent-deployment-result.md。最终只交付 GE 打开链接、已配置内容和剩余事项。没有做过的检查不要写成通过。
