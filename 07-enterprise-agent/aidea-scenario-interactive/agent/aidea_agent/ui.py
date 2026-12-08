"""Deterministic A2UI v0.9 surfaces (basic-catalog components inside the Gemini Enterprise composite catalog).

The model never writes A2UI JSON here: every form is built in code and validated against the official
composite catalog with the a2ui SDK before it is sent (fail closed → text fallback).
Client actions come back as {"version":"v0.9","action":{"name":..., "context":{...}}} (see executor).
"""
from __future__ import annotations

import json
import os
from typing import Any

from a2a.types import Part, TextPart
from a2ui.a2a import to_a2a_parts
from a2ui.constants import A2UI_CLOSE_TAG, A2UI_OPEN_TAG
from a2ui.core.schema import ProtocolVersion
from a2ui.inference_formats.direct_json import DirectJsonFormatFactory
from a2ui.processor import A2uiGenerator, CatalogConfig
from a2ui.utils import to_version_number

from . import options as O
from . import scoring

VERSION = ProtocolVersion.V0_9
CATALOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "gemini_enterprise_composite_catalog.json")
_GEN = A2uiGenerator([CatalogConfig.from_path(catalog_path=CATALOG_PATH, protocol_version=VERSION)],
                     inference_format_factory=DirectJsonFormatFactory())
PROCESSOR = _GEN.create_processor({f"v{to_version_number(VERSION)}": {"supportedCatalogIds": [c.transformed_catalog.catalog_id for c in _GEN.catalogs]}})
CATALOG_ID = PROCESSOR.active_catalogs[0].catalog_id


def to_parts(lead_text: str, messages: list[dict]) -> list[Part]:
    """Validate A2UI messages against the catalog and convert to A2A parts (raises on invalid UI)."""
    payload = (lead_text or "") + "\n" + A2UI_OPEN_TAG + json.dumps(messages, ensure_ascii=False) + A2UI_CLOSE_TAG
    parsed = PROCESSOR.parse_response(payload)
    return to_a2a_parts(parsed, VERSION)


class _B:
    """Tiny builder for one surface."""

    def __init__(self, surface_id: str):
        import uuid
        self.sid = f"{surface_id}-{uuid.uuid4().hex[:6]}"
        self.components: list[dict] = []
        self.data: dict[str, Any] = {}
        self._n = 0

    def _id(self, p):
        self._n += 1
        return f"{p}-{self._n}"

    def text(self, t, variant="body"):
        i = self._id("t")
        self.components.append({"id": i, "component": "Text", "text": t, "variant": variant})
        return i

    def divider(self):
        i = self._id("d")
        self.components.append({"id": i, "component": "Divider"})
        return i

    def choice(self, key, label, opts: dict[str, str], multi=False, value=None, chips=True):
        i = self._id(f"c-{key}")
        self.data[key] = list(value or [])
        self.components.append({"id": i, "component": "ChoicePicker", "label": label,
                                "variant": "multipleSelection" if multi else "mutuallyExclusive",
                                "displayStyle": "chips" if chips else "checkbox",
                                "options": [{"label": v, "value": k} for k, v in opts.items()],
                                "value": {"path": f"/{key}"}})
        return i

    def q(self, title, key, opts, multi=False, value=None, chips=True, first=False):
        """Heading + picker. GE does not render ChoicePicker.label, so add a visible heading."""
        tag = "可多选" if multi else "单选"
        ids = [] if first else [self.divider()]
        ids.append(self.text(f"**{title}**（{tag}）"))
        ids.append(self.choice(key, title, opts, multi=multi, value=value, chips=chips))
        return ids

    def field(self, key, label, long=False, value="", regexp=None):
        i = self._id(f"f-{key}")
        self.data[key] = value
        comp = {"id": i, "component": "TextField", "label": label, "value": {"path": f"/{key}"},
                "variant": "longText" if long else "shortText"}
        if regexp:
            comp["validationRegexp"] = regexp
        self.components.append(comp)
        return i

    def button(self, label, event, ctx_keys: list[str], primary=True, extra_ctx: dict | None = None):
        ti = self.text(label)
        i = self._id("b")
        ctx = {k: {"path": f"/{k}"} for k in ctx_keys}
        ctx.update(extra_ctx or {})
        self.components.append({"id": i, "component": "Button", "child": ti, "variant": "primary" if primary else "borderless",
                                "action": {"event": {"name": event, "context": ctx}}})
        return i

    def link_button(self, label, url):
        ti = self.text(label)
        i = self._id("b")
        self.components.append({"id": i, "component": "Button", "child": ti, "variant": "primary",
                                "action": {"functionCall": {"call": "openUrl", "args": {"url": url}, "returnType": "void"}}})
        return i

    def row(self, children):
        i = self._id("r")
        self.components.append({"id": i, "component": "Row", "children": children, "justify": "start"})
        return i

    def messages(self, children: list[str]) -> list[dict]:
        self.components.append({"id": "col", "component": "Column", "children": children})
        self.components.append({"id": "root", "component": "Card", "child": "col"})
        return [
            {"version": "v0.9", "createSurface": {"surfaceId": self.sid, "catalogId": CATALOG_ID}},
            {"version": "v0.9", "updateComponents": {"surfaceId": self.sid, "components": self.components}},
            {"version": "v0.9", "updateDataModel": {"surfaceId": self.sid, "path": "/", "value": self.data}},
        ]


