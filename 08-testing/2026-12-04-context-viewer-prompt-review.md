# 2026-12-04 WP00 上下文查看器指令核对

用户提供 Antigravity Context Viewer 安装/简体中文 Prompt，要求补入 WP00。本次为说明与CLI源码核对，没有安装插件、修改客户端或启用调试端口。

## 主要核对结果

- 上游 package.json：v0.9.9，Node.js >=22.4.0；运行使用内置模块，无需 npm install。
- install 为持久安装；chinese:enable 显式启用中文，不能只安装后假设语言已切换。
- macOS ElectronAsarIntegrity 或发行方签名保护会拦截改盘；免改盘方案为 chinese:enable --live 配合 live/watch。
- chinese:enable --live 可保存设置，无法连接当前窗口时不代表已生效；live 主要热加载渲染层，不能当完整主进程/预加载升级验证。
- status 中的 asarPatched 和 liveWindow.active 需分别理解；需完整重启或开启端口时交由用户外部终端操作，不在 Anti 会话内结束宿主。
- 上游明确 macOS 真机覆盖有限，免改盘中文不包含 Electron 原生菜单等系统界面。

新增 [WP00-02](../00-environment/context-viewer-prompt.md)，作为可选本地增强，不增加 GCP 或后续任务前置。已加入 WP00 模块与 Prompt 中心索引；原集中手册的 WP01–05 内容和连接字段未改动。

核对来源：上游 README.md、AGENTS.md、package.json、cli.js；记录的上游 main 为 e8e167a06e4481fa9a899061c685c500db05bde3。此为文档/源码核对，不是完整代码安全审计或客户端测试通过；实际安装状态、当前窗口及中文效果均待测。
