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

状态：2026-12-03 已验证远程 /mcp 端点、Bearer 认证、MCP 握手、工具列表及真实店铺/商品/变体查询；用户已确认在 Antigravity 中通过此地址及密钥连接成功；其他学员首次配置、客户端逐项商品查询、库存、并发及 GE 云端接入仍待实测。使用管理员分发的服务访问密钥，不需要 Shopify 后台账号或 Client Secret。公开仓库不包含有效密钥；讲师应会前将下方两处 <服务访问密钥> 替换为本次教学密钥，在现有受控学员资料页提供完整可复制版本；学员无需填空或手动编辑配置。该分发入口尚未部署，当前公开模板不能单独满足全新学员零补充接入。

### WP02-01 远程连接与首次查询

请为当前 Antigravity 配置并连接 ME Shopify 远程 MCP，随后完成商品查询测试。

连接信息：
- 服务名：me-shopify
- MCP 端点：https://shopify-mcp-gy3i.onrender.com/mcp
- 协议：Streamable HTTP
- 认证：Authorization: Bearer <服务访问密钥>
- 目标店铺：meet-wear-me.myshopify.com
优先复用本机此端点已有有效认证，或使用本次完整指令中提供的真实密钥。若两者都没有，说明缺少会前分发的完整指令，不把占位符写入生效配置。

本指令授权你备份并修改当前 Anti 实际加载的 MCP 配置，仅新增或更新 me-shopify，保留其他 MCP；无需重复确认安装计划。不需要创建 Shopify App、索取 Shopify Client Secret、克隆源码或安装本地 MCP 服务。

请自动完成：
1. 定位当前版本实际加载的 mcp_config.json，备份后按以下结构合并；文件为空则初始化为合法 JSON，配置损坏或同名条目指向不同服务时先报告冲突，不覆盖其他内容。将 Authorization 中的占位符替换为本次提供的实际密钥，配置不得提交 Git。
2. 使用当前 Anti 支持的方式重新加载该服务器；必须由我点击刷新或新建对话时，只给出准确的必要操作，保留已完成配置，不要求我编辑 JSON。工具尚未加载到当前会话时，不以终端 HTTP 测试冒充 Anti 连接成功。
3. 实际调用 shopify_list_stores 核对店铺，再调用 shopify_graphql_query 只读查询 5 件状态为 ACTIVE 的商品，输出名称、真实变体价格、币种。选择其中一件分页读取全部变体，展示原始变体 ID、颜色和尺码（未配置的选项注明缺失）。
4. 报告实际配置路径、加载状态、工具调用结果和耗时。若失败，区分服务密钥 401、Shopify 上游授权错误与客户端加载问题，报告脱敏错误，不重复安装或无限重试。不得修改商品、订单、客户或库存，不调用批量导出、取消任务或 Mutation，不回显密钥。

配置结构（只合并此服务器条目，不能覆盖整个配置）：
```json
{
  "mcpServers": {
    "me-shopify": {
      "serverUrl": "https://shopify-mcp-gy3i.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <服务访问密钥>"
      },
      "enabledTools": [
        "shopify_list_stores",
        "shopify_graphql_query",
        "shopify_graphql_introspect"
      ]
    }
  }
}
```

### WP02-02 后续查询体验

请调用已连接的 me-shopify MCP，核对店铺为 meet-wear-me.myshopify.com，查询 5 件 ACTIVE 商品的名称、变体价格和币种，再选择其中一件查询全部变体的原始 ID、颜色与尺码。未配置的选项注明缺失；注明查询时间及工具来源。仅查询，不执行写入、批量导出或取消任务；连接失败时如实报告。

## WP03｜将虚拟经营数据导入 BigQuery

状态：数据包及文件级校验已完成；入仓指令为草案，BigQuery 实际执行尚未验证。当前 URL 为内部私有研发仓库，正式活动需学员有读取权限或替换为获批的数据包地址。

### WP03-01 数据导入指令（简化版，待实测）

请将以下 GitHub 目录中的 Shopify 模拟经营数据导入 BigQuery：

https://github.com/Austin-02/me-ai-workshop/tree/main/03-demo-data

