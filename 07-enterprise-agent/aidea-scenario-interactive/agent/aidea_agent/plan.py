"""Versioned 13-section implementation plan (Markdown default, HTML on request) and confirmed-plan -> PPT deck builder."""
from __future__ import annotations

import datetime
import html
import json
import logging
import os
import re
import time
from typing import Any

import jsonschema
from google.adk.agents import LlmAgent
from google.genai import types
from pydantic import BaseModel, Field

from . import consult, content, directional, guards, llm, mock_fixtures, scoring, state
from .options import ASSETS, CATEGORY, CHANNELS, DATA, GOALS, PAINS, STAGE, TEAM, TECH

log = logging.getLogger(__name__)
_HERE = os.path.dirname(os.path.abspath(__file__))
PLAN_DECK_SCHEMA_PATH = os.path.join(_HERE, "data", "aidea_plan_deck_v1.schema.json")
PLAN_DECK_SCHEMA = json.load(open(PLAN_DECK_SCHEMA_PATH, encoding="utf-8"))

REQUIRED_SECTION_TITLES = [
    "1. 目标",
    "2. 范围",
    "3. 现状与假设",
    "4. 业务流程",
    "5. 人机分工",
    "6. 数据 / 系统 / 集成",
    "7. 安全 / 权限",
    "8. 实施阶段与依赖",
    "9. 角色职责",
    "10. 交付与验收",
    "11. 测量 / 实验",
    "12. 风险 / 回滚",
    "13. 待确认事项",
]

# ---- Strict intent patterns ----
_NEGATION_RE = re.compile(r"(?:不要|先不要|先不|不用|别|暂不|不出|不生成|无需)")
_QUESTION_END_RE = re.compile(r"[?？]\s*$|(?:怎么|如何|能不能|可不可以|是否可以|什么是)")

PPT_EXPLICIT_RE = re.compile(
    r"(?:^\s*(?:请|帮我|麻烦|现在|开始)?(?:按(?:当前|这份|这版|该|最新|已确认的?)*(?:详细)?(?:落地)?(?:规划|方案|v\d+)?\s*)?"
    r"(?:生成|制作|导出|出|做|转成|渲染)(?:一份|一个|可编辑的?)*\s*(?:PPTX?|幻灯片|演示文稿)[。.!！\s]*$"
    r"|把(?:当前|这份|这版|该|最新|已确认的?)*(?:详细)?(?:落地)?(?:规划|方案|版本|v\d+)+(?:生成|做成|转成|导出为?|渲染成)\s*(?:一份|一个|可编辑的?)*\s*(?:PPTX?|幻灯片|演示文稿))",
    re.I,
)

PLAN_REQUEST_RE = re.compile(
    r"(?:详细落地规划|落地规划|详细规划|实施规划|实施方案|落地方案|规划文档|"
    r"(?:出|给|写|做|生成|整理|导出|下载)(?:一份|一版|个|当前)?(?:详细|完整|新版|修订版)?(?:\s*(?:MD|Markdown|HTML|网页)\s*(?:版|格式)?(?:的)?)?(?:落地)?(?:规划|方案文档)|"
    r"(?:导出|下载|给我|给|生成)(?:一份|一版|一个|个)?\s*(?:MD|Markdown|HTML)(?:\s*(?:版|格式))?(?:\s*(?:文档|文件|落地规划|规划))?)",
    re.I,
)

PLAN_REVISE_RE = re.compile(
    r"(?:修改规划|更新规划|修订规划|改一版规划|出一版新规划|更新一版|按这个改规划|重新生成规划|"
    r"把.*?(?:加进|写入|纳入|补进|同步到)(?:落地)?规划)",
    re.I,
)

HTML_ONLY_EXPORT_RE = re.compile(
    r"^\s*(?:请|帮我|麻烦|再|另外|\s)*(?:把(?:当前|这份|这版|最新)?(?:详细)?(?:落地)?规划\s*)?"
    r"(?:导出|下载|给我|给|转成|出|要|发我|发)(?:一份|一版|一个|个)?\s*(?:HTML|网页版)(?:\s*(?:版|格式|版本))?(?:\s*(?:的)?(?:详细)?(?:落地)?(?:规划|方案|文件|文档))?[。.!！\s]*$",
    re.I,
)

PLAN_CONFIRM_RE = re.compile(
    r"^\s*(?:我?确认(?:当前|这版|这份|该)?(?:落地)?(?:规划|版本)?(?:\s*v\d+)?|"
    r"确认\s*v\d+|这版(?:规划)?(?:可以|没问题)[，,]?\s*确认|规划没问题[，,]?\s*确认|同意这版规划|确认无误)[。.!！\s]*$",
    re.I,
)


def is_ppt_request(text: str) -> bool:
    """Tightened PPT trigger: requires explicit PPT/幻灯片 command, never matches incidental '生成'."""
    t = (text or "").strip()
    if not t or _NEGATION_RE.search(t) or _QUESTION_END_RE.search(t):
        return False
    return bool(PPT_EXPLICIT_RE.search(t))


def is_plan_confirm(text: str, in_plan_stage: bool = False) -> bool:
    t = (text or "").strip()
    if not t or _NEGATION_RE.search(t) or _QUESTION_END_RE.search(t):
        return False
    if PLAN_CONFIRM_RE.search(t):
        return True
    if in_plan_stage and re.fullmatch(r"\s*(?:确认|确定|确认当前版本|没问题确认)[。.!！\s]*", t):
        return True
    return False


def is_html_export_only(text: str) -> bool:
    t = (text or "").strip()
    if not t or _NEGATION_RE.search(t) or _QUESTION_END_RE.search(t):
        return False
    return bool(HTML_ONLY_EXPORT_RE.search(t))


def parse_plan_request(text: str, in_plan_stage: bool = False) -> dict | None:
    """Return {'format': 'md'|'html'|'both', 'revise_note': str} if text explicitly asks for a plan, else None."""
    t = (text or "").strip()
    if not t or is_ppt_request(t) or consult.is_assumptions_inspection(t) or _QUESTION_END_RE.search(t):
        return None
    # Guard against negations like "先不要出规划"; allow constraints inside revision requests like "加上不自动投放并更新规划"
    if re.match(r"^\s*(?:先不要|不要|不用|暂不|别)(?:出|写|生成|给)(?:详细)?(?:落地)?规划", t):
        return None
    matched = bool(PLAN_REQUEST_RE.search(t) or (in_plan_stage and PLAN_REVISE_RE.search(t)))
    if not matched:
        return None
    want_html = bool(re.search(r"\bhtml\b|网页版", t, re.I))
    want_md = bool(re.search(r"\bmd\b|markdown", t, re.I))
    fmt = "both" if (want_html and want_md) else ("html" if want_html else "md")
    return {"format": fmt, "raw": t}


# ---- Full 13-section structured schema for LLM plan generation ----
class ProcessStepModel(BaseModel):
    name: str = Field(description="环节名称，≤16字")
    trigger_input: str = Field(description="触发条件与输入资料，≤48字，不含编造数字")
    role: str = Field(description="负责角色，≤16字")
    review_gate: str = Field(description="人工审核与控制门禁，≤40字")


class DataRowModel(BaseModel):
    item: str = Field(description="所需数据或资料名称，≤28字")
    source: str = Field(description="来源类型，≤28字")
    status: str = Field(description="当前状态：已具备 / 需补充 / 待确认")
    note: str = Field(description="落地处理说明，≤56字")


class SecurityItemModel(BaseModel):
    topic: str = Field(description="安全或权限控制主题，≤18字")
    control: str = Field(description="具体管控措施，≤90字")


class PhaseModel(BaseModel):
    name: str = Field(description="阶段名称，≤16字")
    goal: str = Field(description="阶段目标，≤56字，不写周数或天数")
    dependency: str = Field(description="前置依赖条件，≤56字")
    actions: list[str] = Field(description="2-3条关键执行动作，每条≤64字，不含数字")
    exit: str = Field(description="阶段准出条件，≤56字")


class RoleModel(BaseModel):
    role: str = Field(description="角色名称，≤18字")
    responsibility: str = Field(description="核心职责说明，≤80字")
    stage_focus: str = Field(description="主要参与阶段，≤32字")


class MetricModel(BaseModel):
    name: str = Field(description="观察指标名称，≤26字")
    direction: str = Field(description="期望变化方向：上升 / 下降")
    experiment: str = Field(description="实验与对照方式，≤44字")
    why: str = Field(description="与业务痛点的关联说明，≤64字")


class DetailedPlanDraft(BaseModel):
    goals: list[str] = Field(description="2-4条紧扣客户品牌、渠道、主次痛点与选定场景的落地目标，不含数字")
    in_scope: list[str] = Field(description="2-5条本期纳入范围（含客户限定范围）")
    out_of_scope: list[str] = Field(description="2-5条暂不纳入与红线边界（必须逐条包含客户明确约束）")
    facts_notes: list[str] = Field(description="2-5条已确认事实（仅限已验证官网观察与客户明确陈述）")
    assumptions_notes: list[str] = Field(description="2-5条工作假设（数据底座、团队协作与试点方式假设）")
    unknowns_notes: list[str] = Field(description="2-5条未知项与待核实信息（未验证项、基线、排期与预算）")
    process_steps: list[ProcessStepModel] = Field(description="4-6个端到端人机协同业务流程环节")
    ai_does: list[str] = Field(description="2-4条 AI 辅助分析与初稿生成职责")
    human_does: list[str] = Field(description="2-4条人工复核、签批与关键业务决策职责")
    rules_do: list[str] = Field(description="2-4条系统脱敏、格式校验与版本留痕职责")
    guardrail_note: str = Field(description="人机控制底线声明，≤96字")
    data_rows: list[DataRowModel] = Field(description="3-5项所需数据与就绪度")
    systems: str = Field(description="涉及系统类别说明（按类别，不预设未确认的付费供应商），≤96字")
    integration: str = Field(description="适配客户当前技术资源的集成路径设计，≤110字")
    security_permissions: list[SecurityItemModel] = Field(description="3-5条数据脱敏、权限隔离与合规留痕控制")
    phases: list[PhaseModel] = Field(description="3个实施阶段（准备、小范围试点、复盘扩展）及前置依赖与准出，严禁编造周数工期")
    roles: list[RoleModel] = Field(description="3-5个参与角色与职责分工")
    deliverables: list[str] = Field(description="3-5项试点核心交付物")
    acceptance: list[str] = Field(description="3-5条定性验收准则（不含编造百分比）")
    experiment_design: str = Field(description="实验与前后基线/分组对照设计说明，≤120字")
    metrics: list[MetricModel] = Field(description="3-4项方向性观察指标，严禁编造具体 KPI 数值")
    risks: list[str] = Field(description="3-4条结合场景特征的实施与归因风险")
    rollback: str = Field(description="异常情况下的回滚与应急切回人工兜底机制，≤110字")
    open_questions: list[str] = Field(description="4-8条待客户确认事项（含排期、预算、历史基线与签字权限）")


