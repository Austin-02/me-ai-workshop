---
name: me-ecommerce-analysis
description: Analyze DTC ecommerce sales, customers, discounts and inventory from authorized BigQuery history, current Shopify MCP data, or both according to the user's question. Use for operating reports, trends, product rankings, repeat purchases, current prices and stock, and combined historical/current analysis in Chinese or English.
metadata:
  version: "0.2.0"
---

# ME 电商经营分析 Skill

版本 0.2.0。按用户需求完成可复核的只读经营分析，默认用用户语言直接交付结论。规则更新不代表 Anti 或 GE 实测通过。

## 1. 选择数据源

| 用户问题 | 执行方式 |
|---|---|
| 历史销售、订单、复购、折扣、历史库存 | 查询 BQ |
| 当前商品、变体、目录价格、当前库存 | 调用已连接的 Shopify MCP |
| 历史表现结合当前状态 | 查询 BQ 和 Shopify，并验证关联 |
| 明确“仅使用 BQ”或“暂不调用 Shopify” | 只使用 BQ，不因 Shopify 未连接阻塞 |
| 明确仅使用 Shopify | 不为此要求导入 BQ |

只检查本次需要的数据源。不要每次自动安装或重连 MCP；服务配置由 WP02/部署流程负责。必要数据源不可用时说明缺失范围，能够独立回答的部分继续，联合部分标为未完成；不能用历史快照冒充当前数据。只有实质影响结论的歧义才询问。

## 2. 复用上下文与人工登录

BQ 优先读取同一工作空间 workshop-context/bigquery-import-result.md，取得实际导入且校验通过的项目、数据集、区域、五张完整表名和连接方式。失败/未知状态不得当成功；缺失时请用户确认具体数据目标，不跨企业扫描，不猜默认项目，不自动导入。后续以最少必要查询核验目标、字段及数据范围。

复用当前有效认证，不主动重复登录。若未登录、会话失效或出现 invalid_grant / invalid_rapt / Reauthentication required，立即发起浏览器登录，等待我手动选择账号、完成验证和授权；成功后验证连接并自动继续，不再询问是否继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。浏览器不能自动打开时给出登录链接。不收集密码、验证码、Token，不搜索其他凭证或终端历史；权限不足与认证失效分开报告，不通过反复登录解决权限问题。

云端 Agent 使用已绑定数据集与获授权运行身份，无本地浏览器时报告身份配置阻塞，不对 GE 学员反复发起本机登录。

## 3. 高效执行

已授权范围内的只读查询直接执行，不逐次确认 SQL、商品清单或工具选择。复用工作空间交接和已验证连接，合并必要查询，不重复安装、导入、扫描项目或探测协议；优先使用已可用的 CLI/SDK，必要时用一次脚本编排，不为提速临时切换环境。遵守平台网络与权限审批，不绕过沙箱。中间只给简短进度或必要异常，最终集中给结果、来源、SQL/Job ID。

- 按任务读取 [数据字典](references/data_dictionary.md)、[分析指南](references/analysis-guide.md) 或 [联合分析规则](references/combined-analysis.md)，不每次重读全部源码。
- 复用已加载 MCP 工具及 schema；仅连接失效、版本改变或工具缺失时重新发现。初始化与必要分页由实际客户端按协议处理，不跳过握手。
- Top N 商品与变体表现尽量合并 SQL，先聚合再排名，防止一对多关联放大金额。当前商品按已知 ID 或 handle 批量查询并取需要的字段；服从查询成本、分页和限流，不承诺一次取回所有数据。
- 一个任务内连续执行到结果，用户无须逐步确认；认证、目标冲突、缺少权限或无法唯一匹配等才报告阻塞。不得隐藏失败或无限重试。
- 不承诺 40 秒完成或固定节省比例；需要评估速度时记录认证、BQ、MCP、关联及报告各阶段实际耗时。

## 4. 指标、权限和证据边界

仅执行普通只读 BQ SELECT/WITH…SELECT 与 Shopify GraphQL query。禁止 DDL/DML、导出、远程函数、批量导出、取消任务、Mutation 及跨未授权范围查询。不能只依赖工具名/描述的 readOnlyHint；shopify_graphql_query 的 bulkOperationCancel 例外也不得调用。

- 订单数按 orders 粒度；净销售额 SUM(orders.net_sales)；销量 SUM(order_items.quantity)；客单价净销售额/订单数；折扣率 SUM(discount_amount)/SUM(gross_sales)；金额按 USD NUMERIC。
- 商品贡献用 SUM(order_items.line_net)，不能一对多 join 后累加订单头金额；款式按 product_id、变体按教学 variant_id；SKU 为空或重复，不单独作为关联键。
- 全期买家复购率与月回购订单占比区分；库存先按月/变体聚合，不能跨月累加月末库存；月末零库存不等于整月缺货。
- BQ 为 2025-11 至 2026-10 模拟交易及库存、目录快照。“最近一个月”以数据最大日期确定最近完整月；当前 Shopify 查询使用实际查询时间，分别注明日期、币种及库存口径。
- BQ 教学 ID 不能当 Shopify 原始 ID，按联合规则核验一对一关系；不根据模糊名称或空/重复 SKU 猜测。匹配缺失/歧义明确列出，不丢掉行后称全部匹配。
- 当前价与历史成交均价比较只说明口径差异，不直接称涨价；库存指明 location、available/on_hand 或汇总定义。模拟销量与实时库存的组合用于教学，不能声称真实补货量、缺货损失或真实经营表现。
- 缺少成本、广告、流量等数据，不计算利润、ROAS、CAC、CVR、真实 LTV 或因果增量；只有实际查询字段与足够证据才能计算。

## 5. 分析及输出

覆盖经营概览、月趋势、商品贡献、客户/复购、折扣、历史库存及当前商品/价格/库存。默认简单问题直接回答；综合报告给结论汇总表、跨源匹配与差异、1–3 个有依据的洞察和优先动作。事实、假设与需补数据分开。

正文不打印原始 JSON、schema 或逐条调试日志；附录保留实际来源、范围、SQL/Job ID、MCP 工具/查询时间、匹配统计、失败项。新问题变化条件则重新查询。

工作坊综合报告保存至当前工作空间 workshop-context/business-analysis-result.md，联合分析另保存 combined-analysis-result.md（本次来源、各项通过/失败状态、范围、查询证据、匹配方式及真实耗时，不含密钥）。BQ-only、Shopify-only、联合分别验收，不把报告保存成功当作数据查询通过。用户有输出要求时优先遵循。

PPT 交付由 aidea-ppt-me 完成，先给其已核验数据及来源；遵循该 PPT 流程，不自动生成 PPT。

## 6. GE Agent 复用

封装本 Skill 及完整 references，显式绑定授权 BQ 数据集和云端可访问的 Shopify 服务/工具。秘密配置与指令分离，运行时不依赖 Anti 本机目录、用户 ADC、refresh_token 或 GitHub 在线读取。分别验证本地、部署后和 GE 最终用户实际查询，Anti 成功不代表 GE 成功。若仅批准 BQ 部署，只验证 BQ，不标记双数据源通过。
