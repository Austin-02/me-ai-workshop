"""OFFLINE MOCK model outputs for local tests (no network, no Google Search, no billing).

The Petlibro fixture is hand-written to look like a model response for https://petlibro.com/ ; its wording follows
the public-page reference collected on 2026-11-13 (ge_pkg_v0.5.2/test/真实站点诊断参考_Petlibro.md). It is NOT a live
search result. Two entries are intentionally imperfect (homepage-only source; inference marked as observation) so the
deterministic evidence rules can be seen downgrading them to 待核实. Any other URL returns 「未获取」 for all items,
which mirrors the v0.5.2 fictional `.example` test cases.
"""
from __future__ import annotations

import json
import re

from google.genai import types

PETLIBRO_LINES = [
    "BRAND|Petlibro",
    "1|品类定位与主营产品：宠物智能用品：自动喂食器、饮水机、智能猫砂盆、宠物摄像头等产品线|https://petlibro.com/collections/all",
    "2|目标市场：美国站配送美国本土，并列出多个地区站|https://petlibro.com/pages/do-you-ship-to-countries-outside-the-united-states",
    "3|站点结构与内容：首页按类目导航，并设有博客与帮助中心|https://petlibro.com/",
    "4|转化路径与信任元素：商品详情页展示评论、规格与 FAQ，并写明 $99 以上免邮和退款保证|https://petlibro.com/products/polar-smart-wet-food-feeder-for-pets",
    "5|会员与私域入口：订阅邮件可获首单折扣；设有联盟计划页|https://petlibro.com/pages/about-discount-codes",
    "6|可见营销工具：联盟页提到 Impact 结算；推断建站平台为 Shopify|https://petlibro.com/pages/affiliate-program",
    'SIGNALS|{"category_code":"F","has_catalog":true,"has_faq_or_policy":true,"has_reviews_onsite":true,"has_subscribe_or_first_order":true,"has_social_accounts":false,"has_affiliate":true,"has_whatsapp_or_community":false,"has_store_locator":false,"has_marketplace_store":false}',
]
# grounding: item 3 is only supported by the homepage → rules downgrade it to 待核实; item 6 contains 推断 → 待核实.
PETLIBRO_SUPPORT = {1: "https://petlibro.com/collections/all", 2: "https://petlibro.com/pages/do-you-ship-to-countries-outside-the-united-states",
                    3: "https://petlibro.com/", 4: "https://petlibro.com/products/polar-smart-wet-food-feeder-for-pets",
                    5: "https://petlibro.com/pages/about-discount-codes", 6: "https://petlibro.com/pages/affiliate-program"}


def _mock_grounding(lines: list[str]) -> types.GroundingMetadata:
    chunks, sups = [], []
    for ln in lines:
        if ln[:1].isdigit():
            no = int(ln[0])
            chunks.append(types.GroundingChunk(web=types.GroundingChunkWeb(uri=PETLIBRO_SUPPORT[no], title="petlibro.com", domain="petlibro.com")))
            sups.append(types.GroundingSupport(segment=types.Segment(text=ln.rsplit("|", 1)[0]), grounding_chunk_indices=[len(chunks) - 1]))
    return types.GroundingMetadata(grounding_chunks=chunks, grounding_supports=sups)


def diagnosis_response(prompt: str):
    m = re.search(r"官网网址：(\S+)", prompt)
    url = m.group(1) if m else ""
    if "petlibro.com" in url:
        return "\n".join(PETLIBRO_LINES), _mock_grounding(PETLIBRO_LINES)
    return "\n".join(["BRAND|"] + [f"{i}|未获取|" for i in range(1, 7)] + ["SIGNALS|{}"]), None


def classify_response(prompt: str):
    """Keyword mapping for free-text answers (mock of the classifier agent)."""
    m = re.search(r"自定义回答：(.*)", prompt, re.S)
    text = m.group(1) if m else ""
    table = [("素材", "A"), ("利润率", "B"), ("毛利率", "B"), ("利润空间", "B"), ("ROAS", "B"), ("CAC", "B"),
             ("利润", "B"), ("毛利", "B"), ("SEO", "C"), ("流量", "C"), ("转化", "D"),
             ("复购", "E"), ("留存", "E"),
             ("客服", "F"), ("翻译", "G"), ("本地化", "G"), ("数据", "H"), ("人手", "I"), ("重复", "I")]
    for kw, code in table:
        if kw in text:
            return json.dumps({"pain1": code, "subpain": "X", "note": f"按你的描述归为痛点 {code}"}, ensure_ascii=False), None
    return json.dumps({"pain1": None, "subpain": "X", "note": "无法归类，按「不确定」处理"}, ensure_ascii=False), None


