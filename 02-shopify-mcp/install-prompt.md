# WP02-01 ME Shopify 远程 MCP 连接 Prompt

2026-12-03 修订。远程协议及商品读取已验证；Anti 客户侧首次体验待测试。

公开仓库保存模板。讲师在受控分发前，将下方两处 `<服务访问密钥>` 替换为本次教学密钥，向学员提供完整 Prompt；无需学员编辑 JSON 或创建 Shopify App。若对话已提供密钥，Anti 可直接使用。

请为当前 Antigravity 配置并连接 ME Shopify 远程 MCP，随后完成商品查询测试。

连接信息：
- 服务名：me-shopify
- MCP 端点：https://shopify-mcp-gy3i.onrender.com/mcp
- 协议：Streamable HTTP
- 认证：Authorization: Bearer <服务访问密钥>
- 目标店铺：meet-wear-me.myshopify.com
使用本次对话中已提供的服务访问密钥；若没有，先让我提供一次密钥，不要把占位符写入生效配置。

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
