"""Automated tests for the upgraded AIDEA scenario agent:
1. Free-text questions at start/r1/r2 answered without auto-submitting or force-advancing.
2. Mandatory Top-3 scenario selection gate (compare, explain, fuzzy confirm, switch, block premature plan/PPT).
3. Single-scenario remembered consult (constraints, facts, assumptions, non-template follow-up Q&A).
4. Versioned 13-section implementation plan (MD default, HTML only when requested, facts/assumptions/unknowns separated,
   no invented budget/timeline/KPI numbers).
5. Strict PPT gate (tightened '生成' trigger, bound strictly to confirmed current plan version via aidea-plan-v1 12-slide deck).
6. Pain2 rule regression + strict log redaction (zero free text, plan body, or full URLs).
7. Session isolation, pluggable persistence (memory/sqlite/file), TTL & plan-version expiry, restart non-empty guard,
   stale-button idempotency, and sanitized delivery/render error messages."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import os
import re
import zipfile

import pytest

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from a2a.types import DataPart, FilePart, TextPart  # noqa: E402

from aidea_agent import delivery, executor, guards, plan, ppt_client, state  # noqa: E402


class _Up:
    async def update_status(self, *a, **k):
        pass


class _Task:
    def __init__(self, cid="ctx-default", tid="task-1"):
        self.id = tid
        self.context_id = cid


def _step(ex, st, name=None, ctx=None, text="", session_status="found", cid="ctx-default"):
    ev = {"name": name, "context": ctx or {}} if name else None
    return asyncio.run(ex._step(st, ev, text, _Up(), _Task(cid=cid), session_status=session_status))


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


def _files(parts) -> list[tuple[str, str, bytes]]:
    out = []
    for p in parts:
        if isinstance(p.root, FilePart):
            f = p.root.file
            out.append((f.name, f.mime_type, base64.b64decode(f.bytes)))
    return out


def _reach_top3(cid="ctx-petlibro"):
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": "联系邮箱 secret@petlibro.com，做智能喂食器"}, cid=cid)
    _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": "详情页转化低"}, cid=cid)
    parts = _step(
        ex,
        st,
        "submit_r2",
        {"subpain": ["D2"], "goal": ["C"], "data": ["B"], "assets": ["1", "5", "6"], "team": ["C"], "tech": ["2"], "stage": ["3"], "other2": ""},
        cid=cid,
    )
    assert st["stage"] == "result"
    return ex, st, parts


# ---------- 1. Free-text questions at every form step do NOT auto-submit ----------
def test_free_text_questions_do_not_auto_advance_at_start_r1_r2():
    ex = executor.AideaExecutor(None)
    st = state.new_state()

    # Question at start: answered without closing session
    p0 = _step(ex, st, text="请问这个评估需要接入我们的后台数据吗？")
    assert st["stage"] == "start"
    assert "不需要接入" in _texts(p0) and "aidea-start" in _all_blob(p0)

    # Submit URL -> r1
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": ""})
    assert st["stage"] == "r1"

    # Question in r1 -> stays in r1, explains channels, does NOT force-classify or jump to r2
    p1 = _step(ex, st, text="为什么要填渠道？")
    assert st["stage"] == "r1"
    assert "渠道" in _texts(p1) and "aidea-r1" in _all_blob(p1)

    # Custom pain statement in r1 -> classifies & pre-selects, echoes for confirmation, still stays in r1
    p1_custom = _step(ex, st, text="我们主要是独立站转化率很低，而且不接广告平台自动投放")
    assert st["stage"] == "r1"
    assert st["r1_draft"]["pain1"] == "D"
    assert "转化率低" in _texts(p1_custom) and "确认" in _texts(p1_custom)
    assert any("不接广告平台自动投放" in c for c in st["consult_memory"]["constraints"])

    # Confirming in text advances to r2
    p_to_r2 = _step(ex, st, text="确认")
    assert st["stage"] == "r2" and "aidea-r2" in _all_blob(p_to_r2)

    # Question in r2 -> stays in r2, does NOT jump to Top 3
    p2_q = _step(ex, st, text="为什么要问数据底座？GA4 算哪一档？")
    assert st["stage"] == "r2"
    assert "数据底座" in _texts(p2_q) and "aidea-r2" in _all_blob(p2_q)

    # Declarative note in r2 -> recorded in draft/memory, stays in r2 until explicit advance/button
    p2_note = _step(ex, st, text="我们内部没有专职研发团队")
    assert st["stage"] == "r2"
    assert st["r2_draft"].get("tech") == "1" and ("尚未提交" in _texts(p2_note) or "未自动提交" in _texts(p2_note) or "第 2 步" in _texts(p2_note))


# ---------- 2. Selection gate, compare, explain, fuzzy confirm, switch ----------
def test_selection_gate_blocks_premature_plan_and_ppt_and_supports_compare_and_switch():
    ex, st, top_parts = _reach_top3()
    # Pain2 rule regression: Top 3 covers second pain E (复购留存低)
    assert st["pain2_rule"].startswith("replaced_slot3")
    assert "复购留存低" in _texts(top_parts)
    # Old preassembled deck must NOT exist in session state
    assert "deck" not in st

    # Premature plan or PPT before scenario selection -> blocked
    p_block_plan = _step(ex, st, text="给我出一份详细落地规划")
    assert st["stage"] == "result" and st["selected_scenario"] is None
    assert (("需要先选定" in _texts(p_block_plan)) or ("请先从 Top 3 中明确选择" in _texts(p_block_plan)) or ("选定并确认" in _texts(p_block_plan))) and not _files(p_block_plan)

    p_block_ppt = _step(ex, st, text="生成 PPT")
    assert st["stage"] == "result" and st["selected_scenario"] is None
    assert (("需要先选定" in _texts(p_block_ppt)) or ("请先从 Top 3 中明确选择" in _texts(p_block_ppt)) or ("选定并确认" in _texts(p_block_ppt))) and not _files(p_block_ppt)

    # Compare 1 and 3 -> gives directional comparison without scores/numbers, keeps unlocked
    p_cmp = _step(ex, st, text="先对比 1 和 3 有什么区别")
    assert st["stage"] == "result" and st["selected_scenario"] is None
    assert "候选场景方向对比" in _texts(p_cmp)
    assert not re.search(r"S\d{2}-\d|V×F", _texts(p_cmp))

    # Explain why these three -> stays unlocked
    p_exp = _step(ex, st, text="为什么推荐这三个场景？")
    assert st["stage"] == "result" and st["selected_scenario"] is None
    assert "为什么推荐这三个场景" in _texts(p_exp)

    # Fuzzy selection ("评论" 2-char match) -> enters 'select' confirmation stage first
    p_fuzzy = _step(ex, st, text="看看评论")
    assert st["stage"] == "select" and st["pending_selection"]["slot_index"] == 0
    assert st["selected_scenario"] is None and "确认" in _texts(p_fuzzy)

    # Confirm selection -> locks scenario 0 (S09-1 商品评论挖掘) and enters 'consult'
    p_conf = _step(ex, st, text="确认")
    assert st["stage"] == "consult"
    assert st["selected_scenario"]["id"] == "S09-1"

    # Generate v1 plan for S09-1, then switch to scenario 2 (S04-3) -> old plan must NOT remain current!
    _step(ex, st, text="先出一份详细落地规划")
    assert st["stage"] == "plan" and st["current_plan_id"] == "S09-1-v1"
    _step(ex, st, "confirm_plan", {"plan_id": "S09-1-v1"})
    assert st["plan_versions"][0]["confirmed"] is True

    # Switch scenario in text -> enters consult for new scenario and clears current_plan_id
    p_sw = _step(ex, st, text="换成第二个场景")
    assert st["stage"] == "consult"
    assert st["selected_scenario"]["id"] == "S04-3"
    assert st["current_plan_id"] is None

    # Asking to generate PPT immediately after switching (without a plan for S04-3) MUST clarify, never use S09-1's plan!
    p_ppt_after_switch = _step(ex, st, text="生成 PPT")
    assert not _files(p_ppt_after_switch)
    assert "还没有对应的详细落地规划" in _texts(p_ppt_after_switch)


def test_l1_scenario_selection_requires_confirmation():
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, text="https://plainbox-home.example")
    _step(ex, st, "submit_r1", {"category": [], "channels": ["A"], "pain1": ["H"], "pain2": [], "other1": ""})
    _step(ex, st, "skip_to_result", {})
    assert all(s["level"] == "L1" for s in st["slots"])

    # Clicking select_scenario on an L1 slot enters 'select' stage with sub-options
    p_sel = _step(ex, st, "select_scenario", {"slot": "0"})
    assert st["stage"] == "select" and st["selected_scenario"] is None
    sub_id = st["slots"][0]["options"][0]["id"]
    p_ok = _step(ex, st, "confirm_select", {"slot": "0", "l2_id": [sub_id]})
    assert st["stage"] == "consult" and st["selected_scenario"]["id"] == sub_id
    assert "进入单场景咨询阶段" in _texts(p_ok)


# ---------- 3 & 4 & 5. Consult memory, tightened '生成', 13-section MD/HTML plan, confirmed-plan PPT ----------
def test_consult_memory_tightened_trigger_plan_sections_and_confirmed_ppt():
    cid = "ctx-full-upgrade"
    ex, st, _ = _reach_top3(cid=cid)
    _step(ex, st, text="就做评论挖掘", cid=cid)
    assert st["stage"] == "consult" and st["selected_scenario"]["id"] == "S09-1"

    # Multi-turn consult: constraints + incidental '生成' must NOT trigger PPT + non-template follow-ups
    p_c1 = _step(ex, st, text="我们不接广告平台自动投放，而且先只做自动喂食器这一条产品线", cid=cid)
    assert st["stage"] == "consult" and not _files(p_c1)
    assert "不接广告平台自动投放" in _texts(p_c1)

    p_c2 = _step(ex, st, text="请帮我生成假设列表看看", cid=cid)
    assert st["stage"] == "consult" and not _files(p_c2)  # incidental "生成" did NOT render PPT!
    assert "工作假设清单" in _texts(p_c2)

    p_c3 = _step(ex, st, text="数据对接和审核流程建议怎么跑？", cid=cid)
    assert st["stage"] == "consult" and _texts(p_c3) != _texts(p_c2)

    # Asking for PPT in consult when no plan exists -> clarifies first
    p_no_plan_ppt = _step(ex, st, text="生成 PPT", cid=cid)
    assert st["stage"] == "consult" and not _files(p_no_plan_ppt)
    assert "还没有对应的详细落地规划" in _texts(p_no_plan_ppt)

    # Request detailed plan -> Markdown by default (no HTML unless requested), all 13 sections present
    p_v1 = _step(ex, st, text="给我出一份详细落地规划", cid=cid)
    assert st["stage"] == "plan" and st["current_plan_id"] == "S09-1-v1"
    files_v1 = _files(p_v1)
    assert len(files_v1) == 1
    fname_v1, mime_v1, raw_md_v1 = files_v1[0]
    assert fname_v1.endswith("_S09-1_plan_v1.md") and mime_v1 == delivery.MD_MIME
    md_v1 = raw_md_v1.decode("utf-8")

    for heading in plan.REQUIRED_SECTION_TITLES:
        assert f"## {heading}" in md_v1, f"missing section: {heading}"
    # Facts, assumptions, unknowns explicitly separated
    assert "### 3.1 已确认事实（Facts）" in md_v1
    assert "### 3.2 工作假设（Assumptions）" in md_v1
    assert "### 3.3 未知项与待核实信息（Unknowns）" in md_v1
    # Remembered constraints reflected in plan
    assert "不接广告平台自动投放" in md_v1 and "先只做自动喂食器" in md_v1
    # Placeholders for timeline, budget, KPI targets — zero invented percentages or week durations
    assert "排期与工期：待确认" in md_v1
    assert "预算与资源投入：待确认" in md_v1
    assert "具体 KPI 目标值：待确认" in md_v1
    assert "%" not in md_v1 and not re.search(r"\d+\s*周|\d+\s*万", md_v1)

    # Unconfirmed v1 -> asking to generate PPT clarifies first!
    p_unconf_ppt = _step(ex, st, text="把这份规划做成 PPT", cid=cid)
    assert not _files(p_unconf_ppt) and "尚未确认" in _texts(p_unconf_ppt)

    # Request HTML export explicitly -> delivers HTML without inventing content
    p_html = _step(ex, st, text="导出 HTML 版", cid=cid)
    files_html = _files(p_html)
    assert len(files_html) == 1 and files_html[0][0].endswith("_v1.html") and files_html[0][1] == delivery.HTML_MIME
    html_txt = files_html[0][2].decode("utf-8")
    assert "<!DOCTYPE html>" in html_txt and "13. 待确认事项" in html_txt and "不接广告平台自动投放" in html_txt

    # Revise plan in conversation -> creates v2 (unconfirmed), includes new constraint
    p_v2 = _step(ex, st, text="再加一条限制：必须由品牌负责人终审签字后才能改详情页", cid=cid)
    assert st["current_plan_id"] == "S09-1-v2"
    files_v2 = _files(p_v2)
    assert len(files_v2) == 1 and files_v2[0][0].endswith("_v2.md")
    md_v2 = files_v2[0][2].decode("utf-8")
    assert "必须由品牌负责人终审签字" in md_v2
    assert st["plan_versions"][-1]["confirmed"] is False

    # Stale v1 confirm button must NOT confirm v2
    p_stale_btn = _step(ex, st, "confirm_plan", {"plan_id": "S09-1-v1"}, cid=cid)
    assert "旧版" in _texts(p_stale_btn) and st["plan_versions"][-1]["confirmed"] is False

    # Confirm v2 -> inspect assumptions in plan stage (must NOT create v3 or unconfirm v2) -> render 12-slide PPTX from v2!
    p_conf_v2 = _step(ex, st, text="确认 v2", cid=cid)
    assert st["plan_versions"][-1]["confirmed"] is True and "已确认" in _texts(p_conf_v2)

    p_plan_assump = _step(ex, st, text="请帮我生成假设列表看看", cid=cid)
    assert st["stage"] == "plan" and st["current_plan_id"] == "S09-1-v2"
    assert len(st["plan_versions"]) == 2 and st["plan_versions"][-1]["confirmed"] is True
    assert not _files(p_plan_assump) and "工作假设清单" in _texts(p_plan_assump)
    assert not any("列表看看" in a for a in st["consult_memory"]["assumptions"])

    p_ppt = _step(ex, st, text="把这份已确认规划做成 PPT", cid=cid)
    assert st["stage"] == "done"
    ppt_files = _files(p_ppt)
    assert len(ppt_files) == 1
    ppt_name, ppt_mime, ppt_bytes = ppt_files[0]
    assert ppt_name.endswith("_S09-1_plan_v2.pptx") and ppt_mime == ppt_client.PPTX_MIME
    with zipfile.ZipFile(io.BytesIO(ppt_bytes)) as zf:
        slide_names = [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        assert len(slide_names) >= 12  # >=12-slide adaptive plan deck, NOT the old 10-page short deck!
        core_xml = zf.read("docProps/core.xml").decode("utf-8") if "docProps/core.xml" in zf.namelist() else ""
        assert "aidea-plan-v1" in core_xml and "aidea-10p-v1" not in core_xml
        xml_all = "".join(zf.read(n).decode("utf-8") for n in slide_names)
        assert "v2" in xml_all
        assert "不接广告平台自动投放" in xml_all
        assert "必须由品牌负责人终审签字" in xml_all
        assert "待确认" in xml_all


def test_plan_stage_assumptions_list_does_not_bump_version_and_html_phrases_work():
    """Regression: first-time '请帮我生成假设列表看看' in plan stage must stay a consult-style assumptions reply
    (no v3 plan file, no PPT, no current_plan_id change), and both '导出 HTML' and '请再给一份 HTML 版规划' export HTML."""
    cid = "ctx-plan-assump-html"
    ex, st, _ = _reach_top3(cid=cid)
    _step(ex, st, "select_scenario", {"slot": "0"}, cid=cid)
    _step(ex, st, "generate_plan", {"format": "md"}, cid=cid)
    _step(ex, st, text="再加一条限制：不接广告平台自动投放", cid=cid)
    assert st["stage"] == "plan" and st["current_plan_id"] == "S09-1-v2" and len(st["plan_versions"]) == 2

    # First-ever call to "请帮我生成假设列表看看" happens in plan stage: must NOT create v3 or emit files
    p_assump = _step(ex, st, text="请帮我生成假设列表看看", cid=cid)
    assert st["stage"] == "plan"
    assert st["current_plan_id"] == "S09-1-v2" and len(st["plan_versions"]) == 2
    assert not _files(p_assump)
    assert "工作假设清单" in _texts(p_assump)
    assert not any("列表看看" in a for a in st["consult_memory"]["assumptions"])

    # Both "导出 HTML" and "请再给一份 HTML 版规划" export HTML for current v2 without creating v3
    p_h1 = _step(ex, st, text="导出 HTML", cid=cid)
    f_h1 = _files(p_h1)
    assert len(f_h1) == 1 and f_h1[0][0].endswith("_S09-1_plan_v2.html") and f_h1[0][1] == delivery.HTML_MIME
    assert st["current_plan_id"] == "S09-1-v2" and len(st["plan_versions"]) == 2

    _step(ex, st, text="确认 v2", cid=cid)
    assert st["plan_versions"][-1]["confirmed"] is True

    p_h2 = _step(ex, st, text="请再给一份 HTML 版规划", cid=cid)
    f_h2 = _files(p_h2)
    assert len(f_h2) == 1 and f_h2[0][0].endswith("_S09-1_plan_v2.html") and f_h2[0][1] == delivery.HTML_MIME
    assert st["current_plan_id"] == "S09-1-v2" and len(st["plan_versions"]) == 2 and st["plan_versions"][-1]["confirmed"] is True


# ---------- 6. Log redaction & Stale-button idempotency ----------
def test_logs_never_leak_free_text_plan_body_or_full_urls_and_stale_buttons_idempotent(caplog):
    cid = "ctx-log-audit"
    with caplog.at_level(logging.INFO):
        ex, st, _ = _reach_top3(cid=cid)
        _step(ex, st, "select_scenario", {"slot": "0"}, cid=cid)
        # Stale buttons in consult stage must not corrupt state
        p_stale1 = _step(ex, st, "submit_r1", {"pain1": ["A"]}, cid=cid)
        p_stale2 = _step(ex, st, "generate_ppt", {}, cid=cid)
        assert st["stage"] == "consult" and st["selected_scenario"]["id"] == "S09-1"
        assert "已经提交过了" in _texts(p_stale1) and "已经提交过了" in _texts(p_stale2)

        _step(ex, st, text="内部绝密代号 PROJECT_OMEGA_SECRET，不接自动投放", cid=cid)
        _step(ex, st, "generate_plan", {"format": "md"}, cid=cid)
        _step(ex, st, "confirm_plan", {"plan_id": "S09-1-v1"}, cid=cid)

    aidea_logs = "\n".join(r.getMessage() for r in caplog.records if "AIDEA_" in r.getMessage())
    assert "AIDEA_ANSWERS" in aidea_logs and "AIDEA_SELECT" in aidea_logs and "AIDEA_PLAN" in aidea_logs and "AIDEA_STALE" in aidea_logs
    for forbidden in ("secret@petlibro.com", "智能喂食器", "详情页转化低", "PROJECT_OMEGA_SECRET", "不接自动投放", "https://", "## 1. 目标"):
        assert forbidden not in aidea_logs, f"leaked in logs: {forbidden}"


# ---------- 7. Session isolation, pluggable persistence, TTL/expiry, restart safety & delivery errors ----------
def test_session_isolation_pluggable_persistence_ttl_and_restart_guard(tmp_path, monkeypatch):
    db_file = tmp_path / "sessions.sqlite3"
    backend = state.SqliteStateBackend(str(db_file))
    state.set_backend(backend)
    try:
        ex = executor.AideaExecutor(None)
        # Parallel isolated sessions A and B
        _, st_a, _ = _reach_top3(cid="ctx-A")
        _step(ex, st_a, "select_scenario", {"slot": "0"}, cid="ctx-A")
        _step(ex, st_a, text="会话A专属约束：只做猫砂盆", cid="ctx-A")
        _step(ex, st_a, "generate_plan", {"format": "md"}, cid="ctx-A")
        state.put("ctx-A", st_a, now=1000.0)

        _, st_b, _ = _reach_top3(cid="ctx-B")
        _step(ex, st_b, "select_scenario", {"slot": "2"}, cid="ctx-B")
        state.put("ctx-B", st_b, now=1000.0)

        # Simulate process restart by instantiating a brand new SqliteStateBackend on the same file
        restarted_backend = state.SqliteStateBackend(str(db_file))
        state.set_backend(restarted_backend)
        loaded_a, status_a = state.get_with_meta("ctx-A", now=1050.0)
        loaded_b, status_b = state.get_with_meta("ctx-B", now=1050.0)
        assert status_a == status_b == "found"
        assert loaded_a["selected_scenario"]["id"] == "S09-1"
        assert loaded_b["selected_scenario"]["id"] != loaded_a["selected_scenario"]["id"]
        assert any("只做猫砂盆" in c for c in loaded_a["consult_memory"]["constraints"])
        assert not loaded_b["consult_memory"]["constraints"]

        # Plan-version expiry: advance clock past plan expires_at, while keeping session alive
        loaded_a["plan_versions"][0]["expires_at"] = 1100.0
        state.put("ctx-A", loaded_a, now=1060.0)
        after_plan_exp, _ = state.get_with_meta("ctx-A", now=1200.0)
        cur_p, p_status = state.get_current_plan(after_plan_exp, now=1200.0)
        assert p_status == "expired" and cur_p["expired"] is True and cur_p["confirmed"] is False

        # Session TTL expiry -> status becomes 'expired', and executor refuses to continue with empty state
        monkeypatch.setenv("AIDEA_SESSION_TTL_SECONDS", "60")
        expired_st, exp_status = state.get_with_meta("ctx-A", now=2000.0)
        assert exp_status == "expired" and expired_st["stage"] == "start"
        p_exp = _step(ex, expired_st, text="继续修改规划", session_status=exp_status, cid="ctx-A")
        assert "会话已过期或服务已重启" in _texts(p_exp) and "aidea-start" in _all_blob(p_exp)

        # In-memory restart with missing session + mid-flow request/button -> refuses empty state!
        state.set_backend(state.MemoryStateBackend())
        missing_st, miss_status = state.get_with_meta("ctx-lost-on-restart")
        assert miss_status == "missing"
        p_lost_btn = _step(ex, missing_st, "generate_plan", {"format": "md"}, session_status=miss_status)
        assert "会话已过期或服务已重启" in _texts(p_lost_btn)
        p_lost_txt = _step(ex, state.new_state(), text="把这份规划做成 PPT", session_status="missing")
        assert "会话已过期或服务已重启" in _texts(p_lost_txt)
    finally:
        state.set_backend(None)


def test_file_delivery_and_render_errors_are_clear_and_do_not_leak_secrets(monkeypatch):
    # Signed URL mode without private bucket -> clean Chinese error, no secret/env trace
    monkeypatch.setenv("AIDEA_FILE_DELIVERY", "signed_url")
    monkeypatch.delenv("AIDEA_GCS_BUCKET", raising=False)
    with pytest.raises(delivery.DeliveryError) as exc_info:
        asyncio.run(delivery.signed_url(b"hello", "../unsafe/secret_plan.md", minutes=30, mime_type=delivery.MD_MIME))
    assert "私有存储桶" in exc_info.value.user_message
    assert delivery.safe_filename("../unsafe/secret_plan.md") == "secret_plan.md"

    # Renderer HTTP failure -> clean PptRenderError without leaking internal service URL or token
    monkeypatch.setenv("AIDEA_FILE_DELIVERY", "inline")
    monkeypatch.setenv("PPT_RENDER_MODE", "http")
    monkeypatch.setenv("PPT_SERVICE_URL", "http://127.0.0.1:19999")
    with pytest.raises(ppt_client.PptRenderError) as r_err:
        asyncio.run(ppt_client.render({"meta": {"template": "aidea-plan-v1"}}))
    assert "19999" not in r_err.value.user_message and "已确认的规划版本仍已保留" in r_err.value.user_message


def test_asgi_jsonrpc_a2ui_full_upgrade_e2e(monkeypatch):
    import httpx
    import main as agent_main

    monkeypatch.setenv("AIDEA_LLM_MODE", "mock")
    monkeypatch.setenv("AIDEA_FILE_DELIVERY", "inline")
    monkeypatch.delenv("PPT_SERVICE_URL", raising=False)
    monkeypatch.delenv("PPT_RENDER_MODE", raising=False)

    app = agent_main.build_app()
    ext_uri = "https://a2ui.org/a2a-extension/a2ui/v0.9"

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            card = (await client.get("/.well-known/agent-card.json")).json()
            assert any(e["uri"] == ext_uri for e in card["capabilities"]["extensions"])

            async def rpc(cid: str, parts: list[dict], a2ui: bool = True) -> list[dict]:
                headers = {"X-A2A-Extensions": ext_uri} if a2ui else {}
                body = {
                    "jsonrpc": "2.0",
                    "id": "req-1",
                    "method": "message/send",
                    "params": {"message": {"role": "user", "messageId": f"m-{cid}", "contextId": cid, "parts": parts, "kind": "message"}},
                }
                resp = await client.post("/", json=body, headers=headers)
                assert resp.status_code == 200
                return resp.json()["result"]["status"]["message"]["parts"]

            def act(name: str, context: dict) -> list[dict]:
                return [{
                    "kind": "data",
                    "data": {"version": "v0.9", "action": {"name": name, "surfaceId": "s", "sourceComponentId": "b", "timestamp": "2026-11-19T00:00:00Z", "context": context}},
                    "metadata": {"mimeType": "application/json+a2ui"},
                }]

            # Non-A2UI client check
            no_ui = await rpc("ctx-noui", [{"kind": "text", "text": "你好"}], a2ui=False)
            assert "A2UI" in no_ui[0]["text"]

            # Full A2A JSON-RPC flow -> confirmed plan -> 12-slide PPTX
            cid = "ctx-asgi-e2e"
            await rpc(cid, act("submit_url", {"url": "https://petlibro.com/", "basics": ""}))
            await rpc(cid, act("submit_r1", {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": ""}))
            await rpc(cid, act("submit_r2", {"subpain": ["D2"], "goal": ["C"], "data": ["B"], "assets": ["1", "5", "6"], "team": ["C"], "tech": ["2"], "stage": ["3"], "other2": ""}))
            await rpc(cid, act("select_scenario", {"slot": "0"}))
            await rpc(cid, [{"kind": "text", "text": "先只做喂食器产品线"}])
            p_md = await rpc(cid, act("generate_plan", {"format": "md"}))
            assert any(p.get("kind") == "file" and p["file"]["name"].endswith("_plan_v1.md") for p in p_md)
            await rpc(cid, act("confirm_plan", {"plan_id": "S09-1-v1"}))
            p_ppt = await rpc(cid, act("generate_ppt", {"plan_id": "S09-1-v1"}))
            ppt_part = next(p for p in p_ppt if p.get("kind") == "file")
            raw_ppt = base64.b64decode(ppt_part["file"]["bytes"])
            with zipfile.ZipFile(io.BytesIO(raw_ppt)) as zf:
                slides = [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
                assert len(slides) == 12

    asyncio.run(_run())
