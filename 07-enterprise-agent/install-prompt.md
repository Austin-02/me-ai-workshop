# WP06-01 安装互动版并注册为组织可见

请把「AI化营销场景识别 · 互动版」部署到我自己的 GCP 项目，注册到我的 Gemini Enterprise，并设为组织内可见：
https://github.com/Austin-02/me-ai-workshop/tree/main/07-enterprise-agent/aidea-scenario-interactive

先读当前工作空间 workshop-context/environment.md。没有记录时，一次确认本次部署 GCP 项目、区域、日常 GE 门户/Engine 和使用范围，自动识别技术 ID 并保存；之后直接复用。需要登录时打开浏览器由我手动完成，成功后继续。

本指令授权你按该目录的 deploy 说明，在我确认的客户项目里部署私有 Cloud Run：aidea-scenario-agent，以及方案或 PPT 需要的 ppt-renderer。给这个客户 GE 运行时的 Discovery Engine 服务账号授予调用 Agent 服务所需的 run.invoker。用本次部署得到的客户 Cloud Run URL 生成 Agent Card，在我的 GE 应用注册自定义 A2A 智能体，并把 sharingConfig.scope 设为 ALL_USERS。Agent Card 使用这次部署的地址；教学环境 data-test-me 上的 Cloud Run（含 revision aidea-scenario-agent-00019-qdx）只作版本对照，不要写成我的后端。

部署后做最小冒烟：自由文本能进入 Top 3，并能说明为什么；卡片或 PPT 链路若已可用，一并确认。无法操作网页时给出 GE 打开链接，由我完成这一步。失败时查日志修复相关步骤，不重复整套测试。

把实际项目、区域、服务 URL、Agent Card 所用 URL、GE 应用、Agent ID、分享范围和本次检查写到 workshop-context/scenario-agent-deployment-result.md。最终只交付 GE 打开链接、已配置内容和剩余事项；没做的检查不要写成通过。
