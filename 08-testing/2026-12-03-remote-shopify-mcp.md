# ME Shopify 远程 MCP 服务端测试

日期：2026-12-03。使用用户授权的服务访问密钥，仅普通只读查询；不记录密钥或 Token。

| 测试 | 结果 |
|---|---|
| 未认证 GET /、/mcp | 401，WWW-Authenticate: Bearer |
| 已认证 GET / | 404；根路径不是 MCP 端点 |
| 已认证 GET /mcp，缺少 SSE Accept | 406，提示需接受 text/event-stream；不是凭证失败 |
| POST /mcp initialize | 200；协议 2024-11-05；serverInfo name=shopify、version=1.30.0 |
| notifications/initialized | 202 |
| tools/list | 200，发现 6 个工具 |
| shopify_list_stores(refresh=true) | 成功；default / meet-wear-me.myshopify.com / USD / client_credentials |
| shopify_graphql_query | 成功返回 shop 及 5 件 ACTIVE 商品，每件最多 5 个变体和分页标识 |

已成功取得 5 件 ACTIVE 商品、变体价格与选项，并完成其中一件商品的变体分页核验。公开记录只保留测试结论，不披露实际商品名称、价格、店铺内部 ID 或完整返回数据。

## 实际只读查询

```graphql
query {
  shop { id name myshopifyDomain currencyCode }
  products(first: 5, query: "status:active") {
    nodes {
      id title status
      variants(first: 5) {
        nodes { id title price selectedOptions { name value } }
        pageInfo { hasNextPage endCursor }
      }
    }
    pageInfo { hasNextPage endCursor }
  }
}
```

通过的是服务端 MCP 协议和商品读取；未实际操作用户 Mac 上的 Anti，也未验证 GE、库存、订单、并发、写操作隔离或学员独立身份。不能把本记录直接标记为客户侧完整 WP02 通过。
