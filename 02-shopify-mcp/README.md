# ME Shopify 远程 MCP

对应 WP02，后续供 WP04/05 结合 BigQuery 历史数据及 Shopify 当前数据。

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
| Anti / GE | 本轮未验证客户端配置、重载、原生工具调用或云端访问 |

完整指令：[install-prompt.md](install-prompt.md)。统一学员入口：[WP02](../prompts/ANTIGRAVITY-PROMPTS.md#wp02连接-me-shopify-远程-mcp-并查询商品)。

## 学员操作与密钥分发

讲师在会前取得本次教学服务密钥，将模板中两处占位符替换为密钥后，受控分发完整 Prompt。学员复制到 Anti，由 Anti 自动备份、合并配置和查询；必要时按提示刷新服务器。公开 GitHub 不存放有效凭证。无需学员创建 Shopify App、取得 Shopify Client Secret、安装 Node MCP 包或手动编辑配置。

配置使用 serverUrl 和 headers，并通过 enabledTools 将此次练习限制为三个工具。不能仅写一个未经证实会被读取的环境变量就宣称认证配置完成。服务密钥仅用于本服务，Shopify 上游凭证由服务端管理。

## 实际发现的工具

- shopify_list_stores
- shopify_graphql_query
- shopify_graphql_introspect
- shopify_bulk_query
- shopify_bulk_poll
- shopify_shopifyql

本次练习仅启用前三项，使用普通只读 GraphQL。工具描述明确指出 GraphQL 入口对 bulkOperationCancel 存在例外，因此不宣称服务完全没有操作性接口；本轮不测试取消或批量导出，不扩大权限。

## 验收边界

服务协议及真实商品查询通过，不代表学员 Anti、当前库存、客户/订单字段、并发隔离或 GE 全部通过；此前 403 不再出现在本轮商品查询中，不推断订单查询已恢复。库存工具字段和权限、GE 服务认证、教学 ID 映射另行验证。

[2026-12-03 服务端测试记录](../08-testing/2026-12-03-remote-shopify-mcp.md)

配置依据：[Google Antigravity MCP 官方文档](https://antigravity.google/docs/mcp)。实际使用时核对本机版本，不能用终端请求成功替代 Anti 工具加载成功。

旧 mgcrea/mcp-shopify 本地 stdio 方案已由本远程方案取代；不假定当前服务使用其源码或版本。
