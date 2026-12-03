# Antigravity 实战完整 Prompt 手册

版本 V0.1 · 2026-11-25 · 内部研发草案（并非正式发布或通过实测）。
按照 WP01 → WP02 → WP03 → WP04 → WP05 顺序，学员只在 Antigravity 中粘贴对应指令。每项通过实际运行核验后再进入依赖该项的任务；Shopify MCP 独立于 BQ 分析链路。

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

状态：2026-12-03 用户提供实际导入与 BQ SQL 校验报告，包含 DDL、五次加载及五组校验 Job ID，结果与基准一致。此前认证预检中止记录仍保留为历史；本次实际执行已通过。原始证据位于用户工作空间交接文件，未独立登录其 GCP 复核。以下指令新增浏览器手动登录及新会话交接，修订版首次完整体验待复测。

### WP03-01 数据导入指令

请将以下目录的五张 Shopify 模拟经营数据表导入 BigQuery：
https://github.com/Austin-02/me-ai-workshop/tree/main/03-demo-data

读取 README.md、data_dictionary.md 和五张 CSV，按数据字典建表、处理空值并使用 variant_id 关联变体，金额使用规定的 NUMERIC 类型。

如 Google Cloud 未登录、会话失效，或出现 invalid_grant、invalid_rapt、Reauthentication required，立即停止依赖认证的操作，发起浏览器登录，让我手动选账号并完成授权后再继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。若无法自动打开浏览器，给出登录链接；不索取密码、验证码或 Token，不在后台等待密码，不搜索其他凭证或终端历史。登录后验证账号和目标项目权限；权限不足则停止并说明缺项，不自动切换项目或扩权。

每家公司使用会前分配的独立项目。先让我确认目标 Project、Dataset、区域及导入计划，再建表加载；不要根据默认配置或名称猜测项目，不扫描其他公司项目。目标表已存在或权限不足时停止，不覆盖、不追加，不自动重导；如本工作空间已有成功导入记录，先核验并报告，避免重复导入。

加载完成后，使用实际 BQ SQL 按 README 核对五表行数、销量、金额、主外键、订单与明细金额、库存平衡及月度销量。报告实际结果、SQL 和 Load/Query Job ID；本地 CSV 预检查不能冒充入仓通过。

无论成功或失败，将本轮真实结果保存至当前工作空间 workshop-context/bigquery-import-result.md（不是 GitHub），包括状态、账号与连接方式（不含凭证）、Project ID、Dataset ID、区域、五张完整表名、实际行数、加载及校验 Job ID、校验摘要、异常及完成时间。已有文件先保留旧记录，明确当前状态；失败时未执行项注明“未执行”，不能沿用旧的成功状态。最后输出文件的绝对路径，供同一工作空间的新会话读取。仅实际加载与校验全部通过时标记 PASS。

## WP04｜安装电商经营分析 Skill

状态：用户报告 v0.1.0 Skill 文件已安装；BQ 实际分析尚待完成。本次先验证仅 BQ 模式。登录与交接指令已修订，Shopify 联合分析规则仍待单独实现和验收。

### WP04-01 安装并测试经营分析 Skill

请在当前 Antigravity 工作空间安装并测试 ME 电商经营分析 Skill（me-ecommerce-analysis）：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

先读取当前工作空间 workshop-context/bigquery-import-result.md，取得上一环节实际导入的 Project、Dataset、区域、表名和执行状态。仅当记录为实际导入及校验通过时继续；文件缺失、仍为失败/未确认或无实际表名时，报告需要先完成数据导入，不猜测项目，不跨项目扫描，也不重新导入。账号或数据目标与本轮分配不符时先确认。

如 Google Cloud 未登录、会话失效，或出现 invalid_grant、invalid_rapt、Reauthentication required，立即停止依赖认证的操作，发起浏览器登录，让我手动选账号并完成授权后再继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。若无法自动打开浏览器，给出登录链接；不索取密码、验证码或 Token，不在后台等待密码，不搜索其他凭证或终端历史。登录后验证账号和目标项目权限；权限不足则停止并说明缺项，不自动切换项目或扩权。

