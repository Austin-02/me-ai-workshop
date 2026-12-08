"""Round 13 regressions for consult opening quality, ungrounded theme guards, human-review constraint extraction,
and eliminating legacy `deck_writer` / `content.write_text` pre-generation in `executor._result`.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

import pytest

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from a2a.types import DataPart, TextPart  # noqa: E402

from aidea_agent import consult, content, executor, llm, mock_fixtures, state  # noqa: E402


class _Up:
    async def update_status(self, *a: Any, **k: Any) -> None:
        pass


class _Task:
    def __init__(self, cid: str = "ctx-r13", tid: str = "task-r13") -> None:
        self.id = tid
        self.context_id = cid


def _step(
    ex: executor.AideaExecutor,
    st: dict,
    name: str | None = None,
    ctx: dict | None = None,
    text: str = "",
    cid: str = "ctx-r13",
):
    ev = {"name": name, "context": ctx or {}} if name else None
    return asyncio.run(ex._step(st, ev, text, _Up(), _Task(cid=cid), session_status="found"))


def _texts(parts) -> str:
    return "\n".join(p.root.text for p in parts if isinstance(p.root, TextPart))


def _reach_r2(cid: str = "ctx-r13") -> tuple[executor.AideaExecutor, dict]:
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, "submit_url", {"url": "https://petlibro.com/", "basics": ""}, cid=cid)
    _step(
        ex,
        st,
        "submit_r1",
        {"category": ["F"], "channels": ["A", "C", "B"], "pain1": ["D"], "pain2": ["E"], "other1": ""},
        cid=cid,
    )
    return ex, st


def _reach_selected_consult(cid: str = "ctx-r13") -> tuple[executor.AideaExecutor, dict]:
    ex, st = _reach_r2(cid=cid)
    _step(
        ex,
        st,
        "submit_r2",
        {
            "subpain": ["D2"],
            "goal": ["C"],
            "data": ["B"],
            "assets": ["1", "5", "6"],
            "team": ["C"],
            "tech": ["2"],
            "stage": ["3"],
            "other2": "",
        },
        cid=cid,
    )
    _step(ex, st, text="就做评论挖掘", cid=cid)
    assert st["stage"] == "consult" and st["selected_scenario"]["id"] == "S09-1"
    return ex, st


def test_consult_opening_completeness_and_numbered_list_preservation(monkeypatch):
    """Mid-sentence fragments (e.g. after number-clause stripping or raw connector openings) are rejected to clean
    deterministic replies, whereas well-structured replies (even if wrapped in markdown fences or numbered bullets)
    are normalized into clean complete Markdown answers without weakening number/CTA/specific guards.
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    # Reach consult on the vertex production path with fixtures (return None) so diagnosis is not a live API call.
    with llm.use_mock_responder(lambda agent_name, prompt, llm_request: None):
        ex, st = _reach_selected_consult("ctx-r13-opening")

    # 1) Truncated / mid-sentence fragment produced when leading numbered clause drops -> falls back cleanly
    def truncated_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return "针对第 1 个场景，以及先由运营人工导出后台评论做脱敏初筛。", None
        return None

    with llm.use_mock_responder(truncated_responder):
        p1 = _step(ex, st, text="流程怎么跑比较稳妥？", cid="ctx-r13-opening")
        reply1 = _texts(p1)
        assert not reply1.startswith(("以及", "，", "、", "-"))
        assert "在流程与人机分工上" in reply1
        assert st["last_consult_llm_status"] == "sanitizer_fallback"

    # 2) Valid complete lead sentence + accidental numbered bullets -> normalized to clean `- ` Markdown bullets
    def structured_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return (
                "```markdown\n"
                "围绕「买家评论与客服之声洞察」，建议按人机协同闭环推进：\n"
                "1. **资料脱敏准备**：由运营导出后台评论并剥离顾客个人标识字段。\n"
                "2. **人工终审把关**：AI 归纳候选卖点初稿后由品牌负责人复核确认。\n"
                "```",
                None,
            )
        return None

    with llm.use_mock_responder(structured_responder):
        p2 = _step(ex, st, text="具体流程分工怎么安排？", cid="ctx-r13-opening")
        reply2 = _texts(p2)
        assert reply2.startswith("围绕「买家评论与客服之声洞察」")
        assert "- **资料脱敏准备**" in reply2
        assert "- **人工终审把关**" in reply2
        assert "1." not in reply2
        assert st["last_consult_llm_status"] == "ok"


