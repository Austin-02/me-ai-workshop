"""Option labels for the AIDEA question set (from v0.6_draft instructions). Codes and scoring are unchanged;
labels containing numbers were rewritten as directional wording per user preference (2026-11-13)."""
CATEGORY = {"A": "服饰鞋包", "B": "美妆个护", "C": "3C 电子", "D": "家居园艺", "E": "户外运动", "F": "母婴宠物",
            "G": "食品保健", "H": "其他"}
CHANNELS = {"A": "独立站", "B": "Amazon 等平台", "C": "Meta 广告", "D": "Google/YouTube 广告", "E": "TikTok",
            "F": "邮件/短信", "G": "WhatsApp 等私域", "H": "达人/联盟", "I": "线下/分销", "J": "社媒自然内容"}
PAINS = {"A": "素材产出慢/贵", "B": "ROAS 下滑/CAC 上升", "C": "自然流量弱（SEO/AI 搜索）", "D": "转化率低",
         "E": "复购留存低", "F": "客服量大", "G": "多语言本地化成本高", "H": "数据分散看不清", "I": "人手不够、重复工作多"}
GOALS = {"A": "拉新", "B": "广告效率", "C": "网站转化", "D": "复购/LTV", "E": "降本提效", "F": "新市场"}
DATA = {"A": "只用各平台后台", "B": "有 GA4，转化追踪基本可用", "C": "再加上 ESP/CRM，能分群", "D": "数据已打通"}
ASSETS = {"1": "商品目录", "2": "素材库", "3": "客服记录", "4": "品牌规范", "5": "FAQ/政策", "6": "评论可导出",
          "7": "退货记录可导出"}
TEAM = {"A": "小团队", "B": "中等规模团队", "C": "团队规模较大"}  # directional labels (user pref 2026-11-13; codes unchanged)
TECH = {"1": "没有技术支持", "2": "外包/兼职", "3": "内部有技术"}
STAGE = {"1": "起步期", "2": "增长期", "3": "成熟期"}
UNSURE_CODE = "X"
UNSURE_LABEL = "不确定 / 都有一点"

# Defaults when a question is skipped (must be written into 「假设」)
DEFAULTS = dict(data="A", team="B", tech="1", stage="2", subpain="不确定")
GOAL_FROM_PAIN = {"A": "A", "G": "A", "B": "B", "C": "A", "D": "C", "E": "D", "F": "E", "H": "E", "I": "E"}