URL_REGEXP = r"^(https?://)?[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/.*)?$"


def start_form(note: str = "", url: str = "", basics: str = "") -> list[dict]:
    b = _B("aidea-start")
    kids = [b.text("AI 化营销场景识别", "h3"),
            b.text("用飞书深诺 Meet Social 的 AIDEA 方法，帮你识别优先 AI 营销场景，选定单场景深入咨询，产出详细落地规划并按确认版本生成可编辑 PPT。"),
            b.text("**怎么用**：① 填官网网址做快速诊断　② 补充核心信息　③ 从 Top 3 中选定场景深入咨询，产出落地规划与 PPT。\n"
                   "每一步都可以直接点选卡片，也可以随时在对话框用自然语言补充背景、询问选项含义/推荐依据、暂停讨论或修改前面的回答，无需一次粘贴长段材料。", "caption")]
    if note:
        kids.append(b.text(note, "caption"))
    kids += [b.divider(),
             b.text("**官网网址**（必填）", "body"),
             b.field("url", "例如 https://www.yourbrand.com 或 yourbrand.com", regexp=URL_REGEXP, value=url or ""),
             b.text("**补充信息**（选填）", "body"),
             b.field("basics", "可写品类、目标市场、主要渠道，或直接粘贴首页/商品页文字。不需要经营数据和联系方式。", long=True, value=basics or ""),
             b.button("开始网站诊断", "submit_url", ["url", "basics"], extra_ctx={"prompt": "开始网站诊断"})]
    return b.messages(kids)


STATUS_SHORT = {"来自官网": "来自官网", "需客户确认": "需客户确认", "未获取到": "未获取到", "客户提供": "客户提供"}
NOT_FOUND = "未在官网找到公开信息"
ACCESS_NOTE = {
    "sandbox": "这个网址看起来是测试店或设置了访问密码，公开搜索看不到它的页面。建议换成品牌对外公开的官网；"
               "也可以在下面「或直接输入其他」里粘贴首页或商品页文字，再继续。",
    "no_official_source": "这次在官网上没有找到可引用的公开页面，下面的诊断大多为空。建议确认网址是否为对外公开的官网；"
                          "也可以在下面「或直接输入其他」里粘贴首页或商品页文字，再继续。",
}


def short_source(url: str) -> str:
    """A2: show 域名/路径 only (no scheme, no query), clipped."""
    from urllib.parse import urlparse
    if not url:
        return ""
    u = urlparse(url)
    host = (u.hostname or "").removeprefix("www.")
    path = (u.path or "").rstrip("/")
    t = host + path
    return t if len(t) <= 42 else t[:41] + "…"


def diag_line(it: dict) -> str:
    st = STATUS_SHORT.get(it["status"], it["status"])
    if it["status"] == "未获取到" or not it.get("observation"):
        return f"**{it['item']}**：{NOT_FOUND}（未获取到）"
    src = short_source(it.get("source_url", ""))
    return f"**{it['item']}**：{it['observation']}（{st}{'｜' + src if src else ''}）"


