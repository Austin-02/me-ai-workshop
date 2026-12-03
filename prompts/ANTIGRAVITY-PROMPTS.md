# Antigravity 实战完整 Prompt 手册

版本 V0.2 · 2026-12-03 · 内部研发版本；各环节实际通过范围分别标注，提速与双源修订待复测。
按照 WP01 → WP02 → WP03 → WP04 → WP05 顺序，学员只在 Antigravity 中粘贴对应指令。各 WP 保留教学边界，内部连续执行；后续通过工作空间交接文件衔接。BQ-only 不依赖 Shopify；需要当前状态或联合分析时使用已连接 Shopify。

## WP01｜安装与体验 ME PPT Skill

状态：指定来源已确认，指令已归档，待 Antigravity 实测和外部使用授权。

### WP01-01 安装指令

请安装或更新 aidea-ppt-me，来源 https://github.com/stephenzzf/skill_aidea-ppt-mebrand。目标固定为已审查 commit ef7ba76c015b3e40b5b92102a394f0790ee250ad（v0.3.0），不自动跟随 main 更新。

本指令授权在已确认的 Skill 目录内下载指定版本、安装项目依赖、创建专用虚拟环境及运行安装检查，无需重复确认。系统级安装、变更目标目录、处理本地修改或修改全局配置前，统一提出具体方案供我确认。平台强制权限审批正常处理，不更改安全设置或申请宽泛授权。

1. 合并检查：定位 Antigravity 实际使用的 Skill 目录及发现机制，区分首次安装与已有版本更新；一次性检查来源、版本、Git 状态、本地修改和依赖。读取目标版本 README.md、SKILL.md、package.json、锁文件、requirements.txt 及必要脚本，遵守适用要求。复用本轮已有检查结果，不重复读取或逐条探测；工具支持时使用工作目录参数，不反复用 cd 拼接命令。不要照搬其他工具的 Skill 路径。
2. 首次安装：获取并核验指定 commit。已有安装：若已是指定版本且依赖可用，跳过重复更新；否则仅快进至指定 commit，不以可变化的 origin/main 为最终目标。存在本地修改时，先汇总差异并确认保留方案，将原文件和补丁备份至技能发现目录之外并核验，再以可恢复方式保存修改。禁止强制覆盖、reset --hard 或清除已有 stash。来源不一致、非快进或发生冲突时停止报告；不盲目恢复失效配置。
3. 依赖安装：按上游要求执行 npm ci。先检查锁定 Python 依赖的版本兼容要求，再使用兼容的现有解释器创建专用虚拟环境并安装 requirements.txt。创建 venv 不会升级 Python，不默认 Python 3.9 或任意 Python 3 都可用。无兼容解释器、现有 venv 损坏或安装失败时，汇总错误及解决方案，不反复搜索路径、不擅自升级系统或降低锁定版本。
4. 后续调用：按上游支持方式配置解释器，使后续 Skill 调用也能使用该虚拟环境；只在本次命令临时设置 AIDEA_PPT_PYTHON 不代表配置完成。需要改全局配置时先确认；无法持久配置时说明每次调用所需设置。
5. 验收与报告：运行 npm run check，记录退出码、实际依赖版本及与锁定版本的差异、警告和缺失项。报告路径、commit、备份位置、解释器配置、Antigravity 实际识别/调用状态及重载方法；仅文件存在不能宣称已识别。若不支持仅验证调用而不生成 PPT，则将调用测试标为待执行。本步骤不生成 PPT，也不运行会产生候选 PPTX 的测试；失败时统一报告具体阻塞，不虚构成功。

安装检查不等于 PPT 生成及渲染验收；任何新 PPT（含测试稿）须先由学员确认逐页方案。

### WP01-02 生成测试稿

请调用已安装的 aidea-ppt-me，为 ME Workshop 生成 2–3 页可编辑的 16:9 PPTX 测试稿，受众为企业管理层，视觉风格标准 ME2026，使用模式 talk。