PLAN_WRITER_INSTRUCTION = """你是飞书深诺 AIDEA 资深营销 AI 落地顾问，负责根据单场景咨询上下文（`<<PLAN_CTX>>` JSON）生成高定制化、可执行、结构严谨的 13 节详细落地规划草稿（简体中文 JSON，符合 DetailedPlanDraft 结构）。
硬性规则：
1. 深度结合客户的品牌、行业品类、核心渠道、主痛点与次痛点、数据与技术条件、已选场景特征，以及咨询阶段累积的全部客户约束（constraints）、范围说明（scope_notes）、已知事实（facts）、工作假设（assumptions）与待确认问题（open_questions），写出具体落地的操作细节，拒绝空洞套话。
2. 严格区分「已确认事实（facts_notes）」「工作假设（assumptions_notes）」「未知项（unknowns_notes）」，绝不把猜测或未核实页面信息当成事实。
3. 严禁编造任何数字（包括预算金额、排期工期天数/周数/月数、KPI 目标百分比、提升倍数、准确率、样本条数），也不写中文数字加量词（如两周、三成、五万）。
4. 严禁编造客户网站的具体故障、缺陷、差评集中点、顾客投诉结论或未核实的产品功效反馈；若需列举商品评价主题作说明（如「除臭效果好」「猫砂带出」）且客户未在已知事实中提供，必须显式标明为「假设」或「举例」，绝不写成品牌现状发现；不输出任何预约/联系我们/扫码等销售引导；不绑定客户未提及的特定付费软件供应商。
5. 严格遵守人机协同底线：AI 只负责脱敏资料归纳与初稿辅助，所有对外发布、页面修改及规则上线必须经人工审核确认，广告投放与预算调整绝不自动执行。"""


_DANGLING_ELLIPSIS_RE = re.compile(r"[，、；：,;:—\-（(「“]+\s*(?:…|\.{2,})\s*$")
_ROLLBACK_PREFIX_RE = re.compile(r"^\s*(?:回滚(?:与(?:应急)?兜底)?机制|应急回滚(?:与兜底)?(?:机制)?)\s*[:：]\s*")

DEFAULT_GUARDRAIL_NOTE = "控制底线：AI 只给初稿与建议，人工审核后才对外使用，投放与预算类绝不自动执行"
DEFAULT_TIMELINE_NOTE = "排期与工期：待确认（需结合团队排期、样本整理进度与内部审批节奏核定，本规划不预设固定周数或工期数字）"
DEFAULT_BUDGET_NOTE = "预算与资源投入：待确认（涉及内部人力工时分配、模型调用配额或外部工具采购费用，均需由客户按内部预算口径核定）"
DEFAULT_KPI_NOTE = "具体 KPI 目标值：待确认（需在试点启动前读取历史基线数据并结合业务阶段由客户设定，本规划绝不编造目标百分比或提升幅度）"