def r1_form(diag: dict, pre: dict, pain_goal_hint: bool = False, draft: dict | None = None) -> list[dict]:
    d = draft or {}
    cat_val = d.get("category") if d.get("category") else pre.get("category")
    ch_val = d.get("channels") if d.get("channels") else pre["channels"]
    p1_val = [d["pain1"]] if d.get("pain1") else []
    p2_val = [d["pain2"]] if d.get("pain2") else []

    b = _B("aidea-r1")
    kids = [b.text("快速网站诊断", "h4"),
            b.text("基于公开信息的快速观察，不是完整网站审计。「来自官网」= 官网页面可见；「需客户确认」= 官网有相关页面但需你确认；「未获取到」= 官网上没找到公开信息。每一步都可直接点选，也可随时在对话框提问、补充背景或修改预填。", "caption")]
    issue = diag.get("access_issue") or ""
    if issue in ACCESS_NOTE:
        kids.append(b.text("⚠️ " + ACCESS_NOTE[issue]))
        kids.append(b.button("换一个官网再试", "restart", [], primary=False, extra_ctx={"prompt": "换一个官网再试"}))
    kids += [b.text(diag_line(it)) for it in diag["items"]]
    pre_txt = f"我据此预填：品类 {O.CATEGORY.get(pre.get('category') or '', '未获取到')}｜渠道 {'、'.join(O.CHANNELS[c] for c in pre['channels'])}" \
              f"｜资产 {'、'.join(O.ASSETS[a] for a in pre['assets']) or '无'}（推断，不对可以直接改）"
    if pre.get("reviews_onsite"):
        pre_txt += "。站内展示评论只记作「评论可导出待确认」，未勾选。"
    kids += [b.divider(), b.text(pre_txt, "caption")]
    kids += b.q("① 品类", "category", O.CATEGORY, value=[cat_val] if cat_val else [], first=True)
    kids += b.q("② 渠道（请补充投放渠道）", "channels", O.CHANNELS, multi=True, value=ch_val)
    kids += b.q("③ 最大痛点", "pain1", O.PAINS, value=p1_val)
    kids += b.q("④ 第二痛点（没有可选「无」）", "pain2", {"0": "无", **O.PAINS}, value=p2_val)
    kids += [b.divider(),
             b.field("other1", "或直接输入其他（自定义描述，我会归入最接近的选项并向你确认）", long=True, value=str(d.get("other1") or "")),
             b.row([
                 b.button("下一步", "submit_r1", ["category", "channels", "pain1", "pain2", "other1"], extra_ctx={"prompt": "提交第 1 步"}),
                 b.button("返回上一步", "back_to_start", [], primary=False, extra_ctx={"prompt": "返回上一步"}),
             ])]
    return b.messages(kids)


def r2_form(pain1: str, goal_guess: str, assets_pre: list[str], pain2: str | None = None, draft: dict | None = None) -> list[dict]:
    d = draft or {}
    b = _B("aidea-r2")
    q = scoring.OPT["q3b"][pain1]
    sub = {k: v[0] for k, v in q["opts"].items()}
    sub["X"] = O.UNSURE_LABEL
    g2 = O.GOAL_FROM_PAIN.get(pain2 or "", None)
    if g2 and g2 != goal_guess:
        goal_title = f"② 近期最重要的目标（已按最大痛点预选；第二痛点对应「{O.GOALS[g2]}」，更看重它可以改选）"
    else:
        goal_title = "② 近期最重要的目标（已按你的痛点预选，可改）"
    kids = [b.text("再确认几项（可直接点选，也可随时在对话框提问、补充限制或修改上一步）", "h4")]
    kids += b.q(f"① {q['q']}", "subpain", sub, value=[d["subpain"]] if d.get("subpain") else [], first=True)
    kids += b.q(goal_title, "goal", O.GOALS, value=[d.get("goal") or goal_guess])
    kids += b.q("③ 数据底座", "data", O.DATA, value=[d["data"]] if d.get("data") else [], chips=False)
    kids += b.q("④ 已有资产（已预填，可改）", "assets", O.ASSETS, multi=True, value=d.get("assets") if d.get("assets") is not None else assets_pre)
    kids += b.q("⑤ 团队规模", "team", O.TEAM, value=[d["team"]] if d.get("team") else [])
    kids += b.q("⑥ 技术支持", "tech", O.TECH, value=[d["tech"]] if d.get("tech") else [])
    kids += b.q("⑦ 阶段", "stage", O.STAGE, value=[d["stage"]] if d.get("stage") else [])
    keys = ["subpain", "goal", "data", "assets", "team", "tech", "stage", "other2"]
    kids += [b.divider(),
             b.field("other2", "或直接输入其他（自定义补充或业务限制）", long=True, value=str(d.get("other2") or "")),
             b.row([b.button("计算 Top 3", "submit_r2", keys, extra_ctx={"prompt": "计算 Top 3"}),
                    b.button("其余按默认，直接出结果", "skip_to_result", keys, primary=False, extra_ctx={"prompt": "直接出结果"}),
                    b.button("返回修改上一步", "back_to_r1", keys, primary=False, extra_ctx={"prompt": "返回修改上一步"})])]
    return b.messages(kids)


