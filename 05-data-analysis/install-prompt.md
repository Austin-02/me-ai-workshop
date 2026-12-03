# WP04-01 安装并测试经营分析 Skill

2026-12-03 修订：浏览器手动登录、读取本地导入交接、先测仅 BQ 分析；修订版待实测。

请在当前 Antigravity 工作空间安装并测试 ME 电商经营分析 Skill（me-ecommerce-analysis）：
https://github.com/Austin-02/me-ai-workshop/tree/main/05-data-analysis/me-ecommerce-analysis

先读取当前工作空间 workshop-context/bigquery-import-result.md，取得上一环节实际导入的 Project、Dataset、区域、表名和执行状态。仅当记录为实际导入及校验通过时继续；文件缺失、仍为失败/未确认或无实际表名时，报告需要先完成数据导入，不猜测项目，不跨项目扫描，也不重新导入。账号或数据目标与本轮分配不符时先确认。

如 Google Cloud 未登录、会话失效，或出现 invalid_grant、invalid_rapt、Reauthentication required，立即停止依赖认证的操作，发起浏览器登录，让我手动选账号并完成授权后再继续。按实际工具区分 CLI 与 ADC；两者都需要时可用 gcloud auth login --update-adc --force。若无法自动打开浏览器，给出登录链接；不索取密码、验证码或 Token，不在后台等待密码，不搜索其他凭证或终端历史。登录后验证账号和目标项目权限；权限不足则停止并说明缺项，不自动切换项目或扩权。

检查 Skill 源码及 references，按当前 Anti 支持的目录安装完整技能，保留自定义内容；已经安装同一版本且文件完整时跳过重复安装。将交接文件内已确认的数据范围用于本次调用，核验五表结构、期间和币种后，实际仅查询 BQ 经营概览：净销售额、订单数、销量、客单价、购买人数；暂不调用 Shopify。

报告安装路径和版本、识别/调用状态、实际 SQL、结果、Job ID（可取得时）及异常。将结果保存到 workshop-context/business-analysis-result.md，包含数据来源、期间、币种和测试状态，供新会话复用；不保存凭证。Skill 文件安装成功不等于查询通过。
