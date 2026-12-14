# 来源与修改范围

- 上游：<https://github.com/stephenzzf/skill_aidea-demo-gcp/tree/adabe2dc5e54b4f2e380f1e20e989235e50f20e6/aidea-demo-gcp>
- 固定 commit：`adabe2dc5e54b4f2e380f1e20e989235e50f20e6`。
- 复制日期：2026-12-14。改造版：`aidea-ai-consulting` v0.1.0。
- 上游通用代码与文档为 MIT，原 `LICENSE` 原样保留。`assets/app/NOTICE.md` 的第三方依赖与品牌说明仍适用；品牌名称、商标或标识不因 MIT 获得额外授权。

完整复制上游 `aidea-demo-gcp/`。保持需求发现、按信息缺口澄清、方案确认与完整方案设计方法；不引入固定问卷、场景评分或另一套对话运行时。

修改 `SKILL.md`、`agents/openai.yaml`，以及 `references/discovery.md`、`solution-design.md`、`website-review.md` 中与默认交付有关的内容：咨询直接在 Anti 进行，最终转换为 HTML，不再把生成 Web 应用或云预检作为报告交付条件。原 SKILL 入口快照保留于 `references/upstream-entry.md`。

新增 `references/html-output.md`、`assets/report-template.html`、`scripts/render-report.py` 和针对渲染器的测试。渲染器仅做确定性呈现，不决定推荐顺序、不生成业务结论、不连接真实业务系统。

其余原应用模板、脚本和参考原样保留以便追溯，本版本默认路径不调用。复制上游资源不代表这些可选资源已在 Anti 安装、运行或验证。用户反馈原版咨询流程测试无问题；这不等于改造版已完成 Anti 端到端测试。