def result_card(top_lines: list[str]) -> list[dict]:
    """Top 3 scenario selection gate card (requires choosing one scenario before deep consult or detailed plan)."""
    b = _B("aidea-result")
    kids = [b.text("Top 3 优先场景（请先选定一个场景深入）", "h4")]
    kids += [b.text(t) for t in top_lines]
    kids += [
        b.text("请点选下方按钮或直接输入序号/场景名确认要深入的场景；也可以先输入「对比」或提问了解差异。", "caption"),
        b.row([
            b.button("选 ① 深入", "select_scenario", [], extra_ctx={"slot": "0", "prompt": "选 ① 深入"}),
            b.button("选 ② 深入", "select_scenario", [], primary=False, extra_ctx={"slot": "1", "prompt": "选 ② 深入"}),
            b.button("选 ③ 深入", "select_scenario", [], primary=False, extra_ctx={"slot": "2", "prompt": "选 ③ 深入"}),
        ]),
        b.row([
            b.button("对比 Top 3", "compare_top3", [], primary=False, extra_ctx={"prompt": "对比 Top 3"}),
            b.button("重新开始", "restart", [], primary=False, extra_ctx={"prompt": "重新开始"}),
        ]),
    ]
    return b.messages(kids)


def select_confirm_card(candidate_title: str, slot_index: int, l2_options: list[dict] | None = None, default_l2: str | None = None) -> list[dict]:
    """Confirmation card for fuzzy text matches or L1 scenario families with concrete L2 sub-options."""
    b = _B("aidea-select")
    kids = [
        b.text("请确认要深入的场景", "h4"),
        b.text(f"候选场景：**{candidate_title}**"),
    ]
    ctx_keys: list[str] = []
    if l2_options:
        opts = {o["id"]: f"{o['name']}（{o['quad']}｜{o['readiness']}）" for o in l2_options[:4]}
        opts["L1_KEEP"] = "暂不细分，先按该场景族整体方向咨询"
        val = [default_l2] if default_l2 and default_l2 in opts else [next(iter(opts))]
        kids += b.q("可选具体子场景做法", "l2_id", opts, value=val, chips=False)
        ctx_keys = ["l2_id"]
    else:
        kids.append(b.text("确认无误后我们将围绕该场景开展咨询，并在你需要时产出详细落地规划。", "caption"))
    kids.append(
        b.row([
            b.button("确认选定", "confirm_select", ctx_keys, extra_ctx={"slot": str(slot_index), "prompt": "确认选定"}),
            b.button("返回重选", "cancel_select", [], primary=False, extra_ctx={"prompt": "返回重选"}),
            b.button("重新开始", "restart", [], primary=False, extra_ctx={"prompt": "重新开始"}),
        ])
    )
    return b.messages(kids)