def test_consult_rejects_unlabeled_invented_themes_but_allows_labeled_examples_and_recorded_facts(monkeypatch):
    """Unlabeled product-effect / review findings (e.g. 「除臭效果好」「猫砂带出」) not in recorded facts are never
    returned as brand findings (falling back to a clear clarification when unrepaired), while explicitly labeled
    假设/举例 examples and client-recorded facts pass.
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    with llm.use_mock_responder(lambda agent_name, prompt, llm_request: None):
        ex, st = _reach_selected_consult("ctx-r13-grounding")

    # Case A: Unlabeled invented brand/review themes -> blocked, asks clear clarification (not generic plan CTA)
    def ungrounded_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return (
                "围绕「买家评论与客服之声洞察」，目前看到买家评价集中在「除臭效果好」与「猫砂带出」两类核心反馈：\n"
                "- **正向提炼**：围绕「除臭效果好」放大首屏卖点。\n"
                "- **负向改进**：针对「猫砂带出」补充使用预期说明。",
                None,
            )
        return None

    with llm.use_mock_responder(ungrounded_responder):
        p_bad = _step(ex, st, text="数据层面怎么切入？", cid="ctx-r13-grounding")
        txt_bad = _texts(p_bad)
        assert "除臭效果好" not in txt_bad
        assert "猫砂带出" not in txt_bad
        assert "生成详细落地规划" not in txt_bad
        assert "不会编造" in txt_bad and "？" in txt_bad
        assert st["last_consult_llm_status"] == "sanitizer_clarification"

    # Case B: Explicitly labeled with 假设 / 举例 -> allowed
    def labeled_example_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return (
                "围绕「买家评论与客服之声洞察」，建议先用脱敏评价验证主题聚类颗粒度：\n"
                "- **主题标签设计**：举例说明（仅作假设示例，非品牌实际观测结论），可将反馈拆分为如「除臭效果好」或「猫砂带出」等正负向维度。\n"
                "- **人工复核机制**：由品类负责人核对原始评价片段后再用于文案初稿。",
                None,
            )
        return None

    with llm.use_mock_responder(labeled_example_responder):
        p_labeled = _step(ex, st, text="主题标签怎么设计？", cid="ctx-r13-grounding")
        txt_labeled = _texts(p_labeled)
        assert "举例说明" in txt_labeled and "除臭效果好" in txt_labeled
        assert st["last_consult_llm_status"] == "ok"

    # Case C: Client explicitly states a product fact -> recorded in facts and NOT over-censored when echoed
    def grounded_fact_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return (
                "已结合你们补充的产品信息推进「买家评论与客服之声洞察」试点设计：\n"
                "- **已知卖点核验**：针对你们提到的「除臭效果好」核心定位，可在脱敏评价中核对真实买家的原话表述。\n"
                "- **人工审核门禁**：所有提炼结论经人工确认后再进入详情页素材改写。",
                None,
            )
        return None

    with llm.use_mock_responder(grounded_fact_responder):
        p_fact = _step(ex, st, text="我们主打封闭式猫砂盆且除臭效果好", cid="ctx-r13-grounding")
        txt_fact = _texts(p_fact)
        assert any("除臭效果好" in f for f in st["consult_memory"]["facts"])
        assert "除臭效果好" in txt_fact
        assert st["last_consult_llm_status"] == "ok"


@pytest.mark.parametrize(
    "utterance,expected_sub",
    [
        ("所有对外内容必须经人工终审", "所有对外内容必须经人工终审"),
        ("请记住：对外文案须经人工终审", "对外文案须经人工终审"),
        ("必须人工终审", "必须人工终审"),
        ("人工终审", "人工终审"),
    ],
)
def test_human_final_review_variants_enter_constraints_and_plan_snapshot(monkeypatch, utterance: str, expected_sub: str):
    """「所有对外内容必须经人工终审」 and close variants enter structured `consult_memory['constraints']`
    and flow into `create_plan_version` (`<<PLAN_CTX>>` + `constraints_snapshot` + rendered Markdown).
    Questions about human review must NOT be recorded as confirmed constraints.
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    monkeypatch.setenv("AIDEA_FILE_DELIVERY", "inline")

    captured_plan_ctx: list[dict[str, Any]] = []

    def fake_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "plan_writer":
            m = re.search(r"<<PLAN_CTX>>(.*?)<</PLAN_CTX>>", prompt, re.S)
            assert m is not None
            captured_plan_ctx.append(json.loads(m.group(1)))
            return mock_fixtures.plan_response(prompt)
        return None

    with llm.use_mock_responder(fake_responder):
        cid = f"ctx-hr-{expected_sub}"
        ex, st = _reach_selected_consult(cid=cid)

        # Ensure a question variant does NOT enter constraints
        _step(ex, st, text="是不是所有对外内容必须经人工终审？", cid=cid)
        assert not any("人工终审" in c for c in st["consult_memory"]["constraints"])

        # Declarative constraint variant MUST enter constraints
        _step(ex, st, text=utterance, cid=cid)
        assert any(expected_sub in c for c in st["consult_memory"]["constraints"]), st["consult_memory"]["constraints"]

        # Create plan version and verify snapshot + prompt context + markdown
        _step(ex, st, text="请生成详细落地规划", cid=cid)
        assert st["stage"] == "plan" and len(st["plan_versions"]) == 1
        pv = st["plan_versions"][0]
        assert pv["generation_status"] == "ok"
        assert any(expected_sub in c for c in pv["constraints_snapshot"])
        assert len(captured_plan_ctx) == 1
        assert any(expected_sub in c for c in captured_plan_ctx[0]["constraints"])
        assert expected_sub in pv["markdown"]


