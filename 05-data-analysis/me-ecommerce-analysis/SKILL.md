---
name: me-ecommerce-analysis
description: Analyze DTC ecommerce sales, customers, discounts and inventory from authorized BigQuery history, current Shopify MCP data, or both according to the user's question. Use for operating reports, trends, product rankings, repeat purchases, current prices and stock, and combined historical/current analysis in Chinese or English.
metadata:
  version: "0.2.2"
---

# ME 电商经营分析 Skill

版本 0.2.2。按用户需求完成可复核的只读经营分析，默认用用户语言直接交付结论。规则更新不代表 Anti 或 GE 实测通过。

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

Anti 中先读取 workshop-context/environment.md，再核对 bigquery-import-result.md 的成功目标与当前环境一致。部署到云端时使用已绑定的环境配置，不要求读取客户本地文件。BQ 交接需提供实际导入且校验通过的项目、数据集、区域、五张完整表名和连接方式。失败/未知状态不得当成功；缺失时请用户确认具体数据目标，不跨企业扫描，不猜默认项目，不自动导入。后续只核验本题所需目标、字段及范围；已确认且未变化的信息不重复扫描。

复用当前有效认证，不主动重复登录。若未登录、会话失效或出现 invalid_grant / invalid_rapt / Reauthentication required，立即发起浏览器登录，等待我手动选择账号、完成验证和授权；成功后验证连接并自动继续，不再询问是否继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。浏览器不能自动打开时给出登录链接。不收集密码、验证码、Token，不搜索其他凭证或终端历史；权限不足与认证失效分开报告，不通过反复登录解决权限问题。

云端 Agent 使用已绑定数据集与获授权运行身份，无本地浏览器时报告身份配置阻塞，不对 GE 学员反复发起本机登录。

## 3. 高效执行

已授权范围内的只读查询直接执行，不逐次确认 SQL、商品清单或工具选择。复用工作空间交接和已验证连接，合并必要查询，不重复安装、导入、扫描项目或探测协议；优先使用已可用的 CLI/SDK，必要时用一次脚本编排，不为提速临时切换环境。遵守平台网络与权限审批，不绕过沙箱。中间只给简短进度或必要异常，最终集中给结果、来源、SQL/Job ID。

- 按任务读取 [数据字典](references/data_dictionary.md)、[分析指南](references/analysis-guide.md) 或 [联合分析规则](references/combined-analysis.md)，不每次重读全部源码。
- 复用已加载 MCP 工具及 schema；仅连接失效、版本改变或工具缺失时重新发现。初始化与必要分页由实际客户端按协议处理，不跳过握手。
- Top N 商品与变体表现尽量合并 SQL，先聚合再排名，防止一对多关联放大金额。当前商品按已知 ID 或 handle 批量查询并取需要的字段；服从查询成本、分页和限流，不承诺一次取回所有数据。
- 一个任务内连续执行到结果，用户无须逐步确认。存在未匹配变体时保留可回答的单源部分，只有实质影响需求的歧义才询问；认证、目标冲突或权限不足时集中报告。不得隐藏失败或无限重试。
- 客户现场使用轻量模式：只完成用户所问分析，不额外执行部署回归、四项路由测试、全库质量扫描或长篇审计。优先复用本次查询已返回的聚合、Job ID 和调用信息；为报告收集证据不另发查询。发现结果矛盾才做一次针对性核对，没有新条件不重复试探。
- 不承诺 40 秒完成或固定节省比例；需要评估速度时记录认证、BQ、MCP、关联及报告各阶段实际耗时。

## 4. 指标、权限和证据边界

仅执行普通只读 BQ SELECT/WITH…SELECT 与 Shopify GraphQL query。禁止 DDL/DML、导出、远程函数、批量导出、取消任务、Mutation 及跨未授权范围查询。不能只依赖工具名/描述的 readOnlyHint；shopify_graphql_query 的 bulkOperationCancel 例外也不得调用。