def _extract_tagged_json(prompt: str, tag: str) -> dict:
    m = re.search(rf"<<{tag}>>(.*?)<</{tag}>>", prompt, re.S)
    if m:
        return json.loads(m.group(1))
    start = prompt.find("{")
    if start >= 0:
        obj, _ = json.JSONDecoder().raw_decode(prompt[start:])
        if isinstance(obj, dict):
            return obj
    return {}


def step_qa_response(prompt: str):
    m = re.search(r"参考口径：(.*)", prompt, re.S)
    return (m.group(1).strip() if m else "你可以结合当前卡片点选，也可以继续用文字提问。"), None



def selection_dialogue_response(prompt: str):
    """Offline mock for Top-3 dialogue layer.

    Simulates general understanding from context + utterance concepts (not a product
    whitelist of exact user sentences). Prefer structured updates when the utterance
    clearly reframes diagnosis; otherwise answer in context.
    """
    ctx = _extract_tagged_json(prompt, "SELECTION_DIALOGUE_CTX")
    user = (ctx.get("user_message") or "").strip()
    ans = ctx.get("answers") or {}
    notes = "；".join(ctx.get("notes") or [])
    top_names = "；".join((t.get("name") or "") for t in (ctx.get("top3") or []))

    def _has_margin(s: str) -> bool:
        return any(k in (s or "") for k in ("利润率", "毛利率", "利润空间", "利润不高", "毛利", "利润低", "利润"))

    def _seo_ok(s: str) -> bool:
        su = (s or "")
        return any(k in su.upper() for k in ("SEO", "GEO", "自然流量", "搜索可见")) and any(
            k in su for k in ("还行", "还好", "不错", "都可以", "没问题", "不是问题", "不是缺口", "已经可以", "都还")
        )

    def _rediag(s: str) -> bool:
        return any(k in (s or "") for k in ("重新诊断", "重新评估", "再诊断", "重新帮我", "帮我重新", "重新看一下", "重新看下", "再帮我看"))

    def _reject_current_top(s: str) -> bool:
        return any(k in (s or "") for k in ("这三", "三个", "这几个", "这些方向", "这几个方向", "这三个方面", "候选")) and any(
            k in (s or "") for k in ("还行", "还好", "不错", "都可以", "都还", "不是主要", "不是缺口")
        )

    r1: dict = {}
    r2: dict = {}
    descs: list[str] = []
    recompute = False
    reply = ""

    # Fixture-side aid only: reuse correction extractor to simulate LLM understanding of reframes.
    try:
        from . import consult as _consult
        fake_st = {"answers": {
            "category": ans.get("category"),
            "channels": ans.get("channels") or ["A"],
            "pain1": ans.get("pain1"),
            "pain2": ans.get("pain2"),
            "data": ans.get("data"),
            "goal": ans.get("goal"),
            "team": ans.get("team"),
            "tech": ans.get("tech"),
            "stage": ans.get("stage"),
        }, "prefill": {}, "r2_draft": {}}
        corr = _consult.extract_explicit_answer_updates(user, fake_st)
        if corr.get("r1_updates"):
            r1.update(corr["r1_updates"])
            recompute = True
        if corr.get("r2_updates"):
            r2.update(corr["r2_updates"])
            recompute = True
        if corr.get("descriptions"):
            descs.extend(corr.get("descriptions") or [])
    except Exception:
        _consult = None
        pass

    if _has_margin(user) or _has_margin(notes):
        if ans.get("pain1") != "B" and r1.get("pain1") != "B":
            if not any(k in user for k in ("转化率低", "转化才是", "主要是转化", "就是转化")):
                r1["pain1"] = "B"
                descs.append("最大痛点按利润率相关压力理解为「ROAS 下滑/CAC 上升」")
                descs.append("已不再把「转化率低」作为主痛点")
                recompute = True

    if _seo_ok(user):
        if _has_margin(user) or _has_margin(notes) or ans.get("pain1") in ("D", "C", None) or r1.get("pain1") == "B":
            r1["pain1"] = "B"
            recompute = True
            descs.append("已把 SEO/自然流量方向视为非主要缺口")
        if any(k in user for k in ("相关", "吗", "？", "?")):
            reply = (
                "若你的主诉是利润率压力，SEO 对利润率通常是间接杠杆：它更影响流量与可见度，"
                "不一定是提升利润率的首要抓手。既然你觉得 SEO 已经还行，我会下调 SEO/内容向候选，"
                "改按利润率相关的投放效率与成本压力重新理解并重算优先场景。"
            )
        else:
            reply = (
                "明白，SEO 方向在你这边不是主要缺口。我会据此调整理解，优先围绕利润率相关压力重看候选，而不是继续推 SEO/内容向。"
            )

    if _rediag(user) or (_reject_current_top(user) and (_has_margin(user) or _has_margin(notes) or ans.get("pain1") == "D")):
        if _has_margin(user) or _has_margin(notes) or ans.get("pain1") in ("D", "B", None):
            r1["pain1"] = "B"
            descs.append("按利润率相关压力重新诊断，不再把当前转化向候选当主缺口")
        recompute = True
        if not reply:
            reply = (
                "收到，你认为当前这三个方向都不是主要缺口。我会按利润率相关压力重新诊断，并为你重算 Top 3；"
                "请看新的候选是否更贴近你要解决的问题。"
            )

    if not reply and (("SEO" in user.upper() or "seo" in user) and _has_margin(user) and any(k in user for k in ("相关", "吗", "？", "?"))):
        reply = (
            "结合你现在的主诉，利润率压力和 SEO 只有间接关系：SEO 更偏流量与可见度，"
            "对利润率的改善通常不是第一杠杆。更值得先看的是投放效率、获客成本或结构成本侧的机会；"
            "若你愿意，我可以按这个理解重算更贴近的候选。"
        )
        if ans.get("pain1") == "D" or _has_margin(notes):
            r1["pain1"] = "B"
            recompute = True

    if recompute and not reply:
        reply = "已按你补充的判断更新评估条件，并为你重新计算 Top 3 优先场景。"
    if not reply:
        # Definition / step questions: reuse deterministic grounded answers (fixture simulating LLM).
        try:
            from . import consult as _c2
            stage = ctx.get("stage") or "result"
            if _c2.is_question(user) and not (r1 or r2):
                fake_full = {
                    "answers": {
                        "category": ans.get("category"),
                        "channels": ans.get("channels") or ["A"],
                        "pain1": ans.get("pain1"),
                        "pain2": ans.get("pain2"),
                        "data": ans.get("data"),
                    },
                    "notes": ctx.get("notes") or [],
                    "slots": [],
                    "diagnosis": {},
                    "stage": stage,
                }
                reply = _c2._deterministic_step_answer(stage, user, fake_full)
        except Exception:
            pass
    if not reply:
        if _has_margin(notes) or _has_margin(user):
            reply = (
                "我记下了你的补充。当前仍按利润率相关压力（而非单纯转化率）理解优先场景。"
                "若要改条件或指定先深入的方向，直接说即可。"
            )
        else:
            reply = (
                "我记下了你的补充，我们仍在 Top 3 选定这一步。"
                "可以继续补充真实情况，或告诉我更想先深入哪一个方向。"
            )

    descs = list(dict.fromkeys([d for d in descs if d]))
    payload = {
        "recompute_top3": bool(recompute or r1 or r2),
        "r1_updates": r1,
        "r2_updates": r2,
        "descriptions": descs,
        "reply": reply,
    }
    return json.dumps(payload, ensure_ascii=False), None