素材：虚拟服装零售商希望了解销售趋势和商品库存问题；本测试不使用真实经营数据，不编造指标。请先给出逐页内容与配图/原生对象计划（可不配图），等待我明确确认后再生成。确认后完成输出及 QA，报告文件路径、页数、可编辑性检查、字体/渲染问题和未执行的检查项。若无法调用 Skill 或运行环境不完整，直接报告原因。

## WP02｜连接 ME Shopify 远程 MCP 并查询商品

状态：2026-12-03 远程协议、Bearer 认证、服务端商品/变体读取已验证；用户确认 Anti 连接成功。密钥填写入口统一为下方 WP02-01 的单个字段，不在模块文档重复维护。填入后才是信息齐全的连接指令；新版完整指令的干净环境首次体验、客户端逐项查询、库存、并发及 GE 仍待验收。

### WP02-01 远程连接与首次查询

**维护者填写位置：下方“服务访问密钥”一行。整份指令只需填写这一处，不修改认证方式或其他内容。填写后，将本节从“请自动”开始至末尾的完整指令提供给客户复制到 Anti。填入真实值之前，本节仍为模板。平台强制权限确认或刷新可能需要点击。**

请自动为当前 Antigravity 配置 ME Shopify 远程 MCP，并完成只读商品查询。

连接信息：
- 服务名：me-shopify
- MCP 端点：https://shopify-mcp-gy3i.onrender.com/mcp
- 协议：Streamable HTTP
- 服务访问密钥：NdfTQh_PSY02r4uRFBYuNa4bAqFKc5rvHF4f9FS2Mgw
- 认证方式：将上一行密钥加上 Bearer 前缀，作为 Authorization 请求头
- 目标店铺：meet-wear-me.myshopify.com

本指令授权你备份并修改当前 Anti 实际加载的 MCP 配置，仅新增或更新 me-shopify，保留其他服务器。无需重复确认安装计划，不需要创建 Shopify App、索取 Shopify Client Secret、克隆源码或安装本地 MCP 服务。

请自动完成：
1. 定位当前版本实际加载的 mcp_config.json，备份后合并 me-shopify 条目：serverUrl 为上述 MCP 端点，headers.Authorization 为 Bearer 加空格再加上述密钥；enabledTools 仅包含 shopify_list_stores、shopify_graphql_query、shopify_graphql_introspect。文件为空时初始化合法 JSON；已有配置损坏或同名条目指向其他服务时报告冲突，不覆盖其他内容。密钥仍是待填标记时停止，不把标记写进生效配置。
2. 自动重新加载服务器。如果必须由我点击刷新或新建对话，只提示该必要操作；保留已完成配置，不要求我编辑 JSON。终端请求成功不能代替 Anti 原生工具调用成功。
3. 调用 shopify_list_stores 核对店铺，再用 shopify_graphql_query 查询 5 件 ACTIVE 商品的名称、实际变体价格和币种；选其中一件分页读取全部变体 ID、颜色和尺码，未配置的选项注明缺失。
4. 报告配置路径、Anti 加载状态、实际查询结果及耗时。错误按服务认证、Shopify 上游授权或客户端加载分别报告，不反复安装或无限重试。

仅执行普通只读查询，不修改商品、订单、客户或库存，不运行批量导出、取消任务或 Mutation，不回显密钥，不提交本机配置到 Git。

### WP02-02 后续查询体验

请调用已连接的 me-shopify MCP，核对店铺为 meet-wear-me.myshopify.com，查询 5 件 ACTIVE 商品的名称、变体价格和币种，再选择其中一件查询全部变体的原始 ID、颜色与尺码。未配置的选项注明缺失；注明查询时间及工具来源。仅查询，不执行写入、批量导出或取消任务；连接失败时如实报告。

## WP03｜将虚拟经营数据导入 BigQuery

状态：用户已提供实际入仓与 SQL 校验通过的作业报告。2026-12-03 修订连续执行、浏览器人工登录和交接规则；本修订版完整客户体验待复测。

### WP03-01 数据导入指令

请将以下目录的五张 Shopify 模拟经营 CSV 导入 BigQuery：
https://github.com/Austin-02/me-ai-workshop/tree/main/03-demo-data

