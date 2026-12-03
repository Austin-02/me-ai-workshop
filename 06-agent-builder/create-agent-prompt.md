# WP05-01 创建并发布企业经营分析 Agent

2026-12-03 · 复用 Skill v0.2.0；双源云端及 GE 待实测。

请读取当前已安装的 me-ecommerce-analysis v0.2.0 及全部 references，将其封装为「ME 电商经营分析助手」：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

先读取 workshop-context/bigquery-import-result.md、business-analysis-result.md，以及已有的 combined-analysis-result.md 或映射文件。复用本企业已确认的 BQ 目标、Shopify 远程服务和测试证据；只在当前授权范围核验必要条件，不依赖旧会话记忆或扫描其他企业项目。

复用当前有效认证，不主动重复登录。若未登录、会话失效或出现 invalid_grant / invalid_rapt / Reauthentication required，立即发起浏览器登录，等待我手动选择账号、完成验证和授权；成功后验证连接并自动继续，不再询问是否继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。浏览器不能自动打开时给出登录链接。不收集密码、验证码、Token，不搜索其他凭证或终端历史；权限不足与认证失效分开报告，不通过反复登录解决权限问题。

使用当前已准备的 Google Agents CLI / ADK 创建 Agent，配置 BQ 只读工具及云端可访问的 Shopify MCP/API 工具；让 Agent 按用户问题选择数据源，用户要求仅 BQ 时不调用 Shopify。安装缺失、云端认证或远程工具不可用时报告阻塞，不把 Anti 本机已连接当作云端已连接。密钥配置独立于 Skill/提示词，使用云端授权身份与受控凭据，不上传本地 ADC、refresh_token 或整个 MCP 配置。

已授权范围内的只读查询直接执行，不逐次确认 SQL、商品清单或工具选择。复用工作空间交接和已验证连接，合并必要查询，不重复安装、导入、扫描项目或探测协议；优先使用已可用的 CLI/SDK，必要时用一次脚本编排，不为提速临时切换环境。遵守平台网络与权限审批，不绕过沙箱。中间只给简短进度或必要异常，最终集中给结果、来源、SQL/Job ID。

目标项目、GE 应用、部署区域、运行身份、数据范围与费用影响一次性给我确认；已确认的同一计划无需再次审批。BQ 数据位置不自动当 Runtime 区域。确认后连续完成 Agent Runtime 部署、GE 注册与验证，已有资源不覆盖，权限不足不扩权。

分别实际验证 BQ-only、Shopify-only、联合问题与明确仅 BQ 的调用边界；联合测试核验变体匹配、历史期间与当前查询时间。任何一项缺失单列，不把 BQ 通过或本地 HTTP 成功当作 GE 双源通过。GE 最终用户需要登录时由用户手动完成。

输出入口与验收摘要，保存 workshop-context/agent-deployment-result.md（资源 ID、版本、目标、运行身份、每项状态和实际证据，不含密钥）。
