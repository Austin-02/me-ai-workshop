# ME Shopify 商品 MCP

选做 WP03 时，复制 [安装指令](install-prompt.md) 给桌面版 Antigravity 即可。安装和首次查询都不需要 Shopify 凭证或讲师解锁。跳过本模块不影响 BQ-only 分析。

## 查询范围

本地 me-shopify 以 stdio 连接 Anti，只开放 `shopify_storefront_products`。通过 [Shopify Storefront API](https://shopify.dev/docs/storefronts/headless/building-with-the-storefront-api) 读取 meet-wear-me.myshopify.com 的实时公开商品、价格、币种、变体、选项与可售情况。没有后台 ACTIVE 状态、精确库存、订单或客户数据。

## 运行记录

2026-12-16 在隔离用户目录中测试了安装、重复安装、卸载、同名配置保护和 MCP 客户端查询。目标店铺返回 5 件商品，每件 5 个变体，币种 USD。学员设备的安装权限、网络和 Anti 界面刷新需按实际环境判断。

[本地安装与移除说明](anti-install/README.md) · [实战手册 WP03](../prompts/ANTIGRAVITY-PROMPTS.md#wp03-01-远程连接与首次查询)

[旧版远程测试记录](../08-testing/2026-12-03-remote-shopify-mcp.md) 与远程配置示例仅说明旧方案，当前学员版不连接 Render，也不使用原密钥。更换安装版本不会撤销旧服务的授权。
