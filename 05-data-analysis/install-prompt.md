# WP04-01 安装并测试经营分析 Skill

请在当前 Antigravity 工作空间安装或更新完整 me-ecommerce-analysis v0.2.0 及 references：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

读取现有环境记录；本指令授权正常 Skill 安装与只读测试，不重复确认安装计划。保留自定义内容；同版本且完整时跳过重复安装，不重装环境。

先读取当前工作空间 workshop-context/environment.md；若不存在或尚未确认，识别当前账号可访问的候选目标，合并为一次确认：数据/Runtime 目标项目、日常 GE 门户、使用人员或共享范围，以及本次安装、创建教学数据、只读分析与部署授权。无需客户逐项填写技术 ID；GE 尚未确定时标待确认，不阻塞已授权的 BQ 导入。登录账号、控制台当前项目和 CLI 默认项目均不代表已选定目标，不扫描无关项目。确认结果与授权范围保存到该文件，后续新会话直接复用；仅在缺项、变更或实际冲突时补充确认。

在已确认范围内连续执行，不逐次请示命令、SQL、工具选择或部署计划，不重复确认费用。只在人工登录、权限/许可证不足、覆盖不同数据、改变环境、扩大权限/共享或系统级变更时暂停，集中说明客户需完成的最少操作。平台强制审批正常处理，不绕过安全设置。每个阶段给简短进度，运行中约每分钟更新；正常长任务报告任务 ID 和最新状态。无后台任务或等待人工操作时立即说明，同一错误无新条件不重复重试。

复用有效认证；未登录或出现 invalid_grant、invalid_rapt、Reauthentication required 时打开浏览器，由我手动选择账号、验证和授权，成功后验证连接并自动继续。按实际工具区分 CLI 与 ADC；两者均需要时可用 gcloud auth login --update-adc --force。不能自动打开则给出登录链接。不收集密码、验证码或 Token，不搜索其他凭证及终端历史；权限不足单独报告，不靠反复登录解决。

读取 workshop-context/bigquery-import-result.md，核对其实际成功目标与当前 environment.md 一致，再测试 BQ 经营概览及最近完整月环比；记录缺失、失败或环境不一致时报告，不猜项目、不重新导入。数据表与查询作业项目都明确指定。默认此次仅 BQ，不检查或调用 Shopify；另有问题时按需求选择 BQ、Shopify 或联合分析，Shopify-only 不依赖 BQ 导入。

直接执行授权只读查询，合并必要 SQL，复用连接和已加载工具 schema；使用现有 CLI/SDK，不为提速切换环境，不跳过协议必需初始化。按数据字典解释指标，折扣不得当退款。联合查询核验商品及变体唯一映射、历史期间与实时查询时间；未匹配或歧义明确列出，静态库存覆盖估算不等于确定无断货风险。

保存 workshop-context/business-analysis-result.md，联合任务另保存 combined-analysis-result.md：环境修订、来源、期间、币种、SQL/Job ID、工具调用证据及安装/BQ/Shopify/联合各项真实状态，未执行项单列。最终集中交付结论与证据摘要，不打印大段中间 JSON。
