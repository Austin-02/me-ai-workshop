"""Regression tests for Top-3 selection disambiguation and consult constraint extraction -> plan propagation.

Covers through real `consult` / `executor` / `plan.create_plan_version` paths:
1. Selection stage:
   - "先看看评论相关的" stays pending-confirm/exploratory on slot 0 (neither `compare` with ③ 相关/搭配商品推荐 nor auto-`choose`).
   - "对比1和3" returns `compare` on [0, 2] without locking `selected_scenario`.
   - "为什么推荐这三个" returns `explain` covering all three scenarios without locking `selected_scenario`.
   - Explicit "就做评论挖掘" confirms and locks `S09-1`.
2. Consult constraint extraction & plan context propagation:
   - Prefixed/full constraints ("请记住：本期只做「月光砂」猫砂盆这一条产品线", "不覆盖自动喂食器", "我们不接广告平台自动投放")
     are stored as complete business constraints (retaining "月光砂" and full restriction wording, never broken fragments).
   - Broken parenthetical fragments ("主打猫砂盆「月光砂」与（本轮不做的）自动喂食器线") and questions/hypotheticals/probes
     ("是不是只做猫砂盆？", "假如不接广告会怎样", "如果只做猫砂盆，转化够不够", "本期只做猫砂盆，这样可以吗？") never enter `constraints`.
   - Stored constraints and facts flow into `create_plan_version`'s `<<PLAN_CTX>>` prompt, `plan_versions` record, Markdown, and HTML.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
from typing import Any

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from a2a.types import FilePart, TextPart  # noqa: E402

from aidea_agent import consult, executor, llm, plan, state  # noqa: E402


class _Up:
    async def update_status(self, *a: Any, **k: Any) -> None:
        pass


class _Task:
    def __init__(self, cid: str = "ctx-reg", tid: str = "task-reg") -> None:
        self.id = tid
        self.context_id = cid


def _step(ex: executor.AideaExecutor, st: dict, name: str | None = None, ctx: dict | None = None, text: str = "", cid: str = "ctx-reg"):
    ev = {"name": name, "context": ctx or {}} if name else None
    return asyncio.run(ex._step(st, ev, text, _Up(), _Task(cid=cid), session_status="found"))


def _texts(parts) -> str:
    return "\n".join(p.root.text for p in parts if isinstance(p.root, TextPart))


def _files(parts) -> list[tuple[str, str, bytes]]:
    out = []
    for p in parts:
        if isinstance(p.root, FilePart):
            f = p.root.file
            out.append((f.name, f.mime_type, base64.b64decode(f.bytes)))
    return out


def _reach_top3(cid: str = "ctx-reg") -> tuple[executor.AideaExecutor, dict]:
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": ""}, cid=cid)
    _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": ""}, cid=cid)
    _step(
        ex,
        st,
        "submit_r2",
        {"subpain": ["D2"], "goal": ["C"], "data": ["B"], "assets": ["1", "5", "6"], "team": ["C"], "tech": ["2"], "stage": ["3"], "other2": ""},
        cid=cid,
    )
    assert st["stage"] == "result" and st["selected_scenario"] is None
    return ex, st


def test_selection_exploratory_related_compare_explain_and_explicit_choose():
    cid = "ctx-sel-reg"
    ex, st = _reach_top3(cid=cid)
    slots = st["slots"]

    # Sanity check: slot 0 is 评论挖掘 (S09-1), slot 2's title contains "相关" (相关/搭配商品推荐)
    assert slots[0]["item"]["id"] == "S09-1"
    assert "相关" in slots[2]["item"]["name"]

    # 1) "先看看评论相关的" -> pending-confirm / exploratory on slot 0, NOT compare and NOT auto-choose
    parsed_rel = consult.parse_selection_turn("先看看评论相关的", slots, has_pending=False)
    assert parsed_rel["intent"] == "ambiguous"
    assert parsed_rel["slot_index"] == 0

    p_rel = _step(ex, st, text="先看看评论相关的", cid=cid)
    txt_rel = _texts(p_rel)
    assert st["selected_scenario"] is None
    assert st["stage"] == "select" and st["pending_selection"]["slot_index"] == 0
    assert "候选场景方向对比" not in txt_rel
    assert "评论挖掘" in txt_rel and "搭配商品推荐" not in txt_rel

    # 2) "对比1和3" -> compare [0, 2] and leave selected_scenario unlocked
    parsed_cmp = consult.parse_selection_turn("对比1和3", slots, has_pending=True)
    assert parsed_cmp["intent"] == "compare" and parsed_cmp["indices"] == [0, 2]

    p_cmp = _step(ex, st, text="对比1和3", cid=cid)
    txt_cmp = _texts(p_cmp)
    assert st["selected_scenario"] is None
    assert "候选场景方向对比" in txt_cmp
    assert "①" in txt_cmp and "③" in txt_cmp

    # 3) "为什么推荐这三个" -> explain all three scenarios and leave selected_scenario unlocked
    parsed_exp = consult.parse_selection_turn("为什么推荐这三个", slots, has_pending=False)
    assert parsed_exp["intent"] == "explain" and parsed_exp["indices"] == []

    st["pending_selection"] = None
    st["stage"] = "result"
    p_exp = _step(ex, st, text="为什么推荐这三个", cid=cid)
    txt_exp = _texts(p_exp)
    assert st["selected_scenario"] is None
    assert "为什么推荐这三个场景" in txt_exp
    assert "①" in txt_exp and "②" in txt_exp and "③" in txt_exp

    # 4) Explicit selection ("就做评论挖掘") confirms and locks S09-1
    parsed_choose = consult.parse_selection_turn("就做评论挖掘", slots, has_pending=False)
    assert parsed_choose["intent"] == "choose" and parsed_choose["slot_index"] == 0

    p_choose = _step(ex, st, text="就做评论挖掘", cid=cid)
    assert st["stage"] == "consult"
    assert st["selected_scenario"] is not None and st["selected_scenario"]["id"] == "S09-1"
    assert "进入单场景咨询阶段" in _texts(p_choose)


def test_full_constraints_preserved_probes_ignored_and_propagated_into_plan_ctx(monkeypatch):
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    monkeypatch.setenv("AIDEA_FILE_DELIVERY", "inline")

    captured_plan_ctxs: list[dict[str, Any]] = []

    def recording_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "plan_writer":
            m = re.search(r"<<PLAN_CTX>>(.*?)<</PLAN_CTX>>", prompt, re.S)
            assert m is not None
            captured_plan_ctxs.append(json.loads(m.group(1)))
        return None  # delegate generation to built-in offline DetailedPlanDraft responder

    with llm.use_mock_responder(recording_responder):
        cid = "ctx-con-prop"
        ex, st = _reach_top3(cid=cid)
        _step(ex, st, text="就做评论挖掘", cid=cid)
        assert st["stage"] == "consult" and st["selected_scenario"]["id"] == "S09-1"

        # 1) Questions, hypotheticals, and tentative probes MUST NOT enter confirmed constraints or scope_notes
        for probe in (
            "是不是只做猫砂盆？",
            "假如不接广告会怎样",
            "如果只做「月光砂」猫砂盆，转化够不够",
            "本期只做猫砂盆，这样可以吗？",
            "假设不覆盖自动喂食器会有什么影响",
        ):
            _step(ex, st, text=probe, cid=cid)
        assert st["consult_memory"]["constraints"] == []
        assert st["consult_memory"]["scope_notes"] == []

        # 2) Parenthetical attributive modifier must NOT produce broken constraint fragments like "不做的）自动喂食器线"
        _step(ex, st, text="我们主打猫砂盆「月光砂」与（本轮不做的）自动喂食器线", cid=cid)
        assert st["consult_memory"]["constraints"] == []
        assert st["consult_memory"]["scope_notes"] == []
        assert any("主打猫砂盆「月光砂」" in f for f in st["consult_memory"]["facts"])

        # 3) Real prefixed & exclusion business constraints MUST be preserved intact (not noun fragments)
        _step(ex, st, text="请记住：本期只做「月光砂」猫砂盆这一条产品线", cid=cid)
        _step(ex, st, text="不覆盖自动喂食器，而且我们不接广告平台自动投放", cid=cid)

        constraints = st["consult_memory"]["constraints"]
        assert "本期只做「月光砂」猫砂盆这一条产品线" in constraints
        assert "不覆盖自动喂食器" in constraints
        assert "我们不接广告平台自动投放" in constraints
        assert all("）" not in c and "（" not in c for c in constraints)

        # 4) Recorded constraints & facts must flow into create_plan_version -> <<PLAN_CTX>>, version record, MD, and HTML
        p_plan = _step(ex, st, text="请生成一份详细落地规划", cid=cid)
        assert len(captured_plan_ctxs) == 1
        plan_ctx = captured_plan_ctxs[0]

        assert plan_ctx["scenario"]["id"] == "S09-1"
        assert "本期只做「月光砂」猫砂盆这一条产品线" in plan_ctx["constraints"]
        assert "不覆盖自动喂食器" in plan_ctx["constraints"]
        assert "我们不接广告平台自动投放" in plan_ctx["constraints"]
        assert any("主打猫砂盆「月光砂」" in f for f in plan_ctx["facts"])

        rec = st["plan_versions"][0]
        assert rec["generation_status"] == "ok" and not plan.is_degraded_plan(rec)
        assert "本期只做「月光砂」猫砂盆这一条产品线" in rec["constraints_snapshot"]
        assert "不覆盖自动喂食器" in rec["constraints_snapshot"]

        md_txt = _files(p_plan)[0][2].decode("utf-8")
        html_txt = plan.render_html(rec)
        for must_have in ("本期只做「月光砂」猫砂盆这一条产品线", "不覆盖自动喂食器", "我们不接广告平台自动投放", "月光砂"):
            assert must_have in md_txt
            assert must_have in html_txt
