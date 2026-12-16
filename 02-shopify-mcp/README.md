# ME Shopify 远程 MCP

WP03-01 使用原 Render MCP 与授权店铺 meet-wear-me.myshopify.com。学员复制讲师提供的一句话即可安装并查询，无需单独输入解锁码。完整授权链接仅在课内分发，不能上传至公开仓库。

- [安装说明](anti-install/README.md)
- [学员操作](install-prompt.md)
- [历史远程连接测试](../08-testing/2026-12-03-remote-shopify-mcp.md)

本地桥接程序以 Streamable HTTP 连接原服务，只开放 shopify_list_stores、shopify_graphql_query、shopify_graphql_introspect。客户端按 GraphQL 语法限制为只读 query。实际访问范围由上游凭证决定。

## 库存口径

使用 [ProductVariant.inventoryQuantity](https://shopify.dev/docs/api/admin-graphql/latest/objects/ProductVariant#field-ProductVariant.fields.inventoryQuantity) 返回变体可售总件数，同时核实 inventoryItem.tracked。不得用前台可售状态、未跟踪记录或 BQ 快照填补缺失值。

2026-12-16 实测，5 件 ACTIVE 商品的 25 个变体均已跟踪库存并返回数值。读取各地点的 [InventoryLevel](https://shopify.dev/docs/api/admin-graphql/latest/objects/InventoryLevel) 需要 read_inventory，本次权限不足。可售总量不能解释为某仓的库存或实物在手量。