def consult_response(prompt: str):
    """Offline mock responder for consult_advisor (reads session evidence from prompt JSON)."""
    ctx = _extract_tagged_json(prompt, "CONSULT_CTX")
    scn = ctx.get("scenario") or {}
    scn_name = scn.get("name", "当前场景")
    scn_desc = scn.get("desc", "业务辅助")
    fs = scn.get("first_step_directional", "小范围试点验证")
    diff = ctx.get("recorded_diff") or {}
    constraints = ctx.get("constraints") or []
    assumptions = ctx.get("assumptions") or []
    open_q = ctx.get("open_questions") or []
    user_msg = ctx.get("user_message") or ""

    parts: list[str] = []
    recorded: list[str] = []
    if diff.get("constraints"):
        recorded.append("约束（" + "；".join(diff["constraints"]) + "）")
    if diff.get("scope_notes"):
        recorded.append("范围收窄（" + "；".join(diff["scope_notes"]) + "）")
    if diff.get("facts"):
        recorded.append("补充事实（" + "；".join(diff["facts"]) + "）")
    if diff.get("assumptions"):
        recorded.append("假设更新（" + "；".join(diff["assumptions"]) + "）")
    if recorded:
        parts.append(
            f"已记入「{scn_name}」的咨询上下文：" + "；".join(recorded) + "。后续生成落地规划时会严格体现在范围边界、人机分工与风险控制章节中。"
        )

    if ctx.get("is_assumptions_inspection") or ("假设" in user_msg and any(w in user_msg for w in ("生成", "列出", "有哪些", "看看"))):
        assump_lines = "\n".join(f"- {a}" for a in assumptions) or "- 暂无额外假设"
        parts.append(f"**当前针对「{scn_name}」的工作假设清单：**\n{assump_lines}\n你可以直接告诉我哪条需要删除、修改或转为已确认事实。")
    elif any(w in user_msg for w in ("数据", "系统", "对接", "集成")):
        ka_label = scn.get("key_assets_label") or "现有商品与内容资料"
        dt_label = scn.get("data_threshold_label") or "平台后台基础导出"
        parts.append(
            f"在数据与系统层面，「{scn_name}」建议的数据基础为「{dt_label}」，核心资料包括「{ka_label}」（集成复杂度：{scn.get('integration', '低')}）。"
            "起步阶段建议先通过后台手工导出与脱敏文件验证闭环，确认产出稳定后再评估是否需要只读接口。"
        )
    elif any(w in user_msg for w in ("归纳", "聚类", "归类", "打标", "标签")):
        parts.append(
            f"在方法层面，「{scn_name}」通常按以下人机协同步骤归纳卖点与差评主题（不编造品牌实际结论）：\n"
            "- **脱敏资料准备**：由运营从后台导出目标商品评价或客服记录，剥离昵称、邮箱与订单号等个人标识（不预设具体抽样条数，数量待按实际样本确定）。\n"
            "- **买家原话高频归类**：可以从评论中识别买家提到的高频表述，将同义描述聚合为使用场景、正向认可点与购买顾虑候选簇，并保留原文片段索引。\n"
            "- **人工复核与终审应用**：由产品与品牌负责人抽样核对原文语境，确认无误后再转化为详情页卖点或客服标准答复。"
        )
    elif any(w in user_msg for w in ("流程", "审核", "分工", "怎么跑")):
        parts.append(
            f"在流程与人机分工上，建议围绕「{fs}」展开：由运营准备脱敏输入资料，AI 负责归纳或生成候选初稿，"
            "业务或品牌负责人完成人工复核后再进入线上发布环节，不设无人值守的自动外发。"
        )
    elif any(w in user_msg for w in ("风险", "合规", "安全")):
        note_extra = f"此外需注意：{scn['note']}。" if scn.get("note") else ""
        parts.append(
            f"「{scn_name}」的体验风险等级为「{scn.get('e_risk', '中')}」。关键控制点包括：输入前剥离顾客个人敏感信息、"
            f"对外内容与规则做人工终审、保留回退到原有人工流程的预案。{note_extra}"
        )
    elif any(w in user_msg for w in ("指标", "KPI", "效果", "时间", "周期", "预算")):
        parts.append(
            "关于周期、预算与 KPI：在未读取历史基线与内部排期前，不会预设具体周数、金额或目标百分比。"
            "落地规划中会给出与核心痛点挂钩的指标观察方向及前后对照方法，并将具体目标值、排期和预算列为待确认占位项。"
        )
    elif not recorded:
        c_tail = f"目前已记录你的约束：{'；'.join(constraints)}。" if constraints else ""
        parts.append(f"围绕「{scn_name}」（{scn_desc}），建议试点从「{fs}」切入。{c_tail}")

    if open_q:
        parts.append("当前仍可补充确认的事项：" + "；".join(open_q[:2]) + "。准备好后可随时说「生成详细落地规划」。")
    else:
        parts.append("若当前边界与前提已清楚，可随时说「生成详细落地规划」（默认提供 Markdown 下载，如需 HTML 可一并说明）。")
    return "\n\n".join(parts), None


