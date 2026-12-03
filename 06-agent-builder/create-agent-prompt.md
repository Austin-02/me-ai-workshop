# WP05-01 创建并发布企业经营分析 Agent

2026-12-03 修订。当前 Skill v0.1.0 仅覆盖 BQ；登录与文件交接已明确，实际部署/GE 验证待完成。Shopify 联合分析另行补充。

请读取当前工作空间已安装的 ME 电商经营分析 Skill（me-ecommerce-analysis）及 references，源码：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

先读取 workshop-context/bigquery-import-result.md 和 workshop-context/business-analysis-result.md，核验实际导入、BQ 分析测试均已通过，取得确认的项目、数据集、区域及五张完整表名。缺失或失败时停止并说明前置条件，不依赖旧会话记忆、猜测默认项目或重新扫描其他公司项目。

如 Google Cloud 未登录、会话失效，或出现 invalid_grant、invalid_rapt、Reauthentication required，立即停止依赖认证的操作，发起浏览器登录，让我手动选账号并完成授权后再继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。若无法自动打开浏览器，给出登录链接；不索取密码、验证码或 Token，不在后台等待密码，不搜索其他凭证或终端历史。登录后验证账号和目标项目权限；权限不足则停止并说明缺项，不自动切换项目或扩权。

使用当前可用的 Google Agents CLI 和 ADK，将 Skill 能力封装为「ME 电商经营分析助手」，绑定已确认的 BQ 数据范围及只读查询工具，并完成实际分析测试。当前 Skill v0.1.0 仅覆盖 BQ；此指令的通过不代表 Shopify 联合分析完成，不能虚构双数据源接入。

仅在本企业获批项目内发现部署资源及可访问 GE 应用；向我确认部署项目、区域、GE 应用、运行身份、数据范围及计划后，部署到 Agent Runtime 并注册 GE。BQ 数据集 US 是数据位置，不直接作为 Runtime 部署区域；按实际服务可用区域和组织要求确认。缺少权限、工具或应用时报告，不擅自新建 GE 应用、扩权或覆盖现有资源。

云端使用获授权的运行身份，不上传用户本地 ADC、refresh_token 或其他登录凭证。验证部署后的 BQ 查询、GE 注册状态及实际用户访问，返回 GE 入口；无法执行的检查单独标明。将实际资源 ID、版本、应用、入口、运行身份及验证状态保存至 workshop-context/agent-deployment-result.md，不含凭证。
