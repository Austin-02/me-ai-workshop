# WP03-01 数据导入指令

请将以下目录的五张 Shopify 模拟经营 CSV 导入 BigQuery：
https://github.com/Austin-02/me-ai-workshop/tree/main/03-demo-data

先读 workshop-context/environment.md，使用客户确认的数据项目；没有记录时一次确认目标并保存。默认建议独立数据集 shopify_demo，区域按客户环境确定。需要登录时打开浏览器由我手动完成，成功后继续；权限不足请说明，不改用其他项目。

本指令授权建集、建表及加载数据。读取 README 和数据字典，自动完成依赖、Schema 和导入；已有相同且完整数据则复用，遇到不同内容的同名表先询问，保留其他数据。

实际校验行数：products 536、customers 1359、orders 1904、order_items 2679、inventory 3120，并核对主外键、金额及库存平衡。自动解决常规执行问题，不逐表确认，不为报告重复加载。

保存 workshop-context/bigquery-import-result.md：实际项目、数据集、区域、完整表名、行数、已有 Job ID 及校验状态。只有实际入仓校验通过才标成功，简短汇报结果，供新会话直接使用。
