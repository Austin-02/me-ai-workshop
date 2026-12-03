# Antigravity 实战 Prompt 中心

**统一跟练的研发、安装及部署 Prompt 输入入口：Google Antigravity（Anti）。** WP05 发布完成后，学员在 Gemini Enterprise（GE）中体验自己创建的 Agent；PPT 制作回到 Anti。 本目录集中维护 WP01–WP05 的学员可复制完整指令，不混入私人账号配置、GE 场景推荐 Agent、讲师答案或新增凭证。必要的登录、授权和审批仍由学员/管理员完成。

## 使用入口

[打开完整 Prompt 手册（按实战顺序）](ANTIGRAVITY-PROMPTS.md)

| 工作包 | 学员动作 | 当前状态 | 技术资源 |
|---|---|---|---|
| WP00 | 首次云端任务前一次确认客户环境及授权 | V0.3 已归档，完整客户体验待复测 | [客户环境](../00-environment/README.md) |
| WP01 | 安装 PPT Skill、生成测试 PPT | 用户确认安装6–8分钟、PPT创建7–10分钟通过；新交互规则待复测 | [PPT Skill](../01-ppt-skill/README.md) |
| WP02 | 配置 Shopify MCP、只读查询商品 | 远程服务读取已验证，用户确认 Anti 连接成功；完整首次体验待复测 | [Shopify MCP](../02-shopify-mcp/README.md) |
| WP03 | 从 GitHub 读取模拟数据，导入 BQ | 历史实际入仓及 SQL 校验通过，但目标项目曾混用；客户当前目标与新版交接待复测 | [数据包](../03-demo-data/README.md) · [BQ](../04-bigquery/README.md) |
| WP04 | 安装经营分析 Skill | 已具备按需 Shopify MCP/BQ 规则；指标、映射与新版流程回归待验收 | [分析 Skill](../05-data-analysis/README.md) |
| WP05 | Anti 创建并部署 Agent、注册至 GE；GE 体验；回 Anti 生成 PPT | 用户确认部署及后续 GE 可见；云端 MCP 与 GE 四项完整证据待补齐 | [Agent](../06-agent-builder/README.md) |

## 维护规则

- 模块目录保留技术说明、源码引用、配置模板、脚本及测试证据；已存在的模块 Prompt 为技术来源，集中手册是统一学员版，更新源指令时同次提交同步手册并检查一致性。新增学员 Prompt 必须进入集中手册；不要要求学员逐个寻找模块文件。
- 仅标记真实完成的状态：草案 → 已归档/待实测 → 实测通过 → 发布冻结。归档不等于安装或运行成功。
- 2026-12-18 验收冻结前统一核对实际平台版本、权限、输入输出、失败处理和学员访问；冻结 Git commit 或 release。
- 当前内容仍按研发版管理，仓库可见性不作为发布就绪证明。对外分发前另行审核并准备可访问的学员版；严禁公开凭证、真实客户数据、私有知识资产、未经授权的品牌素材。

## 交互与执行约定

首次一次确认客户目标与安装/教学数据/只读分析/部署授权，记录 workshop-context/environment.md。数据、Runtime、日常 GE 门户分别指定，后续新会话复用；不写死维护者环境。授权内连续执行，不重复审批 SQL、安装计划、部署计划或费用。PPT 逐页方案保留一次确认；人工登录、权限/许可证不足、目标变化、冲突覆盖、扩权或扩大共享才暂停。系统/组织强制审批正常处理。

GCP 登录由用户在浏览器手动完成，成功后自动继续。运行中给阶段进度与长任务状态，不反复重试同一错误。GE 按指定客户身份验证列表可见和真实对话，不默认全员共享。

本次静态修订与测试状态详见[本轮日志](../08-testing/2026-12-03-customer-workflow-retest.md)。更新 GitHub 不会自动更新已安装 Skill 或已部署 Agent。
