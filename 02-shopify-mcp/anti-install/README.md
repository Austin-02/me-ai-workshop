# ME Shopify · Antigravity 本地安装

用于有讲师在场的 WP03-01 演示。无需另部署网关。安装脚本含加密凭证，解锁码由讲师单独保管。请勿将解锁码或密钥发送给 AI。

## 复制给 Anti

> 从 https://github.com/Austin-02/me-ai-workshop/tree/main/02-shopify-mcp/anti-install 安装 me-shopify，按该目录说明执行 WP03-01 商品查询。

## 安装步骤

1. 复用已就绪的本演示连接。首次安装请使用桌面版 Antigravity 和 Node.js 22 或更新版本（含 npm）。macOS 与 Windows 使用系统弹窗，Linux 桌面需安装 Zenity。远程无桌面环境不适用。
2. 仅从本目录同一提交下载 `install.mjs`、`package.json`、`package-lock.json` 到用户主目录下的 `.gemini/me-shopify-workshop/`。保留该目录供后续启动。不要把脚本放进临时目录或项目仓库，遇到非本演示的同名文件时停止。
3. 在该目录依次执行以下命令。脚本将本机 Node 路径和启动参数写入 `~/.gemini/config/mcp_config.json`，保留其他服务。遇到其他同名连接时停止，不覆盖、不打印配置。

```sh
npm ci --ignore-scripts --no-fund --no-audit
node install.mjs
```

4. 在 Antigravity 刷新 MCP。首次加载工具时请讲师在 **ME Workshop** 系统弹窗输入解锁码。不要让 AI 代填、截图、录屏或读取剪贴板。若弹窗被取消或超时，刷新该服务重试。MCP 进程重启后需要再次解锁。

## WP03-01 商品查询

用 me-shopify 查询 meet-wear-me.myshopify.com。先用 shopify_list_stores 核对店铺，再用 shopify_graphql_query 查询 5 件 ACTIVE 商品的名称、变体价格和币种。任选 1 件，按需分页列出全部变体及选项。只读，不修改或批量导出。直接返回实际结果及连接状态。若未成功加载工具，说明阻断在哪一步，不索取任何密钥。

## 课后移除

在安装目录执行 `node install.mjs --remove`，刷新 MCP 或退出 Anti 以结束进程。可随后删除本演示安装目录。

## 使用范围

解锁码与密文合在一起可以恢复凭证。安装器不会把明文凭证写入 MCP 配置或主动记录到日志。设备管理员、被修改的客户端或调试工具仍可能取得运行中的凭证。仅在受控演示设备使用，解锁前由讲师核实文件来源。客户端的工具限制无法替代服务端授权。课后应在服务端撤销本场权限。