- 日期范围先确定为 start_date（含）与 end_date（不含），所有相关汇总/明细复用同一过滤结果，结果带期间。全历史和单月结果分开，不把全年数字填入月度表。商品订单数使用 COUNT(DISTINCT order_id)，不得用销量或明细行数代替；分变体订单数可能重叠，不相加当商品订单数。
- 利用当前返回结果在本地核对：同商品、同期间且覆盖全部变体时，销量/净额明细之和必须等于商品汇总；部分匹配时分别标全量与已匹配小计。重复在变体行展示的商品合计只取一次。冲突时暂停受影响结论，定向复查，不要求客户人工算数。
- discount_amount 为折扣，不是退款；教学表无退款字段时不输出退款金额，不把净销售额称作已核验实收现金。
- 订单数按 orders 粒度；净销售额 SUM(orders.net_sales)；销量 SUM(order_items.quantity)；客单价净销售额/订单数；折扣率 SUM(discount_amount)/SUM(gross_sales)；金额按 USD NUMERIC。
- 商品贡献用 SUM(order_items.line_net)，不能一对多 join 后累加订单头金额；款式按 product_id、变体按教学 variant_id；SKU 为空或重复，不单独作为关联键。
- 全期买家复购率与月回购订单占比区分；库存先按月/变体聚合，不能跨月累加月末库存；月末零库存不等于整月缺货。
- BQ 为 2025-11 至 2026-10 模拟交易及库存、目录快照。“最近一个月”以数据最大日期确定最近完整月；当前 Shopify 查询使用实际查询时间，分别注明日期、币种及库存口径。
- BQ 教学 ID 不能当 Shopify 原始 ID，按联合规则核验一对一关系；不根据模糊名称或空/重复 SKU 猜测。匹配缺失/歧义明确列出，不丢掉行后称全部匹配。
- 当前价与历史成交均价比较只说明口径差异，不直接称涨价；库存指明 location、available/on_hand 或汇总定义。模拟销量与实时库存的组合用于教学，不能声称真实补货量、缺货损失或真实经营表现。
- 缺少成本、广告、流量等数据，不计算利润、ROAS、CAC、CVR、真实 LTV 或因果增量；只有实际查询字段与足够证据才能计算。

## 5. 分析及输出

覆盖经营概览、月趋势、商品贡献、客户/复购、折扣、历史库存及当前商品/价格/库存。默认简单问题直接回答；综合报告给结论汇总表、跨源匹配与差异、1–3 个有依据的洞察和优先动作。事实、假设与需补数据分开。

正文只给直接结论、小表及必要限制；不打印原始 JSON、schema 或调试日志。已有来源、期间、SQL/Job ID、MCP 工具与时间及必要匹配信息写入本地交接或简短来源说明，不为长篇附录重复查数。新问题变化条件或需要实时值时重新查询。

工作坊综合报告保存至当前工作空间 workshop-context/business-analysis-result.md，联合分析另保存 combined-analysis-result.md（本次来源、各项通过/失败状态、范围、查询证据、匹配方式及真实耗时，不含密钥）。分别记录本题实际使用的数据源，未执行的不写 PASS；客户现场不为凑齐三种来源追加测试，不把报告保存成功当作数据查询通过。用户有输出要求时优先遵循。

PPT 交付由 aidea-ppt-me 完成，先给其已核验数据及来源；遵循该 PPT 流程，不自动生成 PPT。

## 6. GE Agent 复用

封装本 Skill 及完整 references，显式绑定授权 BQ 数据集和云端可访问的 Shopify 服务/工具。秘密配置与指令分离，运行时不依赖 Anti 本机目录、用户 ADC、refresh_token 或 GitHub 在线读取。WP05 可由 Anti 自动创建工程、配置 MCP 客户端及依赖并修复兼容性，不依赖维护者模板或工程交接；客户侧仅做部署 Prompt 的最小通路检查，不为缺少模板阻塞。扩展完整路由/协议/隔离回归按研发需要另行执行。当前问题的回答按实际已用来源记录，Anti 成功不代表 GE 成功。若仅批准 BQ 部署，只验证 BQ，不标记双数据源通过。
