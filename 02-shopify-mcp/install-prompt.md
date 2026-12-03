# WP02-01 ME Shopify 远程 MCP 连接 Prompt

2026-12-03 修订。用户确认已在 Antigravity 中通过此服务地址及访问密钥连接成功；服务端商品/变体读取已单独验证。客户侧各项查询结果及首次配置完整耗时尚未逐项提供，不合并标记为全部验收通过。

公开 GitHub 保存模板，不包含有效密钥。讲师会前生成已填好密钥的完整 Prompt，在现有受控学员资料页分发；学员仍只需复制整段到 Anti，无需填空、手动编辑 JSON 或创建 Shopify App。已在 Anti 配置过此端点的用户，优先复用现有认证，不重复索取密钥。受控分发页面及自动生成机制为待落实方案，不代表本仓库已部署；公开模板本身不等于全新学员可独立直接执行的完整版本。

请为当前 Antigravity 配置并连接 ME Shopify 远程 MCP，随后完成商品查询测试。

连接信息：
- 服务名：me-shopify
- MCP 端点：https://shopify-mcp-gy3i.onrender.com/mcp
- 协议：Streamable HTTP
- 认证：Authorization: Bearer <服务访问密钥>
- 目标店铺：meet-wear-me.myshopify.com
优先复用本机此端点已有有效认证，或使用本次完整指令中提供的真实密钥。若两者都没有，说明缺少会前分发的完整指令，不把占位符写入生效配置。

本指令授权你备份并修改当前 Anti 实际加载的 MCP 配置，仅新增或更新 me-shopify，保留其他 MCP；无需重复确认安装计划。不需要创建 Shopify App、索取 Shopify Client Secret、克隆源码或安装本地 MCP 服务。

请自动完成：
1. 定位当前版本实际加载的 mcp_config.json，备份后按以下结构合并；文件为空则初始化为合法 JSON，配置损坏或同名条目指向不同服务时先报告冲突，不覆盖其他内容。将 Authorization 中的占位符替换为本次提供的实际密钥，配置不得提交 Git。
2. 使用当前 Anti 支持的方式重新加载该服务器；必须由我点击刷新或新建对话时，只给出准确的必要操作，保留已完成配置，不要求我编辑 JSON。工具尚未加载到当前会话时，不以终端 HTTP 测试冒充 Anti 连接成功。
3. 实际调用 shopify_list_stores 核对店铺，再调用 shopify_graphql_query 只读查询 5 件状态为 ACTIVE 的商品，输出名称、真实变体价格、币种。选择其中一件分页读取全部变体，展示原始变体 ID、颜色和尺码（未配置的选项注明缺失）。
4. 报告实际配置路径、加载状态、工具调用结果和耗时。若失败，区分服务密钥 401、Shopify 上游授权错误与客户端加载问题，报告脱敏错误，不重复安装或无限重试。不得修改商品、订单、客户或库存，不调用批量导出、取消任务或 Mutation，不回显密钥。

配置结构（只合并此服务器条目，不能覆盖整个配置）：
```json
{
  "mcpServers": {
    "me-shopify": {
      "serverUrl": "https://shopify-mcp-gy3i.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <服务访问密钥>"
      },
      "enabledTools": [
        "shopify_list_stores",
        "shopify_graphql_query",
        "shopify_graphql_introspect"
      ]
    }
  }
}
```