读取 README 和数据字典，按字段类型与口径建表、加载并校验。
每家公司使用会前分配的独立项目；目标 Project、Dataset、区域已由我明确指定或确认时直接按该范围执行，未确定时一次性确认。确认后连续完成新教学表加载和全部校验，不逐表请示。权限不足、目标冲突或已有表时停止，不覆盖、不追加，也不自行换项目。

复用当前有效认证，不主动重复登录。若未登录、会话失效或出现 invalid_grant / invalid_rapt / Reauthentication required，立即发起浏览器登录，等待我手动选择账号、完成验证和授权；成功后验证连接并自动继续，不再询问是否继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。浏览器不能自动打开时给出登录链接。不收集密码、验证码、Token，不搜索其他凭证或终端历史；权限不足与认证失效分开报告，不通过反复登录解决权限问题。

复用现有成功交接与连接，不为再次运行而重导；合并环境检查和 SQL 校验，独立任务在实际工具支持时批量执行，遵守网络审批，不试图绕过沙箱。本地文件检查不能当入仓成功。仅输出阶段进度和最终校验摘要，SQL、Load/Query Job ID 放附录。

完成或失败都保存 workshop-context/bigquery-import-result.md：状态、账号及连接方式（不含凭证）、项目、数据集、区域、完整表名、实际行数、作业 ID、校验结果、异常和时间；保留旧记录并明确最新状态，未执行项如实注明。实际 BQ 加载及校验全部通过才标 PASS；输出文件绝对路径供下一新会话读取。

## WP04｜安装并使用电商经营分析 Skill

状态：v0.2.0 源码已加入按需求选择 BQ / Shopify / 联合查询及提速规则。此前仅确认旧版文件已安装；新版运行、联合分析正确性与耗时需实测，不能将规则归档当作运行通过。

### WP04-01 安装并测试经营分析 Skill

请在当前 Antigravity 工作空间安装或更新 me-ecommerce-analysis v0.2.0：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

读取并安装完整 Skill 及 references，保留自定义内容；已是同版本且完整时跳过重复安装。批量检查必要文件和依赖，不重装环境或反复检查已确认信息。

随后调用 Skill，先读取 workshop-context/bigquery-import-result.md，直接使用其中实际导入成功的 BQ 目标；缺失或失败时报告，不猜项目、不重新导入。此次默认测试仅 BQ 经营概览及最近完整月环比；如果我同时提出其他分析问题，按 Skill 选择 BQ、Shopify 或联合查询；明确仅 BQ 时不要检查或调用 Shopify。

复用当前有效认证，不主动重复登录。若未登录、会话失效或出现 invalid_grant / invalid_rapt / Reauthentication required，立即发起浏览器登录，等待我手动选择账号、完成验证和授权；成功后验证连接并自动继续，不再询问是否继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。浏览器不能自动打开时给出登录链接。不收集密码、验证码、Token，不搜索其他凭证或终端历史；权限不足与认证失效分开报告，不通过反复登录解决权限问题。

已授权范围内的只读查询直接执行，不逐次确认 SQL、商品清单或工具选择。复用工作空间交接和已验证连接，合并必要查询，不重复安装、导入、扫描项目或探测协议；优先使用已可用的 CLI/SDK，必要时用一次脚本编排，不为提速临时切换环境。遵守平台网络与权限审批，不绕过沙箱。中间只给简短进度或必要异常，最终集中给结果、来源、SQL/Job ID。

将实际结果保存到 workshop-context/business-analysis-result.md，分别注明安装识别、BQ、Shopify 和联合测试状态；未执行项标未执行，报告实际来源、期间、币种及必要查询证据。涉及联合分析时按 Skill 核验商品/变体唯一关联，不能用教学 ID 直接当 Shopify ID，也不推断未查到的库存。

### WP04-02 日常经营分析

请使用已安装的 me-ecommerce-analysis 分析我提出的经营问题，按需求选择数据源；直接执行已授权范围内的只读分析并交付结果。明确“仅 BQ”时不调用 Shopify。复用交接文件与连接，不重新安装或导入；需要 GCP 重新认证时打开浏览器等待我手动登录，完成后继续。

