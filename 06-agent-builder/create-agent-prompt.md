# WP05-01 创建并发布企业经营分析 Agent

请将 me-ecommerce-analysis v0.2.2 及完整 references 封装为「ME 电商经营分析助手」，自动部署到 Agent Runtime 并发布到 Gemini Enterprise：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

读取 workshop-context/environment.md 及导入/分析交接，复用客户已确认的项目、数据、GE 门户和使用范围；缺少目标时一次确认。需要登录时打开浏览器由我手动完成，成功后继续。

本指令授权你创建或复用工程、编写代码、安装依赖、处理兼容性、部署及注册。工程方式由你选择，无需我提供模板、锁文件或工程交接，也不用逐项确认技术方案。正常代码、依赖和部署问题查日志后自动修复；仅缺少权限、许可证、凭证或涉及超出授权/覆盖他人资源时请求必要操作。

配置云端只读 BQ 与 Shopify MCP 实际工具和受控凭证：历史查 BQ，当前查 Shopify，联合需求查两边；明确仅 BQ 时不调用 Shopify，仅 Shopify 时不访问 BQ。按 Skill 保持指标口径和关联正确，不把本地连接当作云端已连接。

部署后先确认 Runtime 能回复一句简单对话，再从客户日常 GE 门户问一个指定商品和期间的联合问题，确认用户可见、可对话且 BQ/MCP 可用。无法操作网页时给出直达链接，让我完成这一步。失败自动定位修复并重测相关步骤，不重复跑整套测试。

保存实际资源、版本、入口和本次检查结果到 workshop-context/agent-deployment-result.md，复用已有调用信息。最终只交付 GE 链接、实际通过内容及剩余事项；未执行的测试不写通过。