def test_executor_result_stage_never_calls_write_text_or_deck_writer(monkeypatch):
    """Reaching Top 3 in `executor._result` uses `content.template_text(ctx)` directly, never calling
    `content.write_text` and never constructing/invoking `deck_writer`, while preserving Top 3 & Pain2 rule.
    Also verifies `content.write_text` and `content.assemble_deck` remain importable on `content`.
    """
    assert callable(content.write_text)
    assert callable(content.assemble_deck)

    async def forbidden_write_text(*args: Any, **kwargs: Any):
        raise AssertionError("executor._result must not call content.write_text")

    monkeypatch.setattr(content, "write_text", forbidden_write_text)

    real_make_model = llm.make_model
    seen_agents: list[str] = []

    def spy_make_model(mock_fn, agent_name: str = ""):
        seen_agents.append(agent_name)
        assert agent_name != "deck_writer", "executor._result must not construct deck_writer"
        return real_make_model(mock_fn, agent_name=agent_name)

    monkeypatch.setattr(llm, "make_model", spy_make_model)

    ex, st = _reach_r2("ctx-no-deck-writer")
    parts = _step(
        ex,
        st,
        "submit_r2",
        {
            "subpain": ["D2"],
            "goal": ["C"],
            "data": ["B"],
            "assets": ["1", "5", "6"],
            "team": ["C"],
            "tech": ["2"],
            "stage": ["3"],
            "other2": "",
        },
        cid="ctx-no-deck-writer",
    )
    assert st["stage"] == "result"
    assert len(st["slots"]) == 3
    rule = st["pain2_rule"]
    assert rule in ("already_present", "injected_slot3", "no_eligible_candidate", "n/a") or str(rule).startswith("replaced_slot3")
    assert st["content_fallbacks"] == []
    assert "deck_writer" not in seen_agents
    blob = "\n".join(
        p.root.text if isinstance(p.root, TextPart) else json.dumps(p.root.data, ensure_ascii=False)
        for p in parts
        if isinstance(p.root, (TextPart, DataPart))
    )
    assert "Top 3" in blob
