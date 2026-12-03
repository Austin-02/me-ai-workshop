# Shopify MCP

对应实战：WP02；同时作为 WP04 / WP05 Shopify 当前数据接入来源。

## 当前远程服务

- 用户于 2026-12-03 提供并确认已创建 App。
- 服务基础地址：https://shopify-mcp-gy3i.onrender.com
- 用途：Antigravity 商品只读查询体验；后续供经营分析 Agent 结合 BigQuery 历史数据与 Shopify 当前数据。
- 状态：服务地址已登记。此前 2026-12-02 测试出现 Shopify 403；新提供地址的认证、Shopify 查询、并发及 GE 云端调用尚未在本轮验证，不标记为测试通过。
- 目标店铺：meet-wear-me（连接后仍需实际核验）。

## 密钥配置

服务访问密钥由管理员通过受控渠道提供，不提交到 GitHub、学员手册或日志，不在 URL 查询参数中携带。服务密钥与 Shopify App Client Secret 是不同概念，不能互换。

客户端本地或云端 Secret 管理可使用 `ME_SHOPIFY_MCP_API_KEY` 保存服务密钥。这是本项目建议的配置名称，不代表服务已经自动识别该变量。需在确认认证协议后，将变量值注入服务实际要求的请求头或其他认证机制；运行环境必须确实支持该变量读取方式。

Shopify 上游凭证应由服务端管理；学员无需取得店铺的 Client Secret。

## 接入前需确认

1. 基础地址下实际 MCP 端点路径（不能默认根路径就是 MCP），以及 Streamable HTTP / SSE 或普通 HTTP API 协议。
2. 密钥实际传递方式、请求头名称、客户端如何配置；不得猜测 Authorization Bearer 或 X-API-Key。
3. 可用工具及其只读边界；商品、变体、价格、库存字段及所需权限。
4. 服务能够访问目标 Shopify 店铺，基础查询及商品查询成功；若失败保留脱敏错误证据。
5. Anti 与 Agent Runtime 各自的连接、认证和实际查询均需单独验证，Anti 成功不能代替 GE 验收。
6. 多学员接入授权、并发及撤销机制；BQ 教学 ID 与 Shopify 真实变体 ID 映射。

## 后续维护

确认真实接口及认证方式后，再同步统一 Prompt 手册 WP02、WP04/05 的连接说明及验收要求。原 mgcrea/mcp-shopify 本地 stdio 安装指令保留为历史候选，不视为当前远程服务的安装方法。
