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

**讲师课前检查**：确认 MCP 服务用 Shopify App 凭证在服务端访问店铺，并用独立的令牌验证学员身份。如果当前 MCP 直接用 Shopify App 密钥校验 Bearer 请求，先在服务端分离两种凭证。仅修改 Prompt 不能完成这一步。禁止将 Shopify App 凭证填入学员的 `ME_SHOPIFY_MCP_TOKEN`、MCP 配置或备份。

完成授权后，学员直接复制 [WP03-01](../prompts/ANTIGRAVITY-PROMPTS.md#wp03-01-远程连接与首次查询)，无需填入密钥或编辑 JSON。已授权且端点与工具范围一致的连接可直接复用。

1. 讲师确认凭证有效且未泄露。若 Shopify App 的 Client Secret 泄露，立即按 [Shopify 官方轮换流程](https://shopify.dev/docs/apps/build/authentication-authorization/manage-credentials) 更新服务端并撤销旧密钥。同步停用接受旧值的 MCP 授权，清理使用旧值的客户端配置与备份。不要把新凭证写进手册、示例、聊天或 Git。
2. 在受控教学机上，课前配置好 `me-shopify`，或让启动 Anti 的进程获得 `ME_SHOPIFY_MCP_TOKEN`（只放独立的 Workshop MCP 临时只读令牌，不含 Bearer 前缀）。新开终端设置变量不会更新已运行的 Anti。首次配置由本机脚本读取变量并生成认证头，不依赖 Anti 在 JSON 中展开变量。
3. 用 Anti 确认能列出目标店铺并读取商品。若需要刷新或授权，由讲师协助完成。课后撤销本场凭证，清理临时环境变量、配置中的本场条目和相关备份，保留其他服务。

**客户自带电脑**的使用者能读取自己的环境变量及本机配置。不要下发长期共享密钥。仅在服务端可签发独立、限时、只读凭证时向客户设备分发这类凭证。没有此能力时，使用讲师受控环境演示，或跳过 WP03。Shopify 上游凭证始终留在服务端。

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