_NOTE_LEAD_WRAP_RE = re.compile(r"^(?:\s*(?:>+\s*|[-*+]\s+|\*{2,}\s*))+")
_NOTE_TAIL_WRAP_RE = re.compile(r"(?:\s*\*{2,})+\s*$")
_ATX_HEADING_LINE_RE = re.compile(r"^#{1,6}(?:\s|$)|^#{2,6}\S")
_INLINE_ATX_TAIL_RE = re.compile(r"\s*#{2,6}\s*[^\n]*$")
_MD_TABLE_ROW_RE = re.compile(r"^\|.*\|\s*$|^\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
_INLINE_MD_TABLE_TAIL_RE = re.compile(r"\s*\|[^|\n]+\|[^|\n]+\|.*$")


def _strip_note_markdown_line(raw_line: str) -> str:
    line = (raw_line or "").strip()
    if not line:
        return ""
    prev = None
    while line and line != prev:
        prev = line
        line = _NOTE_LEAD_WRAP_RE.sub("", line)
        line = _NOTE_TAIL_WRAP_RE.sub("", line)
        line = line.strip()
    if not line or _ATX_HEADING_LINE_RE.match(line) or _MD_TABLE_ROW_RE.match(line):
        return ""
    line = _INLINE_ATX_TAIL_RE.sub("", line).strip()
    line = _INLINE_MD_TABLE_TAIL_RE.sub("", line).strip()
    line = re.sub(r">+\s*\*{2,}", "", line)
    line = re.sub(r"\*{2,}", "", line)
    prev = None
    while line and line != prev:
        prev = line
        line = _NOTE_LEAD_WRAP_RE.sub("", line)
        line = _NOTE_TAIL_WRAP_RE.sub("", line)
        line = line.strip()
    if not line or _ATX_HEADING_LINE_RE.match(line) or _MD_TABLE_ROW_RE.match(line):
        return ""
    return line


def normalize_plain_note(raw: str, fallback: str = "", max_len: int | None = None) -> str:
    """Idempotently normalize a plan note/callout field to single-line plain prose without Markdown wrappers,
    ATX headings (`### ...`), or Markdown pipe table headers/rows (`| ... |`).
    """
    kept: list[str] = []
    for raw_ln in str(raw or "").splitlines():
        cleaned_ln = _strip_note_markdown_line(raw_ln)
        if cleaned_ln and cleaned_ln not in kept:
            kept.append(cleaned_ln)
    out = guards.tidy_text(" ".join(kept).strip())
    if not out and fallback:
        fb_kept = [_strip_note_markdown_line(ln) for ln in str(fallback).splitlines()]
        out = guards.tidy_text(" ".join(x for x in fb_kept if x).strip())
    if max_len is not None and out:
        out = _short(out, max_len)
    return out


def _normalized_section_notes(sec: dict[str, Any]) -> dict[str, str]:
    ha = sec.get("human_ai_split") or {}
    ph = sec.get("phases_and_dependencies") or {}
    da = sec.get("delivery_and_acceptance") or {}
    me = sec.get("measurement_and_experiments") or {}
    return {
        "guardrail_note": normalize_plain_note(ha.get("guardrail_note", ""), DEFAULT_GUARDRAIL_NOTE),
        "timeline_placeholder": normalize_plain_note(
            ph.get("timeline_placeholder") or ph.get("timeline_note") or "",
            DEFAULT_TIMELINE_NOTE,
        ),
        "budget_placeholder": normalize_plain_note(
            da.get("budget_placeholder") or da.get("budget_note") or "",
            DEFAULT_BUDGET_NOTE,
        ),
        "kpi_placeholder": normalize_plain_note(
            me.get("kpi_placeholder") or me.get("kpi_note") or "",
            DEFAULT_KPI_NOTE,
        ),
    }


def normalize_plan_notes_in_place(sec: dict[str, Any]) -> dict[str, str]:
    notes = _normalized_section_notes(sec)
    sec.setdefault("human_ai_split", {})["guardrail_note"] = notes["guardrail_note"]
    sec.setdefault("phases_and_dependencies", {})["timeline_placeholder"] = notes["timeline_placeholder"]
    sec.setdefault("delivery_and_acceptance", {})["budget_placeholder"] = notes["budget_placeholder"]
    sec.setdefault("measurement_and_experiments", {})["kpi_placeholder"] = notes["kpi_placeholder"]
    return notes


def _short(s: str, n: int) -> str:
    """Complete-thought text fitter (never cuts after a comma or mid-clause with `…`)."""
    t = guards.tidy_text((s or "").strip())
    t = _DANGLING_ELLIPSIS_RE.sub("", t)
    if len(t) <= n:
        return t
    # Prefer keeping whole sentences that fit within `n` without adding ellipsis
    sent_parts = re.split(r"([。！？!?；;])", t)
    acc = ""
    for idx in range(0, len(sent_parts), 2):
        seg = sent_parts[idx].strip()
        sep = sent_parts[idx + 1] if idx + 1 < len(sent_parts) else ""
        if not seg:
            continue
        cand = acc + seg + sep
        if len(cand) <= n:
            acc = cand
        else:
            break
    if len(acc.strip()) >= max(8, n // 3):
        return acc.strip().rstrip("，、,:")
    # Otherwise keep complete comma-separated clauses without trailing comma or `…`
    clause_parts = [c.strip() for c in re.split(r"[，,、]+", t) if c.strip()]
    c_acc = ""
    for cl in clause_parts:
        cand = f"{c_acc}，{cl}" if c_acc else cl
        if len(cand) <= n:
            c_acc = cand
        else:
            break
    if len(c_acc) >= max(6, n // 3):
        return c_acc.rstrip("，、；：,;:（(「“")
    return t[:n].rstrip("，、；：,;:（(「“").strip()


def _semantic_norm_key(s: str) -> str:
    t = guards.tidy_text((s or "").strip()).lower()
    t = re.sub(r"^(?:客户(?:明确)?(?:确认|约束|限定范围|补充)|已知事实|工作假设)[:：]?\s*", "", t)
    t = re.sub(r"(?:核心渠道包括|核心渠道|渠道包括|等平台|产品线的评论挖掘与分析)", "", t)
    t = t.replace("不涉及", "不覆盖").replace("工期", "排期")
    t = re.sub(r"[\s，。、；：,.;:！!？?（）()「」“”\"'/\-—_和与及为是的]+", "", t)
    return t


def _dedupe_semantic_items(items: list[str]) -> list[str]:
    """Deduplicate near-identical / subset bullets so repeated category/channel lines never crowd out distinct facts."""
    out: list[str] = []
    keys: list[str] = []
    for raw in items or []:
        cand = guards.tidy_text((raw or "").strip())
        if not cand:
            continue
        ck = _semantic_norm_key(cand)
        if not ck:
            continue
        merged = False
        for i, ek in enumerate(keys):
            if ck == ek or (len(ck) >= 4 and ck in ek) or (len(ek) >= 4 and ek in ck):
                # Keep explicit constraint wording when already present; otherwise keep the richer complete statement
                if len(ck) > len(ek) and not (out[i].startswith("客户明确约束：") and not cand.startswith("客户明确约束：")):
                    out[i] = cand
                    keys[i] = ck
                merged = True
                break
        if not merged:
            out.append(cand)
            keys.append(ck)
    return out


def _normalize_rollback_text(s: str, max_len: int = 220) -> str:
    body = _ROLLBACK_PREFIX_RE.sub("", (s or "").strip()).strip()
    return _short(body, max_len)


_HARD_FORBIDDEN_NUM_RE = re.compile(r"%|％|‰|\d+\s*(?:周|天|个月|月|年|万|元|美元|刀|倍|条)")


def _clean_plan_text(s: str, fallback: str = "", max_len: int = 150, client_terms: list[str] | None = None) -> str:
    t, _ = guards.strip_sensitive(guards.tidy_text((s or "").strip()))
    if not t or guards.cta_violations(t) or _HARD_FORBIDDEN_NUM_RE.search(t):
        return _short(fallback, max_len) if fallback else ""
    probe = t
    for term in (client_terms or []):
        if term and len(term) >= 2:
            probe = probe.replace(term, "")
    if guards.specific_violations(probe):
        return _short(fallback, max_len) if fallback else ""
    if guards.number_violations(probe):
        t = guards.directionalize(t)
        probe2 = t
        for term in (client_terms or []):
            if term and len(term) >= 2:
                probe2 = probe2.replace(term, "")
        if not t or guards.number_violations(probe2) or _HARD_FORBIDDEN_NUM_RE.search(t):
            return _short(fallback, max_len) if fallback else ""
    return _short(t, max_len)


def _clean_str_list(
    raw_items: Any,
    fallback_items: list[str],
    max_len: int = 150,
    max_items: int = 6,
    client_terms: list[str] | None = None,
) -> list[str]:
    if not isinstance(raw_items, list):
        return list(fallback_items[:max_items])
    out: list[str] = []
    for item in raw_items:
        if isinstance(item, str):
            cleaned = _clean_plan_text(item, "", max_len=max_len, client_terms=client_terms)
            if cleaned and cleaned not in out:
                out.append(cleaned)
        if len(out) >= max_items:
            break
    return out if out else list(fallback_items[:max_items])


def _sanitize_client_item(s: str, max_len: int = 68) -> str:
    """Keep client-provided constraint/fact wording (already stripped of sensitive PII), removing any stray CTA/hard numbers."""
    t, _ = guards.strip_sensitive(s or "")
    for w in guards.cta_violations(t):
        t = t.replace(w, "")
    if _HARD_FORBIDDEN_NUM_RE.search(t):
        t = guards.directionalize(t) or "客户业务定量预期（具体数值待确认）"
    return _short(t, max_len)


def _deterministic_plan_sections(st: dict) -> dict[str, Any]:
    sel = st["selected_scenario"]
    scn = scoring.SCN[sel["id"]]
    ans = st.get("answers", {})
    diag = st.get("diagnosis") or {}
    mem = st["consult_memory"]

    pain1_label = PAINS.get(ans.get("pain1", ""), "核心营销痛点")
    pain2_label = PAINS.get(ans.get("pain2") or "", "")
    goal_label = GOALS.get(ans.get("goal", ""), "业务增长与提效")
    first_act = directional.first_step(scn["id"], scn["first_step"])
    sys_cat = content.SYSTEMS.get(scn["l1_id"], "现有电商后台、内容管理与办公协作工具")

    # 1. Goals
    goals = [
        f"围绕近期「{goal_label}」方向，针对主痛点「{pain1_label}」引入「{sel['name']}」的 AI 辅助能力，缩短人工重复作业链路并提升内容或决策一致性。",
        f"通过小范围可控试点验证「{scn['desc']}」在现有团队与数据条件下的可用性，沉淀标准化提示词、审核清单与复盘口径。",
    ]
    if pain2_label and ans.get("pain2") in scn["pains"].split(","):
        goals.append(f"在试点设计中同步兼顾次要痛点「{pain2_label}」，确保产出可复用于后续关联触点。")

    # 2. Scope (In-Scope & Out-of-Scope with explicit user constraints)
    in_scope = [
        f"核心试点动作：{first_act}。",
        f"适用渠道范围：优先覆盖已确认的核心阵地（{'、'.join(CHANNELS[c] for c in ans.get('channels', ['A'])[:3])}）中选定的首批试点对象。",
    ]
    for sn in mem.get("scope_notes", []):
        in_scope.append(f"客户限定范围：{_sanitize_client_item(sn, 56)}")

    out_of_scope: list[str] = []
    for c in mem.get("constraints", []):
        out_of_scope.append(f"客户明确约束：{_sanitize_client_item(c, 54)}")
    out_of_scope.extend([
        "不在无人审核情况下直接对外发布内容、触发客户触达或改动线上商品与投放配置。",
        "试点期暂不开展跨系统双向实时写回改造，待小范围验证通过后再行评估。",
    ])

    # 3. Current state and assumptions (strictly separated into Facts, Assumptions, Unknowns)
    facts: list[str] = []
    for f in mem.get("facts", []):
        facts.append(_sanitize_client_item(f, 62))
    if ans.get("pain1"):
        facts.append(f"客户反馈核心痛点为「{pain1_label}」" + (f"，次要痛点为「{pain2_label}」" if pain2_label else "") + "。")
    if not facts:
        facts.append(f"目标官网域名为 {guards.site_host(st.get('site_url', '')) or '待补充'}，已完成公开页面方向性观察。")
    if len(facts) < 2:
        facts.append(f"当前选定深入场景为「{sel['name']}」（象限：{sel['quad']}，准备度：{sel['readiness']}）。")

    assumptions: list[str] = []
    for a in mem.get("assumptions", []):
        assumptions.append(_sanitize_client_item(a, 62))
    if not any("数据底座" in a for a in assumptions):
        assumptions.append(f"数据底座按「{DATA.get(ans.get('data', 'A'), '平台后台导出')}」筹备试点输入样本。")
    if len(assumptions) < 2:
        assumptions.append(f"团队与技术条件按「{TEAM.get(ans.get('team', 'B'), '中等规模团队')}、{TECH.get(ans.get('tech', '1'), '轻量技术支持')}」配置。")

    unknowns: list[str] = []
    for it in diag.get("items", []):
        if it.get("status") in ("需客户确认", "未获取到"):
            unknowns.append(f"官网「{it['item']}」状态为「{it['status']}」，内部真实配置与规范待核实。")
            if len(unknowns) >= 2:
                break
    for q in mem.get("open_questions", []):
        unknowns.append(_sanitize_client_item(q, 62))
    unknowns.append("历史业务基线数据、内部审批时效、可用排期与专项预算均属未知项，不作预设。")

    # 4. Business process
    steps = [
        {"name": "范围与样本准备", "trigger_input": "按试点边界筛选目标对象并导出脱敏资料", "role": "业务运营", "review_gate": "核对样本完整性与敏感字段剥离"},
        {"name": "规则与规范注入", "trigger_input": "加载品牌语气、术语表与业务禁用边界", "role": "品牌与内容负责人", "review_gate": "确认提示词模板与合规约束无误"},
        {"name": "AI 辅助产出", "trigger_input": f"执行「{_short(scn['desc'], 20)}」生成初稿或建议", "role": "AI 助手", "review_gate": "自动校验格式与基础守卫规则"},
        {"name": "人工复核定稿", "trigger_input": "逐条或分层审核 AI 初稿并批注修改原因", "role": "业务审核负责人", "review_gate": "人工签字确认后方可进入发布队列"},
        {"name": "灰度应用与复盘", "trigger_input": "在选定试点触点上线并记录前后表现差异", "role": "业务运营与负责人", "review_gate": "对比基线方向并归档不合格案例"},
    ]

    # 5. Human / AI split
    ai_does = [
        _short(f"围绕「{sel['name']}」处理脱敏输入资料：{scn['desc']}。", 58),
        "按预设结构输出候选初稿、分类标签或优化建议，并附带所依据的原始片段索引供人工核查。",
    ]
    human_does = [
        "核验 AI 输出的事实准确性、品牌调性一致性及平台政策合规性，决定采纳、改写或驳回。",
        "掌控试点对象选择、线上发布操作、预算与资源调配等关键业务决策。",
    ]
    rules_do = [
        "在资料进入模型前执行邮箱、电话及经营机密字段自动脱敏与格式标准化。",
        "记录每次任务的输入批次、规划与提示词版本号及人工审核结论，保障可追溯。",
    ]
    constraint_tail = f"；严格执行客户约束（{'；'.join(_sanitize_client_item(c, 28) for c in mem['constraints'][:2])}）" if mem["constraints"] else ""
    guardrail_note = _short(f"控制底线：AI 只给初稿与建议，人工审核后才对外使用，投放与预算类绝不自动执行{constraint_tail}", 72)

    # 6. Data / Systems / Integration
    data_rows: list[dict[str, str]] = []
    for a in [x for x in scn["key_assets"].split(",") if x]:
        has_it = a in ans.get("assets", [])
        data_rows.append({
            "item": _short(ASSETS[a], 22),
            "source": "内部业务后台手工导出",
            "status": "已具备" if has_it else "需补充",
            "note": "试点前抽样检查字段完整度并完成脱敏" if has_it else "试点启动前需整理最小可用样本集",
        })
    ok_data = scoring.LV.get(ans.get("data", "A"), 1) >= scoring.LV.get(scn["data_threshold"], 1)
    data_rows.append({
        "item": _short(f"分析追踪：{DATA[scn['data_threshold']]}", 24),
        "source": "网站分析或业务统计后台",
        "status": "已具备" if ok_data else "需补充",
        "note": "用于试点前后同口径方向对比" if ok_data else "可先用平台后台导出表做阶段性替代",
    })
    data_rows.append({
        "item": "审核标准与合规禁用词清单",
        "source": "品牌、法务或运营团队",
        "status": "待确认",
        "note": "作为提示词约束与人工复核检查单依据",
    })

    integration = (
        "第一阶段采用零代码或低耦合方式（CSV/文档导出 → 脱敏处理 → AI 生成 → 人工审核后手工回填）；"
        "待试点验证质量稳定后，再按内部技术资源评估是否建设只读数据同步接口。"
    )
    if mem["constraints"]:
        integration = _short(integration + f"（遵守约束：{_sanitize_client_item(mem['constraints'][0], 24)}）", 80)
    else:
        integration = _short(integration, 80)

    # 7. Security / Permissions
    security_items = [
        {"topic": "敏感数据脱敏", "control": "输入前剥离顾客姓名、邮箱、手机号、详细地址与内部商业机密字段，遵循数据最小化原则。"},
        {"topic": "角色权限隔离", "control": "区分样本导入员、初稿生成员与终审发布员权限；未获审批的草稿不可进入对外发布环节。"},
        {"topic": "内容与平台合规", "control": "涉及产品功效、退换保修承诺、促销规则或肖像素材的表述，须与官网正式条款及平台政策逐一核对。"},
        {"topic": "日志与版本留痕", "control": "仅记录任务状态、场景编码与版本号，不将客户原始业务数据或机密正文写入公共运行日志。"},
    ]

    # 8. Implementation phases and dependencies (NO invented durations!)
    phases = [
        {
            "name": "准备与对齐",
            "goal": "锁定试点小范围对象、脱敏样本与人工审核标准",
            "dependency": "业务负责人指定试点范围并开放样本导出权限",
            "actions": [_short(first_act, 42), "梳理品牌规范、审核检查表与基线记录口径"],
            "exit": "脱敏样本就绪且审核标准经负责人确认",
        },
        {
            "name": "小范围试点",
            "goal": "跑通端到端人机协同流程并验证初稿可用度",
            "dependency": "准备阶段准出完成且审核责任人到位",
            "actions": ["按标准流程产出候选初稿并执行人工逐条复核", "记录驳回与修改原因，迭代优化提示词与规则"],
            "exit": "AI 初稿人工通过表现稳定且无合规风险事件",
        },
        {
            "name": "复盘与扩展",
            "goal": "基于试点前后观察方向决定是否固化与扩围",
            "dependency": "完成完整试点观察并收集业务与团队反馈",
            "actions": ["对比试点前后核心观察指标方向与人工返工变化", "沉淀标准作业手册（SOP）并评估下一批扩展范围"],
            "exit": "复盘报告与下阶段范围获业务负责人正式确认",
        },
    ]
    timeline_placeholder = "排期与工期：待确认（需结合团队排期、样本整理进度与内部审批节奏核定，本规划不预设固定周数或工期数字）"

    # 9. Roles and responsibilities
    roles = [
        {"role": "业务负责人", "responsibility": "拍板试点范围边界、确认验收标准、审批对外上线内容与阶段准出", "stage_focus": "立项对齐、终审与复盘决策"},
        {"role": "场景运营负责人", "responsibility": "准备试点样本、执行日常 AI 辅助作业、收集审核反馈并跟踪页面或渠道表现", "stage_focus": "全阶段日常推进"},
        {"role": "品牌与合规审核", "responsibility": "把关品牌语气一致性、产品事实表述准确性及平台政策风险", "stage_focus": "准备期定标与试点期抽检终审"},
        {"role": "数据与技术支持", "responsibility": "协助后台数据导出、敏感字段脱敏规则检查及实验前后统计口径核对", "stage_focus": "准备期支持与复盘期数据核对"},
    ]

    # 10. Delivery and acceptance (NO invented budget!)
    deliverables = [
        f"《{sel['name']}》试点范围说明、脱敏输入样本规范与字段清单",
        "场景专用提示词模板、禁用词表与人工审核检查表（Checklist）",
        "试点期经人工终审通过的业务产出归档与修改原因分类记录",
        "试点前后对比复盘简报及后续扩展或调整建议",
    ]
    acceptance = [
        "流程完备性：端到端各环节均按人机分工运行，无未经人工审核直接对外发布的记录。",
        "内容可用性：AI 初稿事实引用可追溯至提供的真实资料，人工返工负担呈下降趋势。",
        "合规安全性：抽检输入与输出均无个人隐私泄露、无编造承诺或违反客户明确约束的情况。",
    ]
    budget_placeholder = "预算与资源投入：待确认（涉及内部人力工时分配、模型调用配额或外部工具采购费用，均需由客户按内部预算口径核定）"

    # 11. Measurement / Experiments (NO invented KPI numbers!)
    raw_metrics = content.build_metrics(ans)
    metrics = []
    for m in raw_metrics[:4]:
        exp = "同口径试点前基线 vs 试点期观察（条件允许时采用同品类分组对照）" if m["name"] != "AI 初稿人工通过情况" else "按试点批次记录初稿一次通过与返工情况"
        metrics.append({
            "name": _short(m["name"], 22),
            "direction": m["direction"],
            "experiment": _short(exp, 30),
            "why": _short(m["why"], 44),
        })
    kpi_placeholder = "具体 KPI 目标值：待确认（需在试点启动前读取历史基线数据并结合业务阶段由客户设定，本规划绝不编造目标百分比或提升幅度）"

    # 12. Risks / Rollback
    risks = [
        "输入资料完整度不足或历史沉淀较少，可能导致 AI 初稿泛化、需要较多人工补充。",
        "试点期间若叠加大型促销、改价或渠道流量结构波动，可能干扰前后指标方向的归因判断。",
        "若人工审核标准初期未对齐，不同审核人尺度不一可能影响试点迭代效率。",
    ]
    if scn.get("note"):
        risks.insert(0, _short(f"场景特定风险：{scn['note']}", 62))
    rollback = "回滚与兜底机制：一旦发现产出质量波动、顾客负向反馈或合规疑问，立即暂停 AI 初稿进入发布队列，在后台恢复上线前备份版本并无缝切回原有纯人工流程。"

    # 13. Open questions
    open_q: list[str] = []
    for q in mem.get("open_questions", []):
        open_q.append(_sanitize_client_item(q, 62))
    for extra in [
        "【排期确认】各阶段计划启动时间、里程碑节点与内部人员排期待确认。",
        "【预算确认】专项预算上限、模型或工具调用资源归属待确认。",
        "【基线与 KPI 确认】试点前核心指标历史基线与期望达成的定性/定量阈值待确认。",
        "【权限与合规确认】后台数据导出审批流程及最终上线签字负责人待确认。",
    ]:
        if extra not in open_q:
            open_q.append(extra)

    return {
        "goals": goals,
        "scope": {"in_scope": in_scope, "out_of_scope": out_of_scope},
        "state_and_assumptions": {"facts": facts, "assumptions": assumptions, "unknowns": unknowns},
        "business_process": steps,
        "human_ai_split": {
            "ai_does": ai_does,
            "human_does": human_does,
            "rules_do": rules_do,
            "guardrail_note": guardrail_note,
        },
        "data_systems_integration": {
            "data_rows": data_rows[:5],
            "systems": _short(f"{sys_cat}（按系统类别规划，不预设特定付费供应商）", 80),
            "integration": integration,
        },
        "security_permissions": security_items,
        "phases_and_dependencies": {"items": phases, "timeline_placeholder": timeline_placeholder},
        "roles": roles,
        "delivery_and_acceptance": {
            "deliverables": deliverables,
            "acceptance": acceptance,
            "budget_placeholder": budget_placeholder,
        },
        "measurement_and_experiments": {
            "metrics": metrics,
            "experiment_design": "优先采用「试点对象上线前历史基线 vs 试点期表现」纵向对比；若同品类存在体量相近对象，可同步设置未启用 AI 的对照组以排除季节与大盘波动。",
            "kpi_placeholder": kpi_placeholder,
        },
        "risks_and_rollback": {"risks": risks[:4], "rollback": _short(rollback, 84)},
        "open_questions": open_q[:8],
    }


def is_degraded_plan(plan: dict | None) -> bool:
    return bool(plan and plan.get("generation_status", "ok") != "ok")


async def _generate_plan_sections(
    st: dict,
    user_request: str,
    vnum: int,
    prev_plan: dict | None = None,
) -> tuple[dict[str, Any], str, str | None]:
    """Invoke the ADK plan_writer LlmAgent to produce all 13 section bodies; surface explicit degraded status on failure."""
    base_sections = _deterministic_plan_sections(st)
    sel = st["selected_scenario"]
    scn = scoring.SCN[sel["id"]]
    ans = st.get("answers", {})
    diag = st.get("diagnosis") or {}
    mem = st["consult_memory"]

    brand = diag.get("brand") or guards.site_host(st.get("site_url", "")) or "Brand"
    site_host = guards.site_host(st.get("site_url", ""))
    version = f"v{vnum}"
    pain1_label = PAINS.get(ans.get("pain1", ""), "核心营销痛点")
    pain2_label = PAINS.get(ans.get("pain2") or "", "")
    goal_label = GOALS.get(ans.get("goal", ""), "业务增长与提效")
    first_act = directional.first_step(scn["id"], scn["first_step"])
    sys_cat = content.SYSTEMS.get(scn["l1_id"], "现有电商后台、内容管理与办公协作工具")

    clean_constraints = [_sanitize_client_item(c, 72) for c in mem.get("constraints", []) if (c or "").strip()]
    clean_scopes = [_sanitize_client_item(s, 72) for s in mem.get("scope_notes", []) if (s or "").strip()]
    clean_facts = [_sanitize_client_item(f, 80) for f in mem.get("facts", []) if (f or "").strip()]
    clean_assumps = [_sanitize_client_item(a, 80) for a in mem.get("assumptions", []) if (a or "").strip()]
    clean_open_q = [_sanitize_client_item(q, 80) for q in mem.get("open_questions", []) if (q or "").strip()]

    client_terms = [
        sel["id"],
        sel["name"],
        brand,
        site_host,
        *clean_constraints,
        *clean_scopes,
        *clean_facts,
        *clean_assumps,
        *clean_open_q,
    ]

    revision_context = None
    if prev_plan:
        revision_context = {
            "previous_version": prev_plan.get("version"),
            "previous_status": prev_plan.get("generation_status", "ok"),
            "previous_constraints": prev_plan.get("constraints_snapshot", []),
            "previous_goals": (prev_plan.get("sections") or {}).get("goals", [])[:3],
        }

    ctx_payload = {
        "brand": brand,
        "site_host": site_host,
        "version": version,
        "previous_version": prev_plan.get("version") if prev_plan else None,
        "revision_context": revision_context,
        "user_request": _sanitize_client_item(user_request, 240),
        "scenario": {
            "id": sel["id"],
            "name": sel["name"],
            "l1_name": scn["l1_name"],
            "desc": scn["desc"],
            "quad": sel["quad"],
            "readiness": sel["readiness"],
            "first_step_directional": first_act,
            "e_risk": scn["e_risk"],
            "integration": scn["integration"],
            "note": scn.get("note", ""),
        },
        "answers_labels": {
            "category": CATEGORY.get(ans.get("category", ""), ""),
            "stage": STAGE.get(ans.get("stage", ""), ""),
            "pain1": pain1_label,
            "pain2": pain2_label,
            "goal": goal_label,
            "channels": [CHANNELS[c] for c in ans.get("channels", ["A"]) if c in CHANNELS],
            "data": DATA.get(ans.get("data", "A"), ""),
            "team": TEAM.get(ans.get("team", "B"), ""),
            "tech": TECH.get(ans.get("tech", "1"), ""),
            "assets": [ASSETS[a] for a in ans.get("assets", []) if a in ASSETS],
        },
        "verified_site_observations": [
            f"{it['item']}：{it.get('note', '')}"
            for it in diag.get("items", [])
            if it.get("status") == "已观察到"
        ],
        "unverified_site_items": [
            f"{it['item']}（{it.get('status')}）"
            for it in diag.get("items", [])
            if it.get("status") in ("需客户确认", "未获取到")
        ],
        "constraints": clean_constraints,
        "scope_notes": clean_scopes,
        "facts": clean_facts or base_sections["state_and_assumptions"]["facts"],
        "assumptions": clean_assumps or base_sections["state_and_assumptions"]["assumptions"],
        "unknowns": base_sections["state_and_assumptions"]["unknowns"],
        "open_questions": clean_open_q,
        "recent_turns": [
            {"role": t.get("role", "user"), "text": _sanitize_client_item(t.get("text", ""), 140)}
            for t in mem.get("turns", [])[-6:]
        ],
        "data_rows_seed": base_sections["data_systems_integration"]["data_rows"],
        "metrics_seed": base_sections["measurement_and_experiments"]["metrics"],
        "systems_category": sys_cat,
    }

    agent = LlmAgent(
        name="plan_writer",
        model=llm.make_model(mock_fixtures.plan_response, agent_name="plan_writer"),
        instruction=PLAN_WRITER_INSTRUCTION,
        output_schema=DetailedPlanDraft,
        generate_content_config=types.GenerateContentConfig(
            temperature=0.2,
            thinking_config=types.ThinkingConfig(thinking_budget=llm.thinking_budget("content")),
        ),
    )
    prompt = (
        f"请根据以下会话证据与上下文生成 {version} 版 13 节详细落地规划草稿 JSON：\n"
        f"<<PLAN_CTX>>{json.dumps(ctx_payload, ensure_ascii=False)}<</PLAN_CTX>>"
    )
    try:
        raw, _ = await llm.run_once(agent, prompt)
        raw_obj = llm.parse_json_loose(raw)
        if not isinstance(raw_obj, dict):
            raise ValueError("non_dict_json")
        parsed = DetailedPlanDraft.model_validate(raw_obj)
    except Exception as exc:  # noqa: BLE001
        err_code = type(exc).__name__
        log.warning("plan_writer degraded_draft: %s", err_code)
        return base_sections, "degraded_draft", err_code

    def clean_txt(val: str, fb: str = "", cap: int = 160) -> str:
        return _clean_plan_text(val, fb, max_len=cap, client_terms=client_terms)

    goals = _clean_str_list(parsed.goals, [], max_len=150, max_items=8, client_terms=client_terms)
    in_scope = _clean_str_list(parsed.in_scope, [], max_len=150, max_items=10, client_terms=client_terms)
    out_of_scope = _clean_str_list(parsed.out_of_scope, [], max_len=150, max_items=12, client_terms=client_terms)
    ai_does = _clean_str_list(parsed.ai_does, [], max_len=150, max_items=8, client_terms=client_terms)
    human_does = _clean_str_list(parsed.human_does, [], max_len=150, max_items=8, client_terms=client_terms)
    rules_do = _clean_str_list(parsed.rules_do, base_sections["human_ai_split"]["rules_do"], max_len=150, max_items=8, client_terms=client_terms)

    proc_steps = []
    for s in parsed.process_steps[:10]:
        nm = clean_txt(s.name, "", 32)
        ti = clean_txt(s.trigger_input, "", 150)
        rl = clean_txt(s.role, "", 32)
        rg = clean_txt(s.review_gate, "", 120)
        if nm and ti and rl and rg:
            proc_steps.append({"name": nm, "trigger_input": ti, "role": rl, "review_gate": rg})

    phases = []
    for p in parsed.phases[:6]:
        p_name = clean_txt(p.name, "", 28)
        p_goal = clean_txt(p.goal, "", 110)
        p_dep = clean_txt(p.dependency, "", 110)
        p_acts = _clean_str_list(p.actions, [], max_len=120, max_items=6, client_terms=client_terms)
        p_exit = clean_txt(p.exit, "", 110)
        if p_name and p_goal and p_dep and p_acts and p_exit:
            phases.append({"name": p_name, "goal": p_goal, "dependency": p_dep, "actions": p_acts, "exit": p_exit})

    risks = _clean_str_list(parsed.risks, [], max_len=150, max_items=10, client_terms=client_terms)

    # Reject empty/unusable model output rather than silently returning base_sections as a normal plan
    if not (goals and in_scope and out_of_scope and len(proc_steps) >= 2 and ai_does and human_does and len(phases) >= 2 and risks):
        log.warning("plan_writer degraded_draft: unusable_section_content")
        return base_sections, "degraded_draft", "unusable_section_content"

    # Guarantee explicit client scope notes and constraints are preserved near top (for both MD/HTML and plan PPTX)
    for sn in reversed(clean_scopes):
        if not any(sn in x for x in in_scope):
            in_scope.insert(0, f"客户限定范围：{sn}")
    in_scope = _dedupe_semantic_items(in_scope)[:10]

    for c in reversed(clean_constraints):
        if not any(c in x for x in out_of_scope):
            out_of_scope.insert(0, f"客户明确约束：{c}")
    out_of_scope = _dedupe_semantic_items(out_of_scope)[:12]

    facts_list = _clean_str_list(parsed.facts_notes, base_sections["state_and_assumptions"]["facts"], max_len=150, max_items=12, client_terms=client_terms)
    for f in reversed(clean_facts):
        if not any(f in x for x in facts_list):
            facts_list.insert(0, f)
    facts_list = _dedupe_semantic_items(facts_list)[:12]

    assumptions_list = _clean_str_list(parsed.assumptions_notes, base_sections["state_and_assumptions"]["assumptions"], max_len=150, max_items=12, client_terms=client_terms)
    for a in reversed(clean_assumps):
        if not any(a in x for x in assumptions_list):
            assumptions_list.insert(0, a)
    assumptions_list = _dedupe_semantic_items(assumptions_list)[:12]

    unknowns_list = _clean_str_list(parsed.unknowns_notes, base_sections["state_and_assumptions"]["unknowns"], max_len=150, max_items=12, client_terms=client_terms)
    unknowns_list = _dedupe_semantic_items(unknowns_list)[:12]

    data_rows = []
    for r in parsed.data_rows[:10]:
        it = clean_txt(r.item, "", 48)
        src = clean_txt(r.source, "", 48)
        st_lbl = r.status if r.status in ("已具备", "需补充", "待确认") else "待确认"
        nt = clean_txt(r.note, "", 120)
        if it and src and nt:
            data_rows.append({"item": it, "source": src, "status": st_lbl, "note": nt})
    if not data_rows:
        data_rows = base_sections["data_systems_integration"]["data_rows"]

    sec_items = []
    for s_it in parsed.security_permissions[:10]:
        tp = clean_txt(s_it.topic, "", 32)
        ct = clean_txt(s_it.control, "", 150)
        if tp and ct:
            sec_items.append({"topic": tp, "control": ct})
    if not sec_items:
        sec_items = base_sections["security_permissions"]

    roles = []
    for rl in parsed.roles[:10]:
        r_name = clean_txt(rl.role, "", 32)
        r_resp = clean_txt(rl.responsibility, "", 140)
        r_focus = clean_txt(rl.stage_focus, "", 56)
        if r_name and r_resp and r_focus:
            roles.append({"role": r_name, "responsibility": r_resp, "stage_focus": r_focus})
    if not roles:
        roles = base_sections["roles"]

    metrics = []
    for m in parsed.metrics[:10]:
        m_name = clean_txt(m.name, "", 44)
        m_dir = m.direction if m.direction in ("上升", "下降") else "上升"
        m_exp = clean_txt(m.experiment, "", 80)
        m_why = clean_txt(m.why, "", 120)
        if m_name and m_exp and m_why:
            metrics.append({"name": m_name, "direction": m_dir, "experiment": m_exp, "why": m_why})
    if not metrics:
        metrics = base_sections["measurement_and_experiments"]["metrics"]

    deliverables = _clean_str_list(parsed.deliverables, base_sections["delivery_and_acceptance"]["deliverables"], max_len=150, max_items=12, client_terms=client_terms)
    acceptance = _clean_str_list(parsed.acceptance, base_sections["delivery_and_acceptance"]["acceptance"], max_len=150, max_items=12, client_terms=client_terms)
    open_q = _clean_str_list(parsed.open_questions, base_sections["open_questions"], max_len=160, max_items=20, client_terms=client_terms)
    for q in reversed(clean_open_q):
        if not any(q in x for x in open_q):
            open_q.insert(0, q)
    open_q = _dedupe_semantic_items(open_q)[:20]

    sections = {
        "goals": goals,
        "scope": {"in_scope": in_scope, "out_of_scope": out_of_scope},
        "state_and_assumptions": {
            "facts": facts_list[:12],
            "assumptions": assumptions_list[:12],
            "unknowns": unknowns_list[:12],
        },
        "business_process": proc_steps,
        "human_ai_split": {
            "ai_does": ai_does,
            "human_does": human_does,
            "rules_do": rules_do,
            "guardrail_note": normalize_plain_note(
                clean_txt(
                    normalize_plain_note(parsed.guardrail_note, ""),
                    base_sections["human_ai_split"]["guardrail_note"],
                    160,
                ),
                base_sections["human_ai_split"]["guardrail_note"],
                160,
            ),
        },
        "data_systems_integration": {
            "data_rows": data_rows[:10],
            "systems": clean_txt(parsed.systems, base_sections["data_systems_integration"]["systems"], 200),
            "integration": clean_txt(parsed.integration, base_sections["data_systems_integration"]["integration"], 260),
        },
        "security_permissions": sec_items,
        "phases_and_dependencies": {
            "items": phases,
            "timeline_placeholder": normalize_plain_note(
                base_sections["phases_and_dependencies"]["timeline_placeholder"],
                DEFAULT_TIMELINE_NOTE,
            ),
        },
        "roles": roles,
        "delivery_and_acceptance": {
            "deliverables": deliverables,
            "acceptance": acceptance,
            "budget_placeholder": normalize_plain_note(
                base_sections["delivery_and_acceptance"]["budget_placeholder"],
                DEFAULT_BUDGET_NOTE,
            ),
        },
        "measurement_and_experiments": {
            "metrics": metrics,
            "experiment_design": clean_txt(parsed.experiment_design, base_sections["measurement_and_experiments"]["experiment_design"], 280),
            "kpi_placeholder": normalize_plain_note(
                base_sections["measurement_and_experiments"]["kpi_placeholder"],
                DEFAULT_KPI_NOTE,
            ),
        },
        "risks_and_rollback": {
            "risks": risks[:12],
            "rollback": _normalize_rollback_text(clean_txt(parsed.rollback, base_sections["risks_and_rollback"]["rollback"], 240), 240),
        },
        "open_questions": open_q[:20],
    }
    return sections, "ok", None


async def create_plan_version(st: dict, user_request: str = "", now: float | None = None) -> dict:
    """Create and store a new versioned 13-section implementation plan for the currently selected scenario."""
    ts = time.time() if now is None else now
    sel = st["selected_scenario"]
    scn_id = sel["id"]
    existing_for_scn = [p for p in st.get("plan_versions", []) if p.get("scenario_id") == scn_id]
    prev_plan = existing_for_scn[-1] if existing_for_scn else None
    vnum = len(existing_for_scn) + 1
    version = f"v{vnum}"
    plan_id = f"{scn_id}-{version}"

    sections, gen_status, gen_error = await _generate_plan_sections(st, user_request, vnum, prev_plan=prev_plan)
    brand = (st.get("diagnosis") or {}).get("brand") or guards.site_host(st.get("site_url", "")) or "Brand"

    rec = {
        "plan_id": plan_id,
        "version": version,
        "version_num": vnum,
        "scenario_id": scn_id,
        "scenario_name": sel["name"],
        "brand": brand,
        "site_host": guards.site_host(st.get("site_url", "")),
        "created_at": ts,
        "expires_at": ts + state.plan_ttl_s(),
        "expired": False,
        "confirmed": False,
        "confirmed_at": None,
        "generation_status": gen_status,
        "generation_error": gen_error,
        "constraints_snapshot": list(st["consult_memory"].get("constraints", [])),
        "sections": sections,
    }
    rec["markdown"] = render_markdown(rec)
    rec["deck"] = build_plan_deck(rec, st) if gen_status == "ok" else None

    st.setdefault("plan_versions", []).append(rec)
    st["current_plan_id"] = plan_id
    st["stage"] = "plan"
    return rec


def confirm_current_plan(st: dict, now: float | None = None) -> tuple[dict | None, str]:
    """Confirm the active plan version so PPT generation can bind strictly to it. Degraded/failed drafts cannot be confirmed."""
    plan, status = state.get_current_plan(st, now)
    if status != "ok" or not plan:
        return plan, status
    if is_degraded_plan(plan):
        plan["confirmed"] = False
        plan["confirmed_at"] = None
        return plan, "degraded"
    plan["confirmed"] = True
    plan["confirmed_at"] = time.time() if now is None else now
    normalize_plan_notes_in_place(plan["sections"])
    plan["markdown"] = render_markdown(plan)
    plan["deck"] = build_plan_deck(plan, st)
    return plan, "ok"


def render_markdown(plan: dict) -> str:
    sec = plan["sections"]
    normalize_plan_notes_in_place(sec)
    degraded = is_degraded_plan(plan)
    if degraded:
        status_str = "失败/降级草稿（模型生成异常，不可直接确认）"
        title_suffix = f"{plan['version']}｜失败/降级草稿"
    else:
        status_str = "已确认" if plan.get("confirmed") else "待确认草稿"
        title_suffix = plan["version"]
    lines = [
        f"# {plan['brand']}｜{plan['scenario_name']} 详细落地规划（{title_suffix}）",
        "",
        f"- **规划版本**：`{plan['version']}`（状态：{status_str}）",
        f"- **目标场景**：{plan['scenario_name']}",
        f"- **参考站点**：{plan.get('site_host') or '待补充'}（仅基于公开页面方向性观察与会话输入）",
        f"- **说明**：本文档严格区分已确认事实、工作假设与未知项；未获客户确认的预算、排期工期与 KPI 目标值均以「待确认」显式占位，不编造具体数值。",
        "",
    ]
    if degraded:
        lines.extend([
            "> **⚠️ 失败/降级草稿提示**：本次详细规划模型生成失败或返回内容不可用，下方仅为基于会话记录生成的应急降级框架草稿，并非完整定制规划，不可直接确认或用于生成 PPT。请重新发送「生成详细落地规划」重试。",
            "",
        ])
    lines.extend([
        "## 1. 目标",
        *[f"- {g}" for g in sec["goals"]],
        "",
        "## 2. 范围",
        "### 2.1 本期纳入范围（In Scope）",
        *[f"- {x}" for x in sec["scope"]["in_scope"]],
        "",
        "### 2.2 暂不纳入与边界约束（Out of Scope & Constraints）",
        *[f"- {x}" for x in sec["scope"]["out_of_scope"]],
        "",
        "## 3. 现状与假设",
        "### 3.1 已确认事实（Facts）",
        *[f"- {x}" for x in sec["state_and_assumptions"]["facts"]],
        "",
        "### 3.2 工作假设（Assumptions）",
        *[f"- {x}" for x in sec["state_and_assumptions"]["assumptions"]],
        "",
        "### 3.3 未知项与待核实信息（Unknowns）",
        *[f"- {x}" for x in sec["state_and_assumptions"]["unknowns"]],
        "",
        "## 4. 业务流程",
        "| 步骤 | 环节名称 | 触发与输入资料 | 负责角色 | 人工审核与控制门禁 |",
        "|---|---|---|---|---|",
        *[
            f"| {idx} | {s['name']} | {s['trigger_input']} | {s['role']} | {s['review_gate']} |"
            for idx, s in enumerate(sec["business_process"], 1)
        ],
        "",
        "## 5. 人机分工",
        "### 5.1 AI 职责（分析与初稿辅助）",
        *[f"- {x}" for x in sec["human_ai_split"]["ai_does"]],
        "",
        "### 5.2 人工职责（审核与最终决策）",
        *[f"- {x}" for x in sec["human_ai_split"]["human_does"]],
        "",
        "### 5.3 规则与系统职责（脱敏与留痕）",
        *[f"- {x}" for x in sec["human_ai_split"]["rules_do"]],
        "",
        f"> **{sec['human_ai_split']['guardrail_note']}**",
        "",
        "## 6. 数据 / 系统 / 集成",
        "### 6.1 所需数据与就绪度",
        "| 所需数据或资料 | 来源类型 | 当前状态 | 落地处理说明 |",
        "|---|---|---|---|",
        *[f"| {r['item']} | {r['source']} | {r['status']} | {r['note']} |" for r in sec["data_systems_integration"]["data_rows"]],
        "",
        f"- **涉及系统类别**：{sec['data_systems_integration']['systems']}",
        f"- **集成路径设计**：{sec['data_systems_integration']['integration']}",
        "",
        "## 7. 安全 / 权限",
        *[f"- **{it['topic']}**：{it['control']}" for it in sec["security_permissions"]],
        "",
        "## 8. 实施阶段与依赖",
        f"- **{sec['phases_and_dependencies']['timeline_placeholder']}**",
        "",
    ])
    for idx, ph in enumerate(sec["phases_and_dependencies"]["items"], 1):
        lines.extend([
            f"### 阶段 {idx}：{ph['name']}",
            f"- **阶段目标**：{ph['goal']}",
            f"- **前置依赖**：{ph['dependency']}",
            f"- **关键动作**：{'；'.join(ph['actions'])}",
            f"- **准出条件**：{ph['exit']}",
            "",
        ])
    lines.extend([
        "## 9. 角色职责",
        "| 角色 | 核心职责 | 主要参与阶段 |",
        "|---|---|---|",
        *[f"| {r['role']} | {r['responsibility']} | {r['stage_focus']} |" for r in sec["roles"]],
        "",
        "## 10. 交付与验收",
        "### 10.1 核心交付物",
        *[f"- {d}" for d in sec["delivery_and_acceptance"]["deliverables"]],
        "",
        "### 10.2 定性验收准则",
        *[f"- {a}" for a in sec["delivery_and_acceptance"]["acceptance"]],
        "",
        f"- **{sec['delivery_and_acceptance']['budget_placeholder']}**",
        "",
        "## 11. 测量 / 实验",
        f"- **实验与对照方式**：{sec['measurement_and_experiments']['experiment_design']}",
        f"- **{sec['measurement_and_experiments']['kpi_placeholder']}**",
        "",
        "| 观察指标 | 期望方向 | 实验与对照方式 | 业务关联说明 |",
        "|---|---|---|---|",
        *[f"| {m['name']} | {m['direction']} | {m['experiment']} | {m['why']} |" for m in sec["measurement_and_experiments"]["metrics"]],
        "",
        "## 12. 风险 / 回滚",
        "### 12.1 主要风险",
        *[f"- {r}" for r in sec["risks_and_rollback"]["risks"]],
        "",
        "### 12.2 回滚与应急兜底",
        f"- {sec['risks_and_rollback']['rollback']}",
        "",
        "## 13. 待确认事项",
        *[f"- [ ] {q}" for q in sec["open_questions"]],
        "",
        "---",
        f"*{content.DISCLAIMER}*",
        "",
    ])
    return "\n".join(lines)


def render_html(plan: dict) -> str:
    """Self-contained, XSS-safe HTML export of the exact plan version (emitted ONLY when requested)."""
    sec = plan["sections"]
    normalize_plan_notes_in_place(sec)
    e = html.escape
    degraded = is_degraded_plan(plan)
    if degraded:
        status_str = "失败/降级草稿（模型生成异常，不可直接确认）"
        degraded_banner = (
            '<div class="note"><strong>⚠️ 失败/降级草稿：</strong>'
            "本次详细规划模型生成失败或返回内容不可用，当前仅为基于会话记录生成的应急降级框架草稿，"
            "不可直接确认或用于生成 PPT。请重新发送「生成详细落地规划」重试。</div>"
        )
    else:
        status_str = "已确认" if plan.get("confirmed") else "待确认草稿"
        degraded_banner = ""

    def ul(items: list[str]) -> str:
        return "<ul>" + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>"

    proc_rows = "".join(
        f"<tr><td>{i}</td><td>{e(s['name'])}</td><td>{e(s['trigger_input'])}</td><td>{e(s['role'])}</td><td>{e(s['review_gate'])}</td></tr>"
        for i, s in enumerate(sec["business_process"], 1)
    )
    data_rows = "".join(
        f"<tr><td>{e(r['item'])}</td><td>{e(r['source'])}</td><td>{e(r['status'])}</td><td>{e(r['note'])}</td></tr>"
        for r in sec["data_systems_integration"]["data_rows"]
    )
    phase_blocks = "".join(
        f"<div class='card'><h3>阶段 {i}：{e(p['name'])}</h3>"
        f"<p><strong>阶段目标：</strong>{e(p['goal'])}</p>"
        f"<p><strong>前置依赖：</strong>{e(p['dependency'])}</p>"
        f"<p><strong>关键动作：</strong>{e('；'.join(p['actions']))}</p>"
        f"<p><strong>准出条件：</strong>{e(p['exit'])}</p></div>"
        for i, p in enumerate(sec["phases_and_dependencies"]["items"], 1)
    )
    role_rows = "".join(
        f"<tr><td>{e(r['role'])}</td><td>{e(r['responsibility'])}</td><td>{e(r['stage_focus'])}</td></tr>"
        for r in sec["roles"]
    )
    metric_rows = "".join(
        f"<tr><td>{e(m['name'])}</td><td>{e(m['direction'])}</td><td>{e(m['experiment'])}</td><td>{e(m['why'])}</td></tr>"
        for m in sec["measurement_and_experiments"]["metrics"]
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(plan['brand'])} - {e(plan['scenario_name'])} 详细落地规划（{e(plan['version'])}）</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif; color: #1f2937; max-width: 960px; margin: 32px auto; padding: 0 20px; line-height: 1.65; }}
  h1 {{ color: #1e3a8a; border-bottom: 2px solid #dbeafe; padding-bottom: 12px; }}
  h2 {{ color: #1e40af; margin-top: 28px; border-left: 4px solid #2563eb; padding-left: 10px; }}
  h3 {{ color: #374151; margin-top: 16px; }}
  .meta {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 18px; margin-bottom: 24px; }}
  .note {{ background: #fffbeb; border-left: 4px solid #d97706; padding: 10px 14px; margin: 12px 0; }}
  .card {{ border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px 16px; margin-bottom: 12px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 12px 0; }}
  th, td {{ border: 1px solid #d1d5db; padding: 8px 10px; text-align: left; font-size: 14px; }}
  th {{ background: #eff6ff; color: #1e3a8a; }}
  footer {{ margin-top: 36px; font-size: 12px; color: #6b7280; border-top: 1px solid #e5e7eb; padding-top: 12px; }}
</style>
</head>
<body>
<h1>{e(plan['brand'])}｜{e(plan['scenario_name'])} 详细落地规划（{e(plan['version'])}）</h1>
<div class="meta">
  <p><strong>规划版本：</strong>{e(plan['version'])}（{e(status_str)}）｜<strong>目标场景：</strong>{e(plan['scenario_name'])}｜<strong>参考域名：</strong>{e(plan.get('site_host') or '待补充')}</p>
  <p>说明：严格区分已确认事实、工作假设与未知项；未获确认的预算、工期与 KPI 目标值均以「待确认」占位。</p>
</div>
{degraded_banner}
<h2>1. 目标</h2>{ul(sec['goals'])}
<h2>2. 范围</h2><h3>2.1 本期纳入范围</h3>{ul(sec['scope']['in_scope'])}<h3>2.2 暂不纳入与边界约束</h3>{ul(sec['scope']['out_of_scope'])}
<h2>3. 现状与假设</h2><h3>3.1 已确认事实（Facts）</h3>{ul(sec['state_and_assumptions']['facts'])}<h3>3.2 工作假设（Assumptions）</h3>{ul(sec['state_and_assumptions']['assumptions'])}<h3>3.3 未知项与待核实信息（Unknowns）</h3>{ul(sec['state_and_assumptions']['unknowns'])}
<h2>4. 业务流程</h2><table><thead><tr><th>#</th><th>环节</th><th>触发与输入</th><th>负责角色</th><th>人工审核门禁</th></tr></thead><tbody>{proc_rows}</tbody></table>
<h2>5. 人机分工</h2><h3>5.1 AI 职责</h3>{ul(sec['human_ai_split']['ai_does'])}<h3>5.2 人工职责</h3>{ul(sec['human_ai_split']['human_does'])}<h3>5.3 规则与系统职责</h3>{ul(sec['human_ai_split']['rules_do'])}<div class="note">{e(sec['human_ai_split']['guardrail_note'])}</div>
<h2>6. 数据 / 系统 / 集成</h2><table><thead><tr><th>数据或资料</th><th>来源类型</th><th>状态</th><th>说明</th></tr></thead><tbody>{data_rows}</tbody></table><p><strong>涉及系统类别：</strong>{e(sec['data_systems_integration']['systems'])}</p><p><strong>集成路径设计：</strong>{e(sec['data_systems_integration']['integration'])}</p>
<h2>7. 安全 / 权限</h2>{ul([f"{it['topic']}：{it['control']}" for it in sec['security_permissions']])}
<h2>8. 实施阶段与依赖</h2><div class="note">{e(sec['phases_and_dependencies']['timeline_placeholder'])}</div>{phase_blocks}
<h2>9. 角色职责</h2><table><thead><tr><th>角色</th><th>核心职责</th><th>主要参与阶段</th></tr></thead><tbody>{role_rows}</tbody></table>
<h2>10. 交付与验收</h2><h3>10.1 核心交付物</h3>{ul(sec['delivery_and_acceptance']['deliverables'])}<h3>10.2 定性验收准则</h3>{ul(sec['delivery_and_acceptance']['acceptance'])}<div class="note">{e(sec['delivery_and_acceptance']['budget_placeholder'])}</div>
<h2>11. 测量 / 实验</h2><p><strong>实验设计：</strong>{e(sec['measurement_and_experiments']['experiment_design'])}</p><div class="note">{e(sec['measurement_and_experiments']['kpi_placeholder'])}</div><table><thead><tr><th>观察指标</th><th>期望方向</th><th>实验与对照</th><th>业务说明</th></tr></thead><tbody>{metric_rows}</tbody></table>
<h2>12. 风险 / 回滚</h2><h3>12.1 主要风险</h3>{ul(sec['risks_and_rollback']['risks'])}<h3>12.2 回滚与应急兜底</h3><p>{e(sec['risks_and_rollback']['rollback'])}</p>
<h2>13. 待确认事项</h2>{ul(sec['open_questions'])}
<footer>{e(content.DISCLAIMER)}</footer>
</body>
</html>"""


def _pad_items(items: list[str], min_len: int, max_len: int, str_cap: int, pad_text: str) -> list[str]:
    deduped = _dedupe_semantic_items([x for x in (items or []) if (x or "").strip()])
    out = [_short(x, str_cap) for x in deduped][:max_len]
    idx = 0
    while len(out) < min_len:
        idx += 1
        cand = _short(pad_text if idx == 1 else f"{pad_text}（补充项）", str_cap)
        out.append(cand)
    return out


def build_plan_deck(plan: dict, st: dict | None = None) -> dict:
    """Assemble and schema-validate the adaptive >=12-slide 'aidea-plan-v1' PPTX payload from a plan record."""
    st = st or {}
    sec = plan["sections"]
    normalize_plan_notes_in_place(sec)
    brand = _short(plan["brand"], 32)
    scn_name = _short(plan["scenario_name"], 64)
    ver = _short(plan["version"], 16)
    host = plan.get("site_host") or "公开官网"
    confirmed = bool(plan.get("confirmed"))
    status_label = "已确认" if confirmed else "待确认草稿"
    status_ref = f"已确认规划 {ver}" if confirmed else f"待确认草稿 {ver}"
    sub_lead = f"基于已确认落地规划（{ver}）生成的可编辑实施演示稿" if confirmed else f"基于落地规划待确认草稿（{ver}）生成的可编辑演示稿"

    meta_obj: dict[str, Any] = {
        "template": "aidea-plan-v1",
        "brand": brand,
        "scenario_id": _short(plan["scenario_id"], 16),
        "scenario_name": scn_name,
        "plan_id": _short(plan["plan_id"], 48),
        "plan_version": ver,
        "plan_status": status_label,
        "version_label": _short(content.version_label(), 36),
    }
    sample_lbl = (plan.get("sample_label") or (plan.get("meta") or {}).get("sample_label") or st.get("sample_label") or "").strip()
    if sample_lbl:
        meta_obj["sample_label"] = _short(sample_lbl, 24)

    exp_design_raw = (sec.get("measurement_and_experiments") or {}).get("experiment_design") or ""
    exp_design_clean = _short(exp_design_raw, 280)

    measurement_obj: dict[str, Any] = {
        "metrics": [
            {
                "name": _short(m["name"], 44),
                "direction": m["direction"] if m["direction"] in ("上升", "下降") else "上升",
                "experiment": _short(m["experiment"], 80),
                "why": _short(m["why"], 120),
            }
            for m in sec["measurement_and_experiments"]["metrics"][:10]
        ],
        "kpi_note": _short(sec["measurement_and_experiments"]["kpi_placeholder"], 140),
    }
    if exp_design_clean:
        measurement_obj["experiment_design"] = exp_design_clean

    deck = {
        "meta": meta_obj,
        "cover": {
            "title": _short(f"{brand}｜{scn_name}落地规划", 56),
            "subtitle": _short(sub_lead, 96),
            "basis": _short(f"依据：{host} 公开信息、单场景咨询记忆与{status_ref}", 96),
            "org": _short(plan.get("org") or "飞书深诺 Meet Social｜AI Workshop 内部测试版", 56),
        },
        "goals_scope": {
            "goals": _pad_items(sec["goals"], 1, 10, 150, "建立人机协同试点闭环并沉淀复盘规范"),
            "in_scope": _pad_items(sec["scope"]["in_scope"], 1, 12, 150, "聚焦选定试点范围开展小规模受控验证"),
            "out_of_scope": _pad_items(sec["scope"]["out_of_scope"], 1, 14, 150, "不在无人工复核条件下自动对外发布或改动系统"),
        },
        "state_assumptions": {
            "facts": _pad_items(sec["state_and_assumptions"]["facts"], 1, 12, 150, f"客户已选定「{scn_name}」作为当前优先深入场景"),
            "assumptions": _pad_items(sec["state_and_assumptions"]["assumptions"], 1, 12, 150, "试点期优先以导出文件跑通闭环，不强依赖系统改造"),
            "unknowns": _pad_items(sec["state_and_assumptions"]["unknowns"], 1, 12, 150, "历史业务基线、工期与预算需由客户内部进一步核定"),
        },
        "process": {
            "steps": [
                {
                    "name": _short(s["name"], 32),
                    "trigger_input": _short(s["trigger_input"], 150),
                    "role": _short(s["role"], 32),
                    "review_gate": _short(s["review_gate"], 120),
                }
                for s in sec["business_process"][:12]
            ],
        },
        "human_ai": {
            "ai_does": _pad_items(sec["human_ai_split"]["ai_does"], 1, 10, 150, "输出结构化候选初稿并附依据索引"),
            "human_does": _pad_items(sec["human_ai_split"]["human_does"], 1, 10, 150, "负责事实核查、合规把关与最终发布审批"),
            "rules_do": _pad_items(sec["human_ai_split"]["rules_do"], 1, 10, 150, "执行输入脱敏与规划版本记录留痕"),
            "guardrail_note": _short(sec["human_ai_split"]["guardrail_note"], 160),
        },
        "data_systems": {
            "data_rows": [
                {
                    "item": _short(r["item"], 48),
                    "source": _short(r["source"], 48),
                    "status": r["status"] if r["status"] in ("已具备", "需补充", "待确认") else "待确认",
                    "note": _short(r["note"], 120),
                }
                for r in sec["data_systems_integration"]["data_rows"][:10]
            ],
            "systems": _short(sec["data_systems_integration"]["systems"], 200),
            "integration": _short(sec["data_systems_integration"]["integration"], 260),
        },
        "security": {
            "items": [
                {"topic": _short(it["topic"], 32), "control": _short(it["control"], 150)}
                for it in sec["security_permissions"][:10]
            ],
        },
        "phases": {
            "items": [
                {
                    "name": _short(p["name"], 28),
                    "goal": _short(p["goal"], 110),
                    "dependency": _short(p["dependency"], 110),
                    "actions": _pad_items(p["actions"], 1, 6, 120, "记录执行结果并完成人工复核"),
                    "exit": _short(p["exit"], 110),
                }
                for p in sec["phases_and_dependencies"]["items"][:6]
            ],
            "timeline_note": _short(sec["phases_and_dependencies"]["timeline_placeholder"], 140),
        },
        "roles": {
            "rows": [
                {
                    "role": _short(r["role"], 32),
                    "responsibility": _short(r["responsibility"], 140),
                    "stage_focus": _short(r["stage_focus"], 56),
                }
                for r in sec["roles"][:10]
            ],
        },
        "delivery_acceptance": {
            "deliverables": _pad_items(sec["delivery_and_acceptance"]["deliverables"], 1, 12, 150, "试点复盘记录与扩展建议"),
            "acceptance": _pad_items(sec["delivery_and_acceptance"]["acceptance"], 1, 12, 150, "输出内容通过人工审核且无合规偏差"),
            "budget_note": _short(sec["delivery_and_acceptance"]["budget_placeholder"], 140),
        },
        "measurement": measurement_obj,
        "risks_open": {
            "risks": _pad_items(sec["risks_and_rollback"]["risks"], 1, 12, 150, "审核资源投入不足可能影响试点推进节奏"),
            "rollback": _normalize_rollback_text(sec["risks_and_rollback"]["rollback"], 240),
            "open_questions": _pad_items(sec["open_questions"], 1, 20, 160, "具体预算、排期与 KPI 基线待确认"),
            "disclaimer": _short(content.DISCLAIMER, 320),
        },
    }
    deck = content.tidy(deck)
    jsonschema.validate(deck, PLAN_DECK_SCHEMA)
    return deck


def plan_chat_overview(plan: dict, fmt: str = "md") -> str:
    """Concise chat overview accompanying the downloadable plan document."""
    ver = plan["version"]
    fmt_label = "Markdown 与 HTML" if fmt == "both" else ("HTML" if fmt == "html" else "Markdown")
    constraints = plan.get("constraints_snapshot") or []
    c_line = f"- **已保留你的约束**：{'；'.join(constraints)}\n" if constraints else ""
    if is_degraded_plan(plan):
        lines = [
            f"⚠️ **《{plan['scenario_name']}》落地规划（{ver}｜失败/降级草稿）**",
            "",
            f"本次模型生成详细规划未成功，随附的 **{fmt_label}** 仅为基于已记录场景与约束整理的**应急降级框架草稿**，并非完整定制规划。",
            f"{c_line}- **状态限制**：该失败/降级草稿**不可直接确认**，也不可用于生成 PPT。",
            "- **下一步**：请回复「重新生成规划」或点击下方按钮重试生成完整详细落地规划；你也可以先补充更多业务信息后再重试。",
        ]
        return guards.tidy_text("\n".join(lines))

    status = "已确认" if plan.get("confirmed") else "待你确认"
    c_ok_line = f"- **已写入你的约束**：{'；'.join(constraints)}\n" if constraints else ""
    lines = [
        f"已为你生成 **《{plan['scenario_name']}》详细落地规划（{ver}｜{status}）**，并附带 **{fmt_label}** 文档供下载。",
        "",
        f"{c_ok_line}- **涵盖完整章节**：目标、范围、现状与假设（已分离事实/假设/未知项）、业务流程、人机分工、数据/系统/集成、安全/权限、实施阶段与依赖、角色职责、交付与验收、测量/实验、风险/回滚、待确认事项。",
        "- **严谨边界**：工期排期、预算投入与具体 KPI 目标值均保留「待确认」显式占位，未编造任何数值。",
        "",
    ]
    if plan.get("confirmed"):
        lines.append(f"当前版本 `{ver}` 已确认。如需可编辑演示稿，请点击下方「按已确认规划生成 PPT」或明确回复「生成 PPT」；你也可以继续提出修改意见生成下一版。")
    else:
        lines.append(
            f"请先审阅 `{ver}` 规划文档：\n"
            "- 如需增删约束、调整流程或补充已知信息，直接在对话里告诉我，我会为你生成新版（如 v2）；\n"
            "- 如需 HTML 格式可回复「导出 HTML」；\n"
            f"- 如确认本版内容无误，请点击「确认当前规划版本」或回复「确认 {ver}」，确认后即可按本版生成可编辑 PPT。"
        )
    return guards.tidy_text("\n".join(lines))