检查 Skill 源码及 references，按当前 Anti 支持的目录安装完整技能，保留自定义内容；已经安装同一版本且文件完整时跳过重复安装。将交接文件内已确认的数据范围用于本次调用，核验五表结构、期间和币种后，实际仅查询 BQ 经营概览：净销售额、订单数、销量、客单价、购买人数；暂不调用 Shopify。

报告安装路径和版本、识别/调用状态、实际 SQL、结果、Job ID（可取得时）及异常。将结果保存到 workshop-context/business-analysis-result.md，包含数据来源、期间、币种和测试状态，供新会话复用；不保存凭证。Skill 文件安装成功不等于查询通过。

## WP05｜在 Anti 创建 Agent，发布至 GE 并输出 PPT

状态：未部署、未实测。依赖真实入仓及 WP04 BQ 分析通过；以下修订浏览器手动登录和跨会话交接。当前 Skill v0.1.0 仅覆盖 BQ，双数据源分析与云端 Shopify 接入待补充，不能以 BQ Agent 通过替代最终联合分析验收。技术权限见 [清单](../06-agent-builder/authorization-checklist.md)。

### WP05-01 创建并发布企业经营分析 Agent

请读取当前工作空间已安装的 ME 电商经营分析 Skill（me-ecommerce-analysis）及 references，源码：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

先读取 workshop-context/bigquery-import-result.md 和 workshop-context/business-analysis-result.md，核验实际导入、BQ 分析测试均已通过，取得确认的项目、数据集、区域及五张完整表名。缺失或失败时停止并说明前置条件，不依赖旧会话记忆、猜测默认项目或重新扫描其他公司项目。

如 Google Cloud 未登录、会话失效，或出现 invalid_grant、invalid_rapt、Reauthentication required，立即停止依赖认证的操作，发起浏览器登录，让我手动选账号并完成授权后再继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。若无法自动打开浏览器，给出登录链接；不索取密码、验证码或 Token，不在后台等待密码，不搜索其他凭证或终端历史。登录后验证账号和目标项目权限；权限不足则停止并说明缺项，不自动切换项目或扩权。

使用当前可用的 Google Agents CLI 和 ADK，将 Skill 能力封装为「ME 电商经营分析助手」，绑定已确认的 BQ 数据范围及只读查询工具，并完成实际分析测试。当前 Skill v0.1.0 仅覆盖 BQ；此指令的通过不代表 Shopify 联合分析完成，不能虚构双数据源接入。

仅在本企业获批项目内发现部署资源及可访问 GE 应用；向我确认部署项目、区域、GE 应用、运行身份、数据范围及计划后，部署到 Agent Runtime 并注册 GE。BQ 数据集 US 是数据位置，不直接作为 Runtime 部署区域；按实际服务可用区域和组织要求确认。缺少权限、工具或应用时报告，不擅自新建 GE 应用、扩权或覆盖现有资源。

云端使用获授权的运行身份，不上传用户本地 ADC、refresh_token 或其他登录凭证。验证部署后的 BQ 查询、GE 注册状态及实际用户访问，返回 GE 入口；无法执行的检查单独标明。将实际资源 ID、版本、应用、入口、运行身份及验证状态保存至 workshop-context/agent-deployment-result.md，不含凭证。

### WP05-02 经营分析报告 PPT 指令（已归档，待联调）

请调用 aidea-ppt-me，将我从 Gemini Enterprise 中自建经营分析 Agent 获取、并复制到当前 Antigravity 对话中的 BigQuery 实际查询分析结果制作成 5–8 页可编辑 PPTX（建议标准 ME2026 / report）。面向企业管理层；仅使用已经查询核验的数据，注明模拟数据、期间、币种、指标口径、SQL 或结果来源。建议包含经营概况、趋势、商品、客户/库存发现、待验证假设和行动建议。不得编造转化率、ROAS、利润或未经验证的因果结论。先提交逐页内容、数据图表和配图计划，等待我明确确认后再生成并进行 QA。若当前上下文缺少分析结果，先要求提供，不用假数据替代。

---

维护说明：本手册汇总已归档指令及明确标识的草案；不是学员发布版本。禁止使用占位项冒充可运行指令。完成后统一同步模块原文、版本和测试状态。
