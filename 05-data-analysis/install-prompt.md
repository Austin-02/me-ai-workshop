# WP04-01 安装并测试经营分析 Skill

2026-12-03 · v0.2.0 · 连续只读执行、按需双源、浏览器人工登录；修订版待实测。

请在当前 Antigravity 工作空间安装或更新 me-ecommerce-analysis v0.2.0：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

读取并安装完整 Skill 及 references，保留自定义内容；已是同版本且完整时跳过重复安装。批量检查必要文件和依赖，不重装环境或反复检查已确认信息。

随后调用 Skill，先读取 workshop-context/bigquery-import-result.md，直接使用其中实际导入成功的 BQ 目标；缺失或失败时报告，不猜项目、不重新导入。此次默认测试仅 BQ 经营概览及最近完整月环比；如果我同时提出其他分析问题，按 Skill 选择 BQ、Shopify 或联合查询；明确仅 BQ 时不要检查或调用 Shopify。

复用当前有效认证，不主动重复登录。若未登录、会话失效或出现 invalid_grant / invalid_rapt / Reauthentication required，立即发起浏览器登录，等待我手动选择账号、完成验证和授权；成功后验证连接并自动继续，不再询问是否继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。浏览器不能自动打开时给出登录链接。不收集密码、验证码、Token，不搜索其他凭证或终端历史；权限不足与认证失效分开报告，不通过反复登录解决权限问题。

已授权范围内的只读查询直接执行，不逐次确认 SQL、商品清单或工具选择。复用工作空间交接和已验证连接，合并必要查询，不重复安装、导入、扫描项目或探测协议；优先使用已可用的 CLI/SDK，必要时用一次脚本编排，不为提速临时切换环境。遵守平台网络与权限审批，不绕过沙箱。中间只给简短进度或必要异常，最终集中给结果、来源、SQL/Job ID。

将实际结果保存到 workshop-context/business-analysis-result.md，分别注明安装识别、BQ、Shopify 和联合测试状态；未执行项标未执行，报告实际来源、期间、币种及必要查询证据。涉及联合分析时按 Skill 核验商品/变体唯一关联，不能用教学 ID 直接当 Shopify ID，也不推断未查到的库存。
