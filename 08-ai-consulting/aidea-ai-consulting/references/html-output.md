# HTML 输出合同

只在咨询方案需要交付或修改时读取。将当前已有方案转换为 HTML，不重新做访谈或增加新的确认步骤。以下 JSON 是内部呈现数据，不要求客户填写。

## 数据与生成

将完整方案写入项目输出目录的 `plan.json`。字段如下：

- `title`、`customer`、`version`、`summary`：非空文本。summary 忠实概括当前建议，不添加效果承诺。
- `date`：可选，使用本次客户会话的当地日期，不猜测日期。
- `status`：默认 `draft`。只有客户确实确认了方案内容才用 `confirmed`；它不表示已实施或已验证。
- `sections`：有序章节列表，每项 `{title, blocks}`。沿用已有方案结构与完整内容，不为排版缩短或删掉表格。
- `sources`：可选，每项 `{title, url?, note?}`。url 仅接受无凭据的公开 HTTP(S) 地址；客户提供、未访问、实际检查时间与地区在 note 中按实填写。

每个 block 使用下列类型之一：

```json
{"type":"paragraph","text":"正文；保留完整内容与换行。"}
{"type":"list","items":["建议事项","另一事项"],"ordered":false}
{"type":"table","headers":["角色","职责"],"rows":[["业务负责人","确认试点范围与验收"]]}
{"type":"note","text":"工作假设：尚未读取客户后台数据。"}
{"type":"code","text":"输入 → AI 辅助 → 人工审核 → 结果回读"}
```

所有正文都是纯文本，脚本负责转义，不要把 HTML 或 Markdown 标记作为排版塞进文本字段。表格行列对应，空缺值明确写待确认。渲染保留原文，不自动摘要或截断。

```sh
python3 /abs/aidea-ai-consulting/scripts/render-report.py \
  --input /abs/outputs/ai-consulting/customer/plan.json \
  --out /abs/outputs/ai-consulting/customer/ai-implementation-plan.html
```

Windows 或其他环境使用实际可用的 Python 3 命令，不写死维护者路径。渲染器仅用 Python 标准库，无需 npm、云服务或模型凭据。`--check` 在内存校验而不写文件。修改客户当前这份报告时可加 `--overwrite`；未知同名文件改用新文件名，不能覆盖其他客户内容。初次生成默认拒绝覆盖。

## 完整性

完整方案沿用 `solution-design.md`：目标和依据、角色与流程、数据与系统、人机分工、实施阶段及依赖、交付与验收、测量及待确认事项。已有内容优先，不强迫已有方案换成固定章节数。尚未获得的信息标为假设或待确认。

HTML 使用内嵌 CSS 与系统字体，目录锚点、响应式表格和打印布局均在文件内；没有外链字体、图片、脚本或网络数据依赖，来源链接只在读者主动点击时打开。

交付前确认 title、章节、表格与 plan.json 一致；可用浏览器时预览桌面、窄屏及打印布局。交付真实 HTML 文件路径或客户端文件链接；JSON 供后续修改，不替代 HTML。源码、模型质量、实际业务实施和客户端预览的验证结果分别报告。
