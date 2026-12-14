# WP06｜Anti AI 场景咨询与 HTML 方案

下午场入口：[安装提示词](install-prompt.md) · [集中 Prompt 手册](../prompts/ANTIGRAVITY-PROMPTS.md#wp06-01-安装-html-方案技能到-anti) · [Skill](aidea-ai-consulting/SKILL.md)

在 Antigravity 中安装 `aidea-ai-consulting`，沿用原技能的需求调研和方案确认方式，与客户讨论业务背景、痛点及可选 AI 场景，最终交付可离线打开的 HTML 落地建议方案。客户可继续补充或修改需求，再生成当前方案的 HTML。

本模块只改最终交付格式，不新增固定问卷、评分或另一套对话引擎。下午场无需部署 GE、A2A、Cloud Run 或 PPT 服务；原 `07-enterprise-agent/` 历史材料保留，`08-testing/` 不更名。

## 使用

1. 将 [WP06-01](install-prompt.md#wp06-01-安装-html-方案技能到-anti) 整段复制到 Anti，完成本地安装。
2. 使用 [WP06-02](install-prompt.md#wp06-02-开始咨询并交付-html) 开始或延续已有咨询；已给信息和确认结果直接复用。
3. 需要交付时说“请把当前方案生成 HTML”；Anti 保存真实 `.html` 文件并给出可打开的链接。客户不需要填写内部 JSON。

建议产物目录为客户当前项目的 `outputs/ai-consulting/<客户标识>/`，包含用于继续修改的 `plan.json` 和可直接打开的 `ai-implementation-plan.html`。HTML 使用内嵌 CSS，无需运行应用服务。方案确认、实施完成和效果验证分别标识。

## 来源与版本

v0.1.0；分发固定 commit：`b68657cd083b29e3b760acffb1d4a81358d3209b`。完整复制自 `stephenzzf/skill_aidea-demo-gcp` 的 `adabe2dc5e54b4f2e380f1e20e989235e50f20e6`，保留 MIT 许可及原应用资源；改动见 [SOURCE.md](aidea-ai-consulting/SOURCE.md)。默认路径只使用咨询参考与 HTML 渲染器，不运行保留的应用构建或部署脚本。

用户反馈原版咨询流程测试无问题。本改造版的本地检查见 [验证记录](VALIDATION.md)，可查看[合成示例 HTML](examples/ai-implementation-plan.html)及[示例方案数据](examples/plan.json)；源码与渲染检查不等于 Anti 端到端通过。仓库可见性及 workshop 分发仍遵守仓库现有发布约定。
