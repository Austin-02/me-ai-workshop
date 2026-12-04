# WP00-02 上下文查看器与简体中文（可选）

请安装并配置 https://github.com/elviscjn-cjn/antigravity-context-viewer，启用上下文查看器和客户端简体中文。本步骤是本地可选增强，不需要 GCP，也不阻塞后续工坊任务。

检查 Git 和 Node.js（>=22.4），克隆到合适的本地目录；已有同源可用安装则复用。读取仓库 AGENTS.md、README.md，在仓库根目录运行 node cli.js check。该项目零运行依赖，无需 npm install。

按预检结果执行：
- 允许持久安装时，运行 node cli.js install，并用 node cli.js chinese:enable 启用简体中文；已启用则复用。
- macOS 因 ElectronAsarIntegrity、应用签名等拦截改盘时，保留官方 app.asar，运行 node cli.js chinese:enable --live 保存中文配置。有可用 CDP 窗口时再运行 node cli.js live 加载查看器；需要持续免改盘运行时使用项目的 watch 方案。

最后运行 node cli.js status，分别说明持久安装、当前窗口查看器和中文界面的实际状态；配置已保存或仅 live 热加载不当作全部功能已验证。免改盘汉化不保证系统原生菜单变中文。

不要在当前 Anti 会话中结束或重启宿主进程。需要完整重启或开启调试端口时，让我在外部终端操作，直接列出按本机实际 Node 和仓库绝对路径生成的完整命令，包括必要的 watch / 重启参数和重启后的 status。只做本次查看器与中文配置，简短交付当前状态及剩余必要操作。
