# WP04-01 安装并使用经营分析 Skill

请在当前 Antigravity 工作空间安装或更新完整 me-ecommerce-analysis v0.2.1 及 references：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

正常 Skill 安装与只读使用由本指令授权，不再确认安装计划；保留自定义内容，同版本且完整时跳过重装。

先读 workshop-context/environment.md，再核对 bigquery-import-result.md 中实际成功的 BQ 目标与当前环境一致。缺失目标时合并一次确认，不猜默认项目、不扫描其他企业项目、不自动重导。云端项目与查询作业项目显式指定。认证失效时打开浏览器，由我手动登录后自动继续；权限不足集中报告，不反复登录或自动换项目。

默认完成一次仅 BQ 的经营概览；用户另有问题时直接回答该问题，不额外运行默认概览。只查询问题所需字段及期间，按 Skill 选择 BQ、Shopify MCP 或联合查询；明确仅 BQ 时不检查或调用 Shopify，仅 Shopify 时不依赖 BQ 导入。

直接执行已授权只读分析，复用现有 CLI/SDK、连接及工具 schema，不逐次请示 SQL/商品清单，不重复安装或探测协议。客户现场不跑整套回归，不为报告追加查询。结合现有结果核对同期间商品与变体销量/金额一致，订单数去重，折扣不是退款；联合映射缺失如实说明，库存覆盖估算注明假设。

失败时只定位最早失败点并重测受影响步骤，无新条件不反复重试。给简短进度与最终结论；已有 Job ID、工具/时间及必要来源自动写入 workshop-context/business-analysis-result.md，联合问题另写 combined-analysis-result.md。只记录本次实际使用的数据源及状态，不为凑齐测试额外调用其他来源，不生成长篇审计报告。
