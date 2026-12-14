# Anti 安装与使用提示词

## WP07-01 安装 HTML 方案技能到 Anti

请在当前 Antigravity 工作空间安装或更新 aidea-ai-consulting v0.1.0：
https://github.com/Austin-02/me-ai-workshop/tree/b68657cd083b29e3b760acffb1d4a81358d3209b/08-ai-consulting/aidea-ai-consulting

使用固定 commit b68657cd083b29e3b760acffb1d4a81358d3209b，只获取该目录的完整 Skill 文件，包括 SKILL.md、references、scripts、assets、agents、SOURCE.md 和 LICENSE；不要安装仓库中的其他模块。仓库需要 GitHub 登录时复用已有认证，必要时让我手动登录，不索要或回显令牌。

自动定位当前 Anti 实际加载的 Skill 目录，优先安装到当前工作空间的 .agents/skills/aidea-ai-consulting。保留已有自定义内容与备份，相同版本已完整安装则复用。与原 aidea-demo-gcp 并存，不覆盖或卸载原技能。

本技能在 Anti 会话里沿用原来的需求调研与方案确认流程，最终生成独立 HTML。只为 scripts/render-report.py 确保可用的 Python 3（仅标准库），读取 SKILL.md 并检查渲染器 --help 可执行即可；不要运行保留的旧应用生成、npm 安装、云预检或部署脚本，不配置 GE、GCP、BigQuery、MCP 或额外模型凭据，也不开始业务咨询或生成客户方案。

完成后只报告实际安装路径、来源 commit、当前窗口是否已加载，以及必要的重新加载操作。仅文件已复制时不要说当前窗口已加载成功。

## WP07-02 开始咨询并交付 HTML

请使用已安装的 aidea-ai-consulting，与我讨论适合我们业务的 AI 落地场景。复用我已经提供的背景、资料与确认结果，沿用技能的咨询和方案设计流程；必要时按信息缺口追问，允许比较、组合或修改方向。

在我需要交付时，将当前方案生成一份可离线打开、保存和分享的 HTML 文件，给出可打开的文件链接。内容沿用当前方案，区分事实、假设、建议及待确认事项；不编造预算、工期、KPI 或系统接通状态。方案已有确认直接沿用，我要求先出一版时标为建议草稿，不为转换格式重复确认。

输出保存在当前项目的 outputs/ai-consulting/ 下，并保留用于后续修改的 plan.json。后续按我的修改更新同一方案再生成 HTML，不创建或部署 Web 应用。