def plan_response(prompt: str):
    """Offline mock responder for plan_writer (builds a complete DetailedPlanDraft JSON from session evidence)."""
    ctx = _extract_tagged_json(prompt, "PLAN_CTX")
    brand = ctx.get("brand") or "目标品牌"
    scn = ctx.get("scenario") or {}
    scn_name = scn.get("name", "核心营销场景")
    scn_desc = scn.get("desc", "营销分析与内容辅助")
    fs = scn.get("first_step_directional", "选取首批样本开展受控试点")
    ans = ctx.get("answers_labels") or {}
    pain1 = ans.get("pain1") or "核心营销痛点"
    pain2 = ans.get("pain2") or ""
    goal = ans.get("goal") or "近期业务提效与转化改善"
    channels = ans.get("channels") or ["独立站"]
    ch_text = "、".join(channels[:3])
    data_label = ans.get("data") or "平台后台导出"
    team_label = ans.get("team") or "现有业务团队"
    tech_label = ans.get("tech") or "轻量技术支持"
    constraints = ctx.get("constraints") or []
    scope_notes = ctx.get("scope_notes") or []
    facts = ctx.get("facts") or []
    assumptions = ctx.get("assumptions") or []
    unknowns = ctx.get("unknowns") or []
    open_q = ctx.get("open_questions") or []
    data_seed = ctx.get("data_rows_seed") or []
    metrics_seed = ctx.get("metrics_seed") or []
    sys_cat = ctx.get("systems_category") or "电商后台、内容管理与协作表格工具"

    goals = [
        f"围绕 {brand} 近期「{goal}」方向，针对主痛点「{pain1}」在 {ch_text} 场景落地「{scn_name}」，用结构化 AI 辅助缩短人工整理与改写链路。",
        f"通过受控小范围试点跑通「{scn_desc}」的人机协同闭环，沉淀适合 {brand} 团队复用的提示词规范、审核清单与复盘标准。",
    ]
    if pain2:
        goals.append(f"在产出结构与素材复用上兼顾次要痛点「{pain2}」，使试点结论可同步反哺关联业务环节。")

    in_scope = [
        f"首批试点切入动作：{fs}。",
        f"试点阵地聚焦于已确认渠道（{ch_text}）内选定的核心商品线与页面触点。",
        *[f"客户限定范围：{s}" for s in scope_notes],
    ]
    out_of_scope = [
        *[f"客户明确约束：{c}" for c in constraints],
        "严禁未经人工审核直接对外发布文案、修改商品承诺或自动触达终端顾客。",
        "试点阶段暂不进行跨系统双向自动写回开发，避免在验证期引入线上生产异常。",
    ]

    c_summary = f"；严格遵守「{'；'.join(constraints[:2])}」" if constraints else ""
    draft = {
        "goals": goals[:4],
        "in_scope": in_scope[:5],
        "out_of_scope": out_of_scope[:5],
        "facts_notes": facts[:5] or [f"已完成 {brand} 公开官网方向性观察，并锁定「{scn_name}」为当前深入场景。"],
        "assumptions_notes": assumptions[:5] or [f"试点期按「{data_label}」与「{team_label}、{tech_label}」条件采用文件导出方式推进。"],
        "unknowns_notes": unknowns[:5] or ["历史业务基线、内部审批流转时效、专项排期与预算均待客户内部进一步核实。"],
        "process_steps": [
            {"name": "样本筛选与脱敏", "trigger_input": f"从 {ch_text} 后台导出试点范围原始样本并剥离顾客隐私字段", "role": "场景运营负责人", "review_gate": "检查样本代表性与敏感信息清理完毕"},
            {"name": "品牌规范注入", "trigger_input": f"整理 {brand} 产品事实口径、禁用词表与客户业务边界", "role": "品牌与合规负责人", "review_gate": "确认提示词约束与客户红线一致"},
            {"name": "AI 结构化产出", "trigger_input": f"围绕「{scn_name}」执行归纳分析与候选初稿生成", "role": "AI 辅助工作流", "review_gate": "自动过滤编造承诺、违规词与格式异常"},
            {"name": "人工复核与签批", "trigger_input": "对照原始依据逐条核验 AI 初稿的事实准确性与调性", "role": "业务终审负责人", "review_gate": "人工签字确认通过后方可进入上线队列"},
            {"name": "灰度上线与复盘", "trigger_input": f"在 {ch_text} 选定试点触点应用并记录前后指标方向", "role": "运营与数据分析", "review_gate": "归档驳回案例并复盘迭代提示词规则"},
        ],
        "ai_does": [
            f"针对 {brand} 脱敏输入资料执行「{scn_desc}」，输出结构化主题归纳、卖点候选或改写初稿。",
            "为每条生成建议保留对应的原始资料片段线索，降低人工核查与溯源成本。",
        ],
        "human_does": [
            "逐条审核 AI 初稿的产品事实真实性、品牌表达调性及平台合规要求，决定采纳、改写或驳回。",
            f"掌控试点商品选择、最终线上后台发布确认与跨部门协同决策{c_summary}。",
        ],
        "rules_do": [
            "在原始资料进入模型前自动剥离邮箱、电话、订单号与内部成本机密信息。",
            "对每次任务的输入批次、规划与提示词版本、审核人结论做结构化留痕以便回溯。",
        ],
        "guardrail_note": f"控制底线：AI 仅产出分析与初稿，须经人工审核签字后方可对外使用；投放与预算绝不自动执行{c_summary}。",
        "data_rows": data_seed[:5] or [
            {"item": "核心业务样本资料", "source": "业务后台手工导出", "status": "待确认", "note": "试点启动前按最小范围导出并完成脱敏"},
            {"item": "品牌规范与合规禁用词表", "source": "品牌与运营团队整理", "status": "待确认", "note": "作为提示词边界与人工终审检查单"},
            {"item": f"基础分析记录（{data_label}）", "source": "站点或平台统计后台", "status": "已具备", "note": "用于试点前后同口径指标方向观察"},
        ],
        "systems": f"{sys_cat}（聚焦系统类别与现有后台导出能力，不绑定未确认的付费第三方工具）",
        "integration": f"适配当前「{tech_label}」条件，试点期采用「后台手工导出 → 本地脱敏与 AI 处理 → 人工终审后回填」零耦合模式{c_summary}；待验证有效后再评估只读接口自动化。",
        "security_permissions": [
            {"topic": "顾客隐私脱敏", "control": "导出样本进入模型前移除顾客姓名、邮箱、电话、地址等个人身份标识，仅保留业务文本与品类属性。"},
            {"topic": "发布权限隔离", "control": "初稿生成权限与线上商城/渠道发布权限分离，未经指定审核负责人批准的内容不得上线。"},
            {"topic": "产品与政策合规", "control": "涉及产品功能参数、售后保修、促销门槛的表述必须与官网正式页面及渠道规则逐一核对。"},
            {"topic": "脱敏日志留痕", "control": "系统运行日志仅记录场景编码、版本与状态，不落盘原始业务文本或商业机密。"},
        ],
        "phases": [
            {
                "name": "准备与样本对齐",
                "goal": f"锁定 {brand} 首批试点边界、脱敏样本规范与人工审核检查表",
                "dependency": "业务负责人确认试点对象范围并开放后台资料导出权限",
                "actions": [fs, "梳理品牌产品事实表、禁用词清单与客户红线约束并完成测试校准"],
                "exit": "最小可用脱敏样本集准备完毕且人工审核标准获负责人签字确认",
            },
            {
                "name": "小范围受控试点",
                "goal": f"在选定触点跑通「{scn_name}」人机协同闭环并验证初稿可用度",
                "dependency": "准备阶段准出完成且运营、品牌终审角色排期到位",
                "actions": ["按标准作业流批次生成候选初稿并执行人工逐条复核批注", "汇总常见驳回原因并迭代优化提示词与输入字段结构"],
                "exit": "AI 初稿人工审核通过表现趋于稳定且零合规与线上风险事故",
            },
            {
                "name": "复盘固化与评估扩展",
                "goal": "基于试点前后同口径观察结果决定是否沉淀 SOP 及扩充品类触点",
                "dependency": "完成完整试点观察窗口并收齐业务表现与团队工时反馈",
                "actions": ["开展试点前后核心观察指标方向与返工成本复盘", "输出标准化作业手册（SOP）并明确下一阶段扩围或调整建议"],
                "exit": "复盘报告与后续推广边界获业务负责人正式评审通过",
            },
        ],
        "roles": [
            {"role": "业务与品牌负责人", "responsibility": f"拍板试点范围边界、审批终稿上线资格与阶段准出决策{c_summary}", "stage_focus": "启动定界、上线终审与复盘拍板"},
            {"role": "场景运营执行", "responsibility": f"负责 {ch_text} 试点样本导出、AI 辅助初稿作业、修改归档与日常跟进", "stage_focus": "全阶段日常执行与样本迭代"},
            {"role": "内容与合规审核", "responsibility": "核查产品事实描述、品牌语气一致性及各渠道规则合规性", "stage_focus": "准备期立标与试点期逐批复核"},
            {"role": "数据与技术支持", "responsibility": f"结合「{tech_label}」条件协助数据脱敏脚本或表格规范及前后口径核对", "stage_focus": "准备期规范支持与复盘期统计核对"},
        ],
        "deliverables": [
            f"《{brand} - {scn_name}》试点范围界定书、脱敏样本字段规范与输入模板",
            "定制化提示词模板、品牌合规禁用词清单与人工审核检查表（Checklist）",
            "试点批次经人工终审通过的定稿产物归档及驳回修改原因台账",
            "试点前后同口径效果方向复盘简报与标准作业流程（SOP）文档",
        ],
        "acceptance": [
            "流程合规性：全部对外或入库产出均具备完整人工终审记录，严格兑现客户设定的范围与系统红线。",
            "产出可用性：AI 初稿论据均可溯源至真实输入样本，无编造产品参数、虚假政策或违规承诺。",
            "协同提效性：运营与审核团队确认初稿结构清晰、人工返工负担较纯手工作业呈改善趋势。",
        ],
        "experiment_design": f"优先在 {ch_text} 试点对象上采用「上线前同口径历史基线 vs 试点期表现」纵向对比；若同产品线具备体量相近对象，同步保留纯人工对照组以剔除大盘流量与季节波动干扰。",
        "metrics": metrics_seed[:4] or [
            {"name": "核心业务转化观察指标", "direction": "上升", "experiment": "试点前历史基线 vs 试点期同口径对比", "why": f"直接反映「{pain1}」在试点触点上的改善方向"},
            {"name": "AI 初稿人工一次通过表现", "direction": "上升", "experiment": "按试点批次统计初稿采纳与返工原因", "why": "衡量提示词规范与输入资料对业务需求的贴合度"},
            {"name": "内容或方案准备流转耗时", "direction": "下降", "experiment": "对比试点前后同类任务人工处理链路", "why": "验证人机分工对团队重复作业负担的缓解作用"},
        ],
        "risks": [
            f"若初期导出的历史资料字段残缺或噪声较多，可能导致「{scn_name}」初稿颗粒度偏粗、人工补充工作量增加。",
            "试点窗口内若遇大促调价、库存波动或投放结构调整，可能混杂并干扰指标方向归因。",
            "多角色协同审核若缺乏统一检查单，初期可能出现审核尺度不一致导致流转放缓。",
        ],
        "rollback": "一旦出现初稿质量显著波动、线上顾客负向反馈或合规争议，立即暂停 AI 初稿进入发布队列，在渠道后台一键恢复上线前备份版本并切回原有人工撰审流程。",
        "open_questions": (
            open_q[:4]
            + [
                "【排期与里程碑待确认】准备、试点与复盘各阶段的计划启动节点及内部人员排期待确认。",
                "【预算与资源待确认】专项人力投入、工具或模型调用配额及预算归属口待确认。",
                "【基线与 KPI 阈值待确认】试点前核心业务指标历史基线与期望达成的考核口径待确认。",
                "【终审签字与权限待确认】样本导出审批人及最终线上发布签字责任人名单待确认。",
            ]
        )[:8],
    }
    return json.dumps(draft, ensure_ascii=False), None
