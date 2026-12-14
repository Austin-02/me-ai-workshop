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

## 学员操作与密钥填写位置

完整连接 Prompt 和唯一密钥字段位于 [统一手册 WP03-01](../prompts/ANTIGRAVITY-PROMPTS.md#wp03-01-远程连接与首次查询)。维护者仅填写该节“服务访问密钥”一行，其他模块引用此处，不再重复维护。当前提交只提供标记，未写入有效密钥。

填写后，客户复制本节完整指令到 Anti，由 Anti 自动配置连接并查询；无需创建 Shopify App、安装本地服务、填空或编辑 JSON。平台权限确认或刷新仍可能需要操作。未填写前仍为模板，不能宣称客户首次接入所需信息完整。

Shopify 上游凭证由服务端管理。配置采用 serverUrl、headers、enabledTools，不依赖未经验证的环境变量展开机制。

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