## WP05｜在 Anti 创建 Agent，发布至 GE 并输出 PPT

状态：目标为 BQ＋Shopify 双数据源 Agent，按用户问题选择工具。2026-12-03 同步 v0.2.0 规则及连续执行方式；云端部署、GE 注册、外部用户访问与联合分析待实测。技术权限见 [清单](../06-agent-builder/authorization-checklist.md)。

### WP05-01 创建并发布企业经营分析 Agent

请读取当前已安装的 me-ecommerce-analysis v0.2.0 及全部 references，将其封装为「ME 电商经营分析助手」：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

先读取 workshop-context/bigquery-import-result.md、business-analysis-result.md，以及已有的 combined-analysis-result.md 或映射文件。复用本企业已确认的 BQ 目标、Shopify 远程服务和测试证据；只在当前授权范围核验必要条件，不依赖旧会话记忆或扫描其他企业项目。

复用当前有效认证，不主动重复登录。若未登录、会话失效或出现 invalid_grant / invalid_rapt / Reauthentication required，立即发起浏览器登录，等待我手动选择账号、完成验证和授权；成功后验证连接并自动继续，不再询问是否继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。浏览器不能自动打开时给出登录链接。不收集密码、验证码、Token，不搜索其他凭证或终端历史；权限不足与认证失效分开报告，不通过反复登录解决权限问题。

使用当前已准备的 Google Agents CLI / ADK 创建 Agent，配置 BQ 只读工具及云端可访问的 Shopify MCP/API 工具；让 Agent 按用户问题选择数据源，用户要求仅 BQ 时不调用 Shopify。安装缺失、云端认证或远程工具不可用时报告阻塞，不把 Anti 本机已连接当作云端已连接。密钥配置独立于 Skill/提示词，使用云端授权身份与受控凭据，不上传本地 ADC、refresh_token 或整个 MCP 配置。

已授权范围内的只读查询直接执行，不逐次确认 SQL、商品清单或工具选择。复用工作空间交接和已验证连接，合并必要查询，不重复安装、导入、扫描项目或探测协议；优先使用已可用的 CLI/SDK，必要时用一次脚本编排，不为提速临时切换环境。遵守平台网络与权限审批，不绕过沙箱。中间只给简短进度或必要异常，最终集中给结果、来源、SQL/Job ID。

目标项目、GE 应用、部署区域、运行身份、数据范围与费用影响一次性给我确认；已确认的同一计划无需再次审批。BQ 数据位置不自动当 Runtime 区域。确认后连续完成 Agent Runtime 部署、GE 注册与验证，已有资源不覆盖，权限不足不扩权。

分别实际验证 BQ-only、Shopify-only、联合问题与明确仅 BQ 的调用边界；联合测试核验变体匹配、历史期间与当前查询时间。任何一项缺失单列，不把 BQ 通过或本地 HTTP 成功当作 GE 双源通过。GE 最终用户需要登录时由用户手动完成。

输出入口与验收摘要，保存 workshop-context/agent-deployment-result.md（资源 ID、版本、目标、运行身份、每项状态和实际证据，不含密钥）。

### WP05-02 经营分析报告 PPT 指令

请调用 aidea-ppt-me，将我从 GE 经营分析 Agent 获取并提供的已核验分析结果制作成 5–8 页可编辑 PPTX（标准 ME2026 / report），面向企业管理层。

按实际结果覆盖经营概况、趋势、商品、客户/库存发现、待验证假设及行动建议；支持 BQ 单源或 BQ＋Shopify 联合结果，分别注明来源、模拟数据属性、历史期间、实时查询时间、币种、指标口径及匹配缺失。不要为凑双源而重新查数，不编造 CVR、ROAS、利润或因果结论。

先给出逐页内容与图表/配图计划，等待我确认后生成并 QA。只读数据整理不逐步请示；上下文无实际分析结果时明确要求提供，不用假数据代替。

---

维护说明：本手册汇总已归档指令及明确标识的草案；不是学员发布版本。禁止使用占位项冒充可运行指令。完成后统一同步模块原文、版本和测试状态。