def consult_card(scenario_name: str, constraints_count: int = 0) -> list[dict]:
    """Accelerator card during remembered single-scenario consultation."""
    b = _B("aidea-consult")
    note = "已记录你的业务约束，后续规划将自动体现。" if constraints_count > 0 else "你可以直接在对话框提问、补充业务限制、收窄试点范围或修正假设。"
    kids = [
        b.text(f"当前咨询场景：{scenario_name}", "h4"),
        b.text(note, "caption"),
        b.row([
            b.button("生成详细落地规划（MD）", "generate_plan", [], extra_ctx={"format": "md", "prompt": "生成详细落地规划"}),
            b.button("切换场景", "open_switch", [], primary=False, extra_ctx={"prompt": "切换场景"}),
            b.button("重新开始", "restart", [], primary=False, extra_ctx={"prompt": "重新开始"}),
        ]),
    ]
    return b.messages(kids)


def plan_card(scenario_name: str, plan_id: str, version: str, confirmed: bool, degraded: bool = False) -> list[dict]:
    """Card for versioned detailed implementation plan confirmation, export, and confirmed-plan PPT rendering."""
    b = _B("aidea-plan")
    if degraded:
        status = "失败/降级草稿"
    else:
        status = "已确认" if confirmed else "待确认"
    kids = [
        b.text(f"详细落地规划（{version}｜{status}）", "h4"),
        b.text(f"当前场景：{scenario_name}"),
    ]
    if degraded:
        kids.append(b.text(f"当前版本 {version} 为模型生成异常后的应急降级草稿，不可直接确认或生成 PPT。请重新生成详细落地规划。", "caption"))
        kids.append(
            b.row([
                b.button("重新生成详细落地规划", "generate_plan", [], extra_ctx={"format": "md", "prompt": "生成详细落地规划"}),
                b.button("导出 HTML 版", "download_html", [], primary=False, extra_ctx={"plan_id": plan_id, "prompt": "导出 HTML"}),
            ])
        )
    elif not confirmed:
        kids.append(b.text(f"请先核对 {version} 内容：确认无误后可按该版本生成可编辑 PPT；也可直接在对话中提出修改意见生成新版。", "caption"))
        kids.append(
            b.row([
                b.button("确认当前规划版本", "confirm_plan", [], extra_ctx={"plan_id": plan_id, "prompt": f"确认 {version}"}),
                b.button("导出 HTML 版", "download_html", [], primary=False, extra_ctx={"plan_id": plan_id, "prompt": "导出 HTML"}),
            ])
        )
    else:
        kids.append(b.text(f"当前版本 {version} 已确认。可点击下方按钮生成与 {version} 绑定的可编辑 PPT，或继续对话提出新修订。", "caption"))
        kids.append(
            b.row([
                b.button("按已确认规划生成 PPT", "generate_ppt", [], extra_ctx={"plan_id": plan_id, "prompt": "生成 PPT"}),
                b.button("导出 Markdown", "download_md", [], primary=False, extra_ctx={"plan_id": plan_id, "prompt": "导出 Markdown"}),
                b.button("导出 HTML 版", "download_html", [], primary=False, extra_ctx={"plan_id": plan_id, "prompt": "导出 HTML"}),
            ])
        )
    kids.append(
        b.row([
            b.button("切换场景", "open_switch", [], primary=False, extra_ctx={"prompt": "切换场景"}),
            b.button("重新开始", "restart", [], primary=False, extra_ctx={"prompt": "重新开始"}),
        ])
    )
    return b.messages(kids)


def download_card(url: str, minutes: int, kind: str = "PPT") -> list[dict]:
    b = _B("aidea-download")
    kids = [
        b.text(f"{kind} 已生成。下载链接 {minutes} 分钟内有效（有效期内持有链接即可下载，请勿转发无关人员）。"),
        b.link_button(f"下载 {kind}", url),
    ]
    return b.messages(kids)


def restart_card(msg: str = "想换一个品牌或官网再试？") -> list[dict]:
    """B4: after delivery (or on a stale click) offer a clean restart in the same conversation."""
    b = _B("aidea-restart")
    kids = [b.text(msg), b.button("换一个官网再试", "restart", [], primary=False, extra_ctx={"prompt": "换一个官网再试"})]
    return b.messages(kids)


def text_part(t: str) -> Part:
    return Part(root=TextPart(text=t))
