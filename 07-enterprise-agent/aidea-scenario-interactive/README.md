# AI化营销场景识别 · 互动版

本模块已退出当前 workshop，对应 [已归档 WP06](../../prompts/archive/WP06-GE-SCENARIO-INSTALL.md)。以下保留历史实现说明。客户复制一条指令后，由 Antigravity 把这套互动智能体部署到**客户自己的 GCP 项目**，注册到**客户自己的 Gemini Enterprise**，并设为组织内可见（`sharingConfig.scope=ALL_USERS`）。

历史指令：[WP06-01](../../prompts/archive/WP06-GE-SCENARIO-INSTALL.md)。部署步骤：[deploy/README.md](deploy/README.md)。

## 版本

源码是 2026-12-08 的互动构建快照：自由文本可以进入 Top 3 和「为什么」解释；官网诊断抓空时会做 `site:` 重试，并在仍为空时直连同站页面。

教学环境只作版本对照：`data-test-me` 上 `aidea-scenario-agent-00019-qdx` 当时承载 100% 流量。客户部署使用自己项目里新建或复用的 Cloud Run。Agent Card 的 `url` 填这次 `gcloud run services describe` 得到的地址。

**客户侧端到端尚未验证**（GE 网页里的自由对话、卡片和 PPT 都以当次实测为准）。

## 目录

| 路径 | 内容 |
|---|---|
| `agent/` | 私有 Cloud Run 上的 A2A 智能体（诊断、自由文本、Top 3、方案） |
| `ppt_service/` | 私有 PPT 渲染服务；方案或 PPT 需要它 |
| `deploy/` | 客户项目部署、IAM、注册命令，以及 `make_agent_card.py` |
| `agent-card.template.json` | 卡片形状。`url` 是占位符，注册前必须换成客户 Cloud Run 地址 |
| `knowledge-agent-v0.5.2/` | 可选路径 B。只有文字问答，没有本包的互动能力 |

## 路径 A（默认）：客户项目部署后再注册

1. 读取 `workshop-context/environment.md`。没有记录时，一次确认部署 GCP 项目、区域、GE 门户/Engine 和使用范围并保存。
2. 按 [deploy/README.md](deploy/README.md) 在客户项目部署私有 `aidea-scenario-agent` 和私有 `aidea-ppt-renderer`，并把渲染地址配进 Agent。渲染服务没部署成功时记入剩余事项。
3. 给客户 GE 所在项目的 Discovery Engine 服务账号授予该 Agent 服务的 `roles/run.invoker`。
4. 用客户 Cloud Run URL 生成 Agent Card，在客户的 GE 应用注册自定义 A2A 智能体。
5. 将 `sharingConfig.scope` 设为 `ALL_USERS`，读回确认。
6. 部署和注册完成后即停止。不要跑 pytest、单元测试、对话冒烟、Top 3、卡片或 PPT 检查。交回客户 GE 的打开链接、已配置内容和剩余事项。

生成卡片（在本目录执行，`$AGENT_URL` 为本次部署地址）：

```bash
python3 deploy/make_agent_card.py "$AGENT_URL"
```

`agent-card.template.json` 里的 `https://CUSTOMER_CLOUD_RUN_URL` 不能直接注册。脚本不访问 GCP，输出应与服务端 `/.well-known/agent-card.json` 一致。

## 路径 B（可选，较弱，不是互动版）

`knowledge-agent-v0.5.2/` 是文字版知识智能体材料：把指令贴进 GE，并上传场景库、Q3b、Top 3 查表和方案写作参考。

它没有路径 A 的点选表单、自由文本进入规则引擎、同站诊断兜底，也没有本包的 HTML/PPT 渲染。只在客户明确接受「说明书式」问答、暂时不部署 Cloud Run 时使用。说明见该目录的 [README](knowledge-agent-v0.5.2/README.md)。

## 许可

`ppt_service/vendor` 沿用 aidea-ppt-me 的 ME2026 素材和脚本，上游为 UNLICENSED，服务端使用的书面授权仍待确认。详见 [VENDOR_NOTICE.md](ppt_service/VENDOR_NOTICE.md)。本目录用于工作坊内部教学部署。
