"""Free-text 「其他」 supplements must reach Top-3 analysis and the 「为什么」 explanation (2026-12-08)."""
from __future__ import annotations

import asyncio
import os

os.environ.setdefault("AIDEA_LLM_MODE", "mock")

from aidea_agent import consult, executor, flow, llm, scoring, state  # noqa: E402

from .test_round19_mixed_interaction import _step, _texts  # noqa: E402

R2_B1 = {"subpain": ["B1"], "goal": ["E"], "data": ["B"], "assets": ["1", "5", "6"], "team": ["C"], "tech": ["2"], "stage": ["3"]}


def _to_result(other1: str = "", other2: str = "", pain1=None, pain2=None, r2_extra=None):
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://giratree.com/", "basics": ""})
    _step(ex, st, "submit_r1", {"other1": other1, "category": ["A"], "channels": ["A"],
                                "pain1": pain1 or [], "pain2": pain2 or []})
    r2 = {**R2_B1, **(r2_extra or {}), "other2": other2}
    p = _step(ex, st, "submit_r2", r2)
    return ex, st, p


def test_free_text_stored_and_other2_maps_to_secondary_pain_e():
    _, st, _ = _to_result(other1="利润率下滑", other2="用户复购率低")
    ans = st["answers"]
    assert ans["pain1"] == "B"
    assert ans["free_text_r1"] == "利润率下滑"
    assert ans["free_text_r2"] == "用户复购率低"
    assert ans["pain2"] == "E"
    assert ans["pain2_source"] == "free_text"
    assert "用户复购率低" in st["consult_memory"]["facts"]
    # pain2 rule consumes it
    sel = scoring.apply_pain2_rule(scoring.select(ans), ans)
    assert sel["pain2_rule"] != "n/a"


def test_explicit_chip_pain2_not_overwritten_by_free_text():
    _, st, _ = _to_result(other2="用户复购率低", pain1=["B"], pain2=["F"])
    assert st["answers"]["pain2"] == "F"
    assert st["answers"]["pain2_source"] == "chip"
    assert st["answers"]["free_text_r2"] == "用户复购率低"
    why = _texts(_step(executor.AideaExecutor(None), st, text="为什么是这三个"))
    assert "用户复购率低" in why
    assert "客服量大" in why


def test_why_three_quotes_free_text_original_words():
    ex, st, p_result = _to_result(other1="利润率下滑", other2="用户复购率低")
    result_txt = _texts(p_result)
    assert "利润率下滑" in result_txt and "用户复购率低" in result_txt
    why = _texts(_step(ex, st, text="为什么是这三个"))
    assert "为什么推荐这三个场景" in why
    assert "利润率下滑" in why
    assert "用户复购率低" in why
    assert "复购" in why
    cmp_txt = _texts(_step(ex, st, text="对比一下这三个"))
    assert "利润率下滑" in cmp_txt and "用户复购率低" in cmp_txt


def test_single_scenario_explain_mentions_free_text():
    ex, st, _ = _to_result(other1="利润率下滑", other2="用户复购率低")
    txt = _texts(_step(ex, st, text="为什么推荐第 1 个场景？"))
    assert "关于 ①" in txt
    assert "利润率下滑" in txt


def test_no_free_text_explain_unchanged_shape():
    ex, st, p_result = _to_result(pain1=["B"])
    assert "结合你自己填写的补充" not in _texts(p_result)
    why = _texts(_step(ex, st, text="为什么是这三个"))
    assert "为什么推荐这三个场景" in why
    assert "你自己补充的内容" not in why
    assert st["answers"].get("pain2") is None


def test_llm_explain_used_only_when_it_quotes_free_text():
    _, st, _ = _to_result(other1="利润率下滑", other2="用户复购率低")
    slots = st["slots"]

    def good(agent_name, prompt, req):
        if agent_name == "explain_top3":
            return ("你在第 1 步写了「利润率下滑」，我从投放效率一侧理解；你补充的「用户复购率低」被当作次要痛点考虑，所以这样排这三个方向。", None)
        return None

    def bad(agent_name, prompt, req):
        if agent_name == "explain_top3":
            return ("围绕你的最大痛点「ROAS 下滑/CAC 上升」与近期目标「降本提效」综合筛选得出这三个场景，供你选择。", None)
        return None

    with llm.use_mock_responder(good):
        out = asyncio.run(consult.explain_top3_async(slots, [], st["answers"], st["diagnosis"], st.get("pain2_rule", "n/a"), st=st))
    assert "利润率下滑" in out and "用户复购率低" in out and "为什么推荐这三个场景" not in out

    with llm.use_mock_responder(bad):
        out = asyncio.run(consult.explain_top3_async(slots, [], st["answers"], st["diagnosis"], st.get("pain2_rule", "n/a"), st=st))
    # LLM dropped the user's words → fall back to enhanced deterministic template that quotes them
    assert "为什么推荐这三个场景" in out
    assert "利润率下滑" in out and "用户复购率低" in out


def test_apply_r2_direct_other2_mapping():
    st = state.new_state()
    st["prefill"] = {"assets": []}
    st["answers"].update({"pain1": "B", "pain2": None, "channels": ["A"]})
    st["goal_guess"] = "B"
    flow.apply_r2(st, {"other2": "用户复购率低"})
    assert st["answers"]["free_text_r2"] == "用户复购率低"
    assert st["answers"]["pain2"] == "E"
