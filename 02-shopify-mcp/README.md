# ME Shopify 远程 MCP

对应可选 WP03，仅在需要 Shopify 数据时接入。可跳过本模块，直接用 BQ 完成 WP04/05；选择 Shopify-only 时不要求导入 BQ。

## 已验证的连接

| 项目 | 实际结果 |
|---|---|
| 基础地址 | https://shopify-mcp-gy3i.onrender.com |
| MCP 端点 | https://shopify-mcp-gy3i.onrender.com/mcp |
| 传输协议 | Streamable HTTP |
| 认证 | Authorization: Bearer 服务访问密钥 |
| 店铺 | meet-wear-me.myshopify.com |
| 币种 | USD |
| 握手 | initialize HTTP 200；服务名 shopify，报告版本 1.30.0（服务自报，非源码包版本核验） |
| 未认证请求 | HTTP 401 / WWW-Authenticate: Bearer |
| 商品查询 | MCP tools/call 成功返回 5 件 ACTIVE 商品及原始变体 ID、价格与选项 |
| Anti | 2026-12-03 用户确认通过该地址及访问密钥连接成功；具体配置/重载过程、各项查询结果及耗时未逐项提供 |
| GE | 云端接入及联合分析未验证 |

完整指令：[install-prompt.md](install-prompt.md)。统一学员入口：[WP03（可选）](../prompts/ANTIGRAVITY-PROMPTS.md#wp03-01-远程连接与首次查询)。

## 课前授权与学员操作

当前 WP03-01 使用 [讲师解锁的本地安装脚本](anti-install/README.md)。学员将一行 Prompt 交给 Anti，讲师在系统弹窗输入解锁码。脚本通过本地 stdio 对接 Anti，通过 Streamable HTTP 访问指定远程 MCP，原来的远程 JSON 示例不用于本安装方式。

仅限受控设备演示。解锁码必须与安装包分开保管。解锁后拥有本机控制权的人可能取得运行中的凭证。正式分发应使用服务端独立、限时、只读的 MCP 授权，Shopify App 密钥留在服务端。如有泄露，应撤销相应的 MCP 令牌；若涉及 Shopify App 的 Client Secret，请按 [官方流程](https://shopify.dev/docs/apps/build/authentication-authorization/manage-credentials) 轮换。安装脚本无法清理历史凭证或撤销服务端访问权。

## 实际发现的工具

- shopify_list_stores
- shopify_graphql_query
- shopify_graphql_introspect
- shopify_bulk_query
- shopify_bulk_poll
- shopify_shopifyql

本次练习仅启用前三项，使用普通只读 GraphQL。工具描述明确指出 GraphQL 入口对 bulkOperationCancel 存在例外，因此不宣称服务完全没有操作性接口；本轮不测试取消或批量导出，不扩大权限。

## 验收边界

服务协议及真实商品查询已验证，用户另外确认 Anti 连接成功。此确认不代表其他学员首次配置、当前库存、客户/订单字段、并发隔离或 GE 全部通过；此前 403 不再出现在本轮商品查询中，不推断订单查询已恢复。库存工具字段和权限、GE 服务认证、教学 ID 映射另行验证。

[2026-12-03 服务端测试记录](../08-testing/2026-12-03-remote-shopify-mcp.md)

配置依据：[Google Antigravity MCP 官方文档](https://antigravity.google/docs/mcp)。实际使用时核对本机版本，不能用终端请求成功替代 Anti 工具加载成功。

旧 mgcrea/mcp-shopify 本地 stdio 方案已由本远程方案取代；不假定当前服务使用其源码或版本。