请自动读取 README.md、data_dictionary.md 和五张 CSV，按照数据字典设计表结构、处理空值，并使用 variant_id 关联商品变体。

先检查 BigQuery 连接、目标 Project、Dataset、区域及权限，给出导入计划，经我确认后再建表并导入。权限不足或目标表已存在时停止，不覆盖或追加已有数据。

导入完成后，使用实际 SQL 按 README 中的入仓基准核对记录数、销量、销售额、折扣、主键及关联完整性、订单金额和库存平衡。输出五张表的完整名称、实际校验结果、SQL、Job ID 和异常情况。

仅处理教学数据，不修改 Shopify 或泄露凭证。校验不通过时明确说明原因，不进入下一环节，不得编造执行结果。


## WP04｜安装电商经营分析 Skill

状态：V0.1.0 轻量 Skill 与安装指令已归档，依赖 WP03 已验证的教学数据集；Anti 识别及真实 BQ 查询待实测。

### WP04-01 安装并测试经营分析 Skill

请在当前 Antigravity 工作空间安装 ME 电商经营分析 Skill（`me-ecommerce-analysis`）。

https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

读取并检查 SKILL.md 及 references，按当前 Anti 实际支持的 Skills 目录安装完整技能，保留已有自定义内容。确认 Skill 可被识别，自动发现上一环节已导入且获授权的 BigQuery 教学数据集，并使用实际只读查询测试经营概览。输出 Skill 安装路径、版本、数据集、实际查询结果和异常；若存在多个匹配数据集请让我确认，不得编造数据或扩大权限。

## WP05｜在 Anti 创建 Agent，发布至 GE 并输出 PPT

状态：WP05-01 指令已确认并归档，尚未实测。依赖 WP03 入仓验收、WP04 分析 Skill、获授权的 Agent 部署环境与 GE 应用。WP04 Skill ID 为 me-ecommerce-analysis（V0.1.0），实际安装及部署仍待验证。所有研发/部署 Prompt 输入 Anti；发布后学员在 GE 中实际体验自己创建的经营分析 Agent。会前权限准备见 [技术清单](../06-agent-builder/authorization-checklist.md)。

### WP05-01 创建并发布企业经营分析 Agent（已确认，待实测）

请读取我在 Antigravity 中已安装的 ME 电商经营分析 Skill（me-ecommerce-analysis），参考其 GitHub 源码及分析规则：

https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

自动识别 BigQuery 中已导入的 Shopify 模拟经营数据，包括 products、customers、orders、order_items、inventory 五张表。

使用 Google Agents CLI 和 ADK，将该 Skill 的经营分析能力封装为一个名为「ME 电商经营分析助手」的 Agent，并配置 BigQuery 只读查询能力，完成实际数据分析测试。

请自动识别当前 Google Cloud Project 及可用的 Gemini Enterprise 应用，向我确认部署目标及计划后，将 Agent 部署至 Agent Runtime 并注册到 Gemini Enterprise。

完成后验证 Agent 的数据查询能力、GE 注册状态及用户访问权限，并提供 GE 访问入口。

如存在权限不足、环境缺失、数据集或应用无法识别等问题，请提示我处理，不得虚构执行结果。

### WP05-02 经营分析报告 PPT 指令（已归档，待联调）

请调用 aidea-ppt-me，将我从 Gemini Enterprise 中自建经营分析 Agent 获取、并复制到当前 Antigravity 对话中的 BigQuery 实际查询分析结果制作成 5–8 页可编辑 PPTX（建议标准 ME2026 / report）。面向企业管理层；仅使用已经查询核验的数据，注明模拟数据、期间、币种、指标口径、SQL 或结果来源。建议包含经营概况、趋势、商品、客户/库存发现、待验证假设和行动建议。不得编造转化率、ROAS、利润或未经验证的因果结论。先提交逐页内容、数据图表和配图计划，等待我明确确认后再生成并进行 QA。若当前上下文缺少分析结果，先要求提供，不用假数据替代。

---

维护说明：本手册汇总已归档指令及明确标识的草案；不是学员发布版本。禁止使用占位项冒充可运行指令。完成后统一同步模块原文、版本和测试状态。
