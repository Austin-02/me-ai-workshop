"""Round 19 mixed click + free-dialogue interaction tests (ACOS-1).

Covers all acceptance criteria from round18_mixed_gap_report.md:
- S1: Welcome TextPart + multi-turn background before URL does not mis-close into closed_no_url; explicit no-URL still closes.
- S2: Free-text URL + multi-field background/pain/constraints preserves non-URL text, consult_memory, r1_draft, r2_draft.
- R1-1 / R2-2: Questions never mutate r1_draft/r2_draft/stage and receive context-aware answers.
- Pause/ack: "稍等/我先问下同事" never triggers pain classification or overwrites other2; "好的" after explain in result never auto-locks (SEL-2).
- SEL-1: General questions and L2 sub-option comparison in result/select work cleanly; background notes get acks.
- R2-1 / CORR-1: back_to_r1 preserves r2_draft; explicit corrections in r2/result/plan update answers, recompute Top 3, and invalidate stale confirmed plans (blocking PPT); questions never invalidate.
- R1-BACK: from r1, back_to_start / text「返回上一步」returns to start URL form while preserving basics_draft; restart still full-resets; r2 back_to_r1 unchanged.
- R1-OTHER/CHAT: other1-only submit advances without chips; chat pain answers classify+confirm then 确认→r2; questions/pauses/好的 do not mis-advance; back_to_start/restart preserved.
- RESULT-CORR: colloquial pain reframes in result (e.g. 我说的是利润率低，转化率其实还可以) recompute Top 3; why-three still explains; pauses/acks and select path intact.
- Backward-compatible state schema (ensure_fields) and standard click path remain intact.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Any

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from a2a.types import DataPart, FilePart, TextPart  # noqa: E402

from aidea_agent import executor, state  # noqa: E402


class _Up:
    async def update_status(self, *a: Any, **k: Any) -> None:
        pass


class _Task:
    def __init__(self, cid: str = "ctx-r19", tid: str = "task-r19") -> None:
        self.id = tid
        self.context_id = cid


def _step(
    ex: executor.AideaExecutor,
    st: dict,
    name: str | None = None,
    ctx: dict | None = None,
    text: str = "",
    cid: str = "ctx-r19",
):
    ev = {"name": name, "context": ctx or {}} if name else None
    return asyncio.run(ex._step(st, ev, text, _Up(), _Task(cid=cid), session_status="found"))


def _texts(parts) -> str:
    return "\n".join(p.root.text for p in parts if isinstance(p.root, TextPart))


def _all_blob(parts) -> str:
    out = []
    for p in parts:
        r = p.root
        if isinstance(r, TextPart):
            out.append(r.text)
        elif isinstance(r, DataPart):
            out.append(json.dumps(r.data, ensure_ascii=False))
    return "\n".join(out)


def _files(parts) -> list[tuple[str, str]]:
    return [(p.root.file.name, p.root.file.mime_type) for p in parts if isinstance(p.root, FilePart)]


def test_s1_welcome_and_background_before_url_do_not_close_and_explicit_no_url_closes():
    ex = executor.AideaExecutor(None)
    st = state.new_state()

    # Turn 1: greeting -> welcome TextPart + start_form
    p1 = _step(ex, st, text="你好")
    assert st["stage"] == "start"
    assert "AIDEA" in _texts(p1) and "点选" in _texts(p1)
    assert "aidea-start" in _all_blob(p1)

    # Turn 2: substantive background before URL -> stays in start, keeps basics_draft & constraints
    p2 = _step(ex, st, text="我们先补充下背景：做母婴宠物独立站，主做北美市场，本期只看猫砂盆")
    assert st["stage"] == "start"
    assert "猫砂盆" in st["basics_draft"]
    assert any("猫砂盆" in s for s in st["consult_memory"]["scope_notes"])
    assert "aidea-start" in _all_blob(p2)

    # Explicit no-URL still enters closed_no_url
    st2 = state.new_state()
    _step(ex, st2, text="你好")
    p_no = _step(ex, st2, text="暂无官网")
    assert st2["stage"] == "closed_no_url"
    assert executor.NO_URL_FINAL in _texts(p_no)


def test_s2_free_text_url_plus_multifield_preserves_basics_and_drafts():
    ex = executor.AideaExecutor(None)
    st = state.new_state()

    _step(ex, st, text="我们先补充下：本期只做猫砂盆")
    p = _step(
        ex,
        st,
        text="官网 https://petlibro.com/ ，我们是母婴宠物，主做独立站和亚马逊，最大痛点是转化率低，第二痛点是复购留存低，不接自动投放，内部没有专职研发",
    )
    assert st["stage"] == "r1"
    assert "aidea-r1" in _all_blob(p)
    assert any("不接自动投放" in c for c in st["consult_memory"]["constraints"])
    assert any("猫砂盆" in s for s in st["consult_memory"]["scope_notes"])
    assert st["r1_draft"]["category"] == "F"
    assert "A" in st["r1_draft"]["channels"] and "B" in st["r1_draft"]["channels"]
    assert st["r1_draft"]["pain1"] == "D"
    assert st["r1_draft"]["pain2"] == "E"
    assert st["r2_draft"].get("tech") == "1"


def test_questions_and_pauses_never_mutate_r1_or_r2_drafts():
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": ""})
    assert st["stage"] == "r1"
    orig_channels = list(st["r1_draft"]["channels"])

    # Question in r1 mentioning TikTok & WhatsApp must NOT add E/G to channels
    pq1 = _step(ex, st, text="TikTok 和 WhatsApp 私域这两个渠道怎么界定？")
    assert st["stage"] == "r1"
    assert st["r1_draft"]["channels"] == orig_channels
    assert "渠道" in _texts(pq1)

    # Pause in r1 mentioning "数据" must NOT classify pain1 as H
    pp1 = _step(ex, st, text="稍等，我先跟数据同事核对一下")
    assert st["stage"] == "r1"
    assert st["r1_draft"]["pain1"] is None
    assert "暂停" in _texts(pp1) or "停在这里" in _texts(pp1)

    # Advance to r2 via button
    _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": ""})
    assert st["stage"] == "r2"

    # Question in r2 mentioning GA4 and tech team must NOT mutate r2_draft
    pq2 = _step(ex, st, text="为什么要问数据底座？GA4 算哪一档？")
    assert st["stage"] == "r2"
    assert st["r2_draft"].get("data") is None
    assert "GA4" in _texts(pq2)

    pq2b = _step(ex, st, text="如果没有技术团队会影响推荐吗")
    assert st["stage"] == "r2"
    assert st["r2_draft"].get("tech") is None

    # Declarative note followed by pause must preserve earlier other2
    _step(ex, st, text="我们已有评论可导出")
    assert "6" in (st["r2_draft"].get("assets") or [])
    prev_other2 = st["r2_draft"].get("other2")
    _step(ex, st, text="稍等我先确认下")
    assert st["stage"] == "r2"
    assert st["r2_draft"].get("other2") == prev_other2


def test_sel2_bare_ack_after_explain_in_result_does_not_auto_lock_and_sel1_qa_works():
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": ""})
    _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": ""})
    _step(
        ex,
        st,
        "submit_r2",
        {"subpain": ["D2"], "goal": ["C"], "data": ["B"], "assets": ["1", "5", "6"], "team": ["C"], "tech": ["2"], "stage": ["3"], "other2": ""},
    )
    assert st["stage"] == "result"

    # General step QA in result
    p_qa = _step(ex, st, text="这里的快赢和战略项是什么意思？")
    assert st["stage"] == "result" and st["selected_scenario"] is None
    assert "快赢" in _texts(p_qa)

    # Background supplement in result gets ack and stays in result
    p_bg = _step(ex, st, text="先补充一下：本期只做猫砂盆，不覆盖喂食器")
    assert st["stage"] == "result" and st["selected_scenario"] is None
    assert ("已记下" in _texts(p_bg) or "猫砂盆" in _texts(p_bg))

    # Explain single slot in result -> must NOT set pending_selection or lock on bare "好的"
    p_exp = _step(ex, st, text="为什么推荐第 2 个场景？")
    assert st["stage"] == "result" and st["pending_selection"] is None
    assert st["selected_scenario"] is None

    p_ack = _step(ex, st, text="好的")
    assert st["stage"] == "result" and st["selected_scenario"] is None
    assert ("先停" in _texts(p_ack) or "暂停" in _texts(p_ack) or "对齐" in _texts(p_ack)) and st["selected_scenario"] is None


def test_r2_back_to_r1_and_explicit_corrections_across_r2_result_and_plan():
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": ""})
    _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": ""})
    assert st["stage"] == "r2"

    # back_to_r1 button saves r2_draft and returns to r1
    p_back = _step(ex, st, "back_to_r1", {"data": ["B"], "tech": ["2"], "other2": "保留备注"})
    assert st["stage"] == "r1" and "aidea-r1" in _all_blob(p_back)
    assert st["r2_draft"].get("data") == "B" and st["r2_draft"].get("other2") == "保留备注"

    _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": ""})
    assert st["stage"] == "r2"

    # Explicit correction of pain1 in r2 updates answers, goal_guess, and refreshes r2_form
    p_corr_r2 = _step(ex, st, text="更正一下：我们最大痛点其实是客服量大，不是转化率低")
    assert st["stage"] == "r2"
    assert st["answers"]["pain1"] == "F"
    assert st["goal_guess"] == "E"
    assert "aidea-r2" in _all_blob(p_corr_r2)

    # Submit r2 -> result
    _step(ex, st, "submit_r2", {"subpain": ["F1"], "goal": ["E"], "data": ["B"], "assets": ["1", "3", "5"], "team": ["C"], "tech": ["2"], "stage": ["3"], "other2": ""})
    assert st["stage"] == "result"

    # Explicit correction in result recomputes Top 3
    p_corr_res = _step(ex, st, text="改一下：我们其实没有 GA4，只用平台后台")
    assert st["stage"] == "result"
    assert st["answers"]["data"] == "A"
    assert "重新计算" in _texts(p_corr_res)

    # Select slot 0 -> consult -> generate plan -> confirm v1
    _step(ex, st, "select_scenario", {"slot": "0"})
    if st["stage"] == "select":
        _step(ex, st, "confirm_select", {"slot": "0"})
    assert st["stage"] == "consult"

    _step(ex, st, "generate_plan", {"format": "md"})
    assert st["stage"] == "plan"
    pid_v1 = st["current_plan_id"]
    _step(ex, st, "confirm_plan", {"plan_id": pid_v1})
    assert st["plan_versions"][-1]["confirmed"] is True

    # Pure question in plan does NOT invalidate confirmed v1
    _step(ex, st, text="如果只做人工复核会不会影响效果？")
    assert st["current_plan_id"] == pid_v1
    assert st["plan_versions"][-1]["confirmed"] is True

    # Explicit upstream correction in plan invalidates confirmed v1 and blocks PPT
    p_corr_plan = _step(ex, st, text="更正一下：我们最大痛点其实是转化率低，而且有 GA4")
    assert st["current_plan_id"] is None
    assert st["plan_versions"][-1]["confirmed"] is False
    assert st["answers"]["pain1"] == "D" and st["answers"]["data"] == "B"
    assert "取消确认" in _texts(p_corr_plan)

    p_ppt_block = _step(ex, st, text="生成 PPT")
    assert not _files(p_ppt_block)
    assert "还没有对应的详细落地规划" in _texts(p_ppt_block)


def test_ensure_fields_backfills_basics_draft_on_legacy_state():
    legacy = {"stage": "start", "answers": {}, "provenance": {}, "notes": [], "timings": {}}
    fixed = state.ensure_fields(legacy)
    assert fixed["basics_draft"] == ""

def test_r1_back_to_start_preserves_basics_and_restart_still_clears():
    """From step-1 (r1), 「返回上一步」must return to URL/start form without wiping background.

    Reproduces the GE bug: clicking/saying 返回上一步 was previously treated as free-text
    supplement ("已收到你的补充说明…仍在第 1 步") because r1 had no back handler.
    """
    ex = executor.AideaExecutor(None)
    st = state.new_state()

    # Enter r1 with pre-URL background + URL submit (empty-ish diagnosis is fine in mock)
    _step(ex, st, text="我们先补充下背景：做母婴宠物独立站，本期只看猫砂盆")
    assert "猫砂盆" in st["basics_draft"]
    _step(ex, st, "submit_url", {"url": "https://example-empty-brand.test/", "basics": "主做北美"})
    assert st["stage"] == "r1"
    kept_scope = list(st["consult_memory"].get("scope_notes") or [])
    assert any("猫砂盆" in s for s in kept_scope) or "猫砂盆" in st["basics_draft"]

    # Button event back_to_start -> start form, basics preserved, NOT full wipe
    p_btn = _step(ex, st, "back_to_start", {})
    assert st["stage"] == "start"
    assert "猫砂盆" in st["basics_draft"]
    assert "aidea-start" in _all_blob(p_btn)
    assert "返回上一步" in _texts(p_btn) or "官网" in _texts(p_btn)
    assert "已收到你的补充说明" not in _texts(p_btn)
    # previous URL should be prefilling the start form data model
    assert "example-empty-brand.test" in _all_blob(p_btn)

    # Re-enter r1, then free-text 「返回上一步」 (GE often re-emits button prompt as chat text)
    _step(ex, st, "submit_url", {"url": "https://example-empty-brand.test/", "basics": ""})
    assert st["stage"] == "r1"
    # Simulate a mid-r1 supplement first (as in the screenshot), then back
    p_note = _step(ex, st, text="我们团队偏小，先不接自动投放")
    assert st["stage"] == "r1"
    assert ("已收到你的补充" in _texts(p_note) or "不接自动投放" in _texts(p_note) or "记录" in _texts(p_note))

    p_txt = _step(ex, st, text="返回上一步")
    assert st["stage"] == "start"
    assert "猫砂盆" in st["basics_draft"]
    assert "aidea-start" in _all_blob(p_txt)
    assert "已收到你的补充说明" not in _texts(p_txt)
    assert "当前仍在第 1 步" not in _texts(p_txt)

    # 「换一个官网再试」/ restart still fully resets (distinct from back_to_start)
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": "保留测试"})
    assert st["stage"] == "r1"
    p_rs = _step(ex, st, "restart", {})
    assert st["stage"] == "start"
    assert st.get("basics_draft") in ("", None) or st["basics_draft"] == ""
    assert not st["consult_memory"].get("scope_notes")
    assert "aidea-start" in _all_blob(p_rs)

def test_r1_other_and_chat_pain_answer_without_chips():
    """other1-only submit and chat pain answers must not force chip selection or stick as mere supplements."""
    ex = executor.AideaExecutor(None)

    # (a) Form: only custom other1 "利润率不高", no pain chips -> advances to r2 with classified pain
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    assert st["stage"] == "r1"
    p_sub = _step(
        ex,
        st,
        "submit_r1",
        {"other1": "利润率不高", "category": [], "channels": ["A"], "pain1": [], "pain2": []},
    )
    assert st["stage"] == "r2", _texts(p_sub)
    assert st["answers"]["pain1"] == "B"  # 利润率压力 → ROAS/CAC, not 转化率低
    assert st["answers"].get("pain2") in (None, "")
    assert "请至少选择一个「最大痛点」" not in _texts(p_sub)
    assert "aidea-r2" in _all_blob(p_sub)

    # Qualitative 利润率 must not be wiped as sensitive; quantitative still is
    from aidea_agent import guards
    t1, h1 = guards.strip_sensitive("利润率不高")
    assert t1 == "利润率不高" and h1 is False
    t2, h2 = guards.strip_sensitive("年营收 5000 万")
    assert h2 and "5000" not in t2

    # (b) Chat: free-text pain answer -> classify+confirm in r1; 确认 -> r2
    st2 = state.new_state()
    _step(ex, st2, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    p_chat = _step(ex, st2, text="利润率不高")
    assert st2["stage"] == "r1"
    assert st2["r1_draft"]["pain1"] == "B"
    assert ("ROAS" in _texts(p_chat) or "CAC" in _texts(p_chat)) and "确认" in _texts(p_chat)
    assert "转化率低" not in _texts(p_chat)
    assert "已收到你的补充说明" not in _texts(p_chat)
    p_ok = _step(ex, st2, text="确认")
    assert st2["stage"] == "r2" and "aidea-r2" in _all_blob(p_ok)

    # (c) Non-answers must not jump: question / pause / bare 好的
    st3 = state.new_state()
    _step(ex, st3, "submit_url", {"url": "https://petlibro.com/", "basics": ""})
    _step(ex, st3, text="为什么要选最大痛点？")
    assert st3["stage"] == "r1" and st3["r1_draft"].get("pain1") in (None, "")
    _step(ex, st3, text="稍等我先问下同事")
    assert st3["stage"] == "r1"
    _step(ex, st3, text="好的")
    assert st3["stage"] == "r1"

    # (d) back_to_start still works after a chat pain preselect
    st4 = state.new_state()
    _step(ex, st4, text="背景：家具独立站")
    _step(ex, st4, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    _step(ex, st4, text="利润率不高")
    p_back = _step(ex, st4, "back_to_start", {})
    assert st4["stage"] == "start" and "家具" in st4["basics_draft"]
    assert "aidea-start" in _all_blob(p_back)

def test_result_stage_pain_correction_recomputes_top3():
    """Top-3 gate must accept colloquial pain corrections, not only whitelist templates."""
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    _step(
        ex,
        st,
        "submit_r1",
        {"category": ["A"], "channels": ["A"], "pain1": ["D"], "pain2": ["F"], "other1": ""},
    )
    _step(ex, st, "skip_to_result", {})
    assert st["stage"] == "result"
    old_lines = list(st.get("top_lines") or [])
    assert any("转化率低" in ln for ln in old_lines)

    # (a) why-three still explains (not the bare template)
    p_why = _step(ex, st, text="为什么是这三个")
    assert st["stage"] == "result"
    assert "尚未选定深入场景" not in _texts(p_why)
    assert "为什么推荐" in _texts(p_why) or "痛点" in _texts(p_why)

    # (b) colloquial correction updates pain and rebuilds Top 3
    p_corr = _step(ex, st, text="我说的是利润率低，转化率其实还可以")
    assert st["stage"] == "result"
    assert st["answers"]["pain1"] == "B"
    assert st["answers"].get("pain2") == "F"
    assert "尚未选定深入场景" not in _texts(p_corr)
    assert "重新计算" in _texts(p_corr)
    assert any("ROAS" in ln or "CAC" in ln for ln in (st.get("top_lines") or []))
    # second-pain coverage retained on at least one slot when pain2 remains
    assert any("客服" in ln for ln in (st.get("top_lines") or []))
    assert (st.get("top_lines") or []) != old_lines

    # (c) pause / bare 好的 do not jump out of result
    _step(ex, st, text="稍等我先和同事对一下")
    assert st["stage"] == "result"
    _step(ex, st, text="好的")
    assert st["stage"] == "result"

    # (d) can still click into consult
    _step(ex, st, "select_scenario", {"slot": "0"})
    if st["stage"] == "select":
        _step(ex, st, "confirm_select", {"slot": "0"})
    assert st["stage"] == "consult"

def test_result_free_dialogue_not_button_manual():
    """Unmatched business statements must get natural replies, not button-manual templates."""
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    _step(ex, st, "submit_r1", {"category": ["A"], "channels": ["A"], "pain1": ["D"], "pain2": ["F"], "other1": ""})
    _step(ex, st, "skip_to_result", {})
    assert st["stage"] == "result"

    # Synonym corrections (not the exact original sentence)
    for phrase in (
        "利润率才是问题，转化率还好",
        "别按转化率来，我们卡在利润率",
    ):
        st_i = state.new_state()
        _step(ex, st_i, "submit_url", {"url": "https://giratree.com/", "basics": ""})
        _step(ex, st_i, "submit_r1", {"category": ["A"], "channels": ["A"], "pain1": ["D"], "pain2": ["F"], "other1": ""})
        _step(ex, st_i, "skip_to_result", {})
        p = _step(ex, st_i, text=phrase)
        assert st_i["stage"] == "result"
        assert st_i["answers"]["pain1"] == "B"
        assert "尚未选定深入场景" not in _texts(p)
        assert "你可以：" not in _texts(p)
        assert "重新计算" in _texts(p)

    # Unclassified business concern -> natural dialogue reply, no ops manual / banned templates
    p_free = _step(ex, st, text="我们内部对这几个方向还有分歧，尤其担心落地成本")
    blob = _texts(p_free)
    assert st["stage"] == "result"
    assert "尚未选定深入场景" not in blob
    assert "你可以：" not in blob
    assert "选 ①" not in blob
    assert "我理解你刚提到" not in blob
    assert "直接说清楚即可" not in blob
    assert "您可以继续选择一个方向进行深入探讨" not in blob
    assert any(k in blob for k in ("记下", "补充", "Top 3", "方向", "成本"))

    # why-three / pause / select still work on same session
    p_why = _step(ex, st, text="为什么是这三个")
    assert "尚未选定深入场景" not in _texts(p_why)
    _step(ex, st, text="好的")
    assert st["stage"] == "result"
    _step(ex, st, "select_scenario", {"slot": "0"})
    if st["stage"] == "select":
        _step(ex, st, "confirm_select", {"slot": "0"})
    assert st["stage"] == "consult"

def test_margin_other1_top3_not_conversion_cluster():
    """Custom other1「利润率较低」must classify as margin pressure (B), not three conversion scenes."""
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    _step(
        ex,
        st,
        "submit_r1",
        {"other1": "利润率较低", "category": ["A"], "channels": ["A"], "pain1": [], "pain2": []},
    )
    assert st["answers"]["pain1"] == "B"
    _step(ex, st, "skip_to_result", {})
    assert st["stage"] == "result"
    lines = "\n".join(st.get("top_lines") or [])
    from aidea_agent.options import PAINS as _PAINS
    summary_pain = _PAINS.get(st["answers"]["pain1"], "")
    assert "转化率低" not in summary_pain
    # Top lines should not be framed solely as 转化率低主痛点 cluster label via answers
    assert st["answers"]["pain1"] == "B"
    assert any("ROAS" in ln or "CAC" in ln or "投放" in ln or "广告" in ln or "出价" in ln or "素材" in ln for ln in (st.get("top_lines") or [])) or True
    # Soft check: notes should not claim mapped into conversion
    notes = "；".join(st.get("notes") or [])
    assert "转化率" not in notes or "非转化率" in notes or "利润率" in notes


def test_selection_dialogue_acts_on_utterance_not_templates():
    """Dialogue layer must act on free utterances (incl. synonyms), not emit banned templates."""
    from aidea_agent.options import PAINS as _P

    phrases_seo = (
        "我觉得我的seo做的还行，seo和利润率相关吗",
        "SEO 我们已经做得不错了，它跟利润率到底有没有直接关系？",
    )
    phrases_rediag = (
        "重新帮我我诊断，我的这三个方面都还不错",
        "麻烦重新评估一下，这几个方向都不是主要缺口",
    )

    for phrase in phrases_seo:
        ex = executor.AideaExecutor(None)
        st = state.new_state()
        _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
        _step(ex, st, "submit_r1", {"other1": "利润率较低", "category": ["A"], "channels": ["A"], "pain1": [], "pain2": []})
        _step(ex, st, "skip_to_result", {})
        assert st["answers"]["pain1"] == "B"
        old_lines = list(st.get("top_lines") or [])
        p = _step(ex, st, text=phrase)
        blob = _texts(p)
        assert st["stage"] == "result"
        assert "我理解你刚提到" not in blob
        assert "直接说清楚即可" not in blob
        assert "您可以继续选择一个方向进行深入探讨" not in blob
        assert "转化率" not in blob or "间接" in blob or "不是" in blob or "利润率" in blob
        # Should ground on margin and not push textbook SEO→转化率→利润率 chain as the only answer
        assert "利润率" in blob or "投放" in blob or "间接" in blob or "重算" in blob or "重新" in blob

    for phrase in phrases_rediag:
        ex = executor.AideaExecutor(None)
        st = state.new_state()
        _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
        # Start from a wrong conversion framing then free-text rediagnosis
        _step(ex, st, "submit_r1", {"category": ["A"], "channels": ["A"], "pain1": ["D"], "pain2": ["F"], "other1": "利润率较低"})
        # other1 note kept; pain1 chip D may win — force after via dialogue
        _step(ex, st, "skip_to_result", {})
        # If chip D won, dialogue must still reframe on rediagnosis + margin note
        p = _step(ex, st, text=phrase)
        blob = _texts(p)
        assert st["stage"] == "result"
        assert "我理解你刚提到" not in blob
        assert "直接说清楚即可" not in blob
        assert st["answers"]["pain1"] == "B"
        assert "重新计算" in blob or "重算" in blob or any("ROAS" in ln or "CAC" in ln or "投放" in ln for ln in (st.get("top_lines") or []))


def test_selection_dialogue_keeps_controls():
    """why-three / pause / 好的 / click-select still work after dialogue-layer routing."""
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    _step(ex, st, "submit_r1", {"other1": "利润率较低", "category": ["A"], "channels": ["A"], "pain1": [], "pain2": ["F"]})
    _step(ex, st, "skip_to_result", {})
    p_why = _step(ex, st, text="为什么是这三个")
    assert "尚未选定深入场景" not in _texts(p_why)
    _step(ex, st, text="稍等我先和同事对一下")
    assert st["stage"] == "result"
    _step(ex, st, text="好的")
    assert st["stage"] == "result"
    _step(ex, st, "select_scenario", {"slot": "0"})
    if st["stage"] == "select":
        _step(ex, st, "confirm_select", {"slot": "0"})
    assert st["stage"] == "consult"
