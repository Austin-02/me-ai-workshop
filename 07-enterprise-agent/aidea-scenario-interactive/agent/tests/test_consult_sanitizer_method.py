"""Round 15 regressions for consult method-answer acceptance, non-mutilating count handling,
bounded single-rewrite / clarification fallback, and body-free reject reason logging.
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from a2a.types import TextPart  # noqa: E402

from aidea_agent import consult, executor, guards, llm, state  # noqa: E402


class _Up:
    async def update_status(self, *a: Any, **k: Any) -> None:
        pass


class _Task:
    def __init__(self, cid: str = "ctx-r15", tid: str = "task-r15") -> None:
        self.id = tid
        self.context_id = cid


def _step(
    ex: executor.AideaExecutor,
    st: dict,
    name: str | None = None,
    ctx: dict | None = None,
    text: str = "",
    cid: str = "ctx-r15",
):
    ev = {"name": name, "context": ctx or {}} if name else None
    return asyncio.run(ex._step(st, ev, text, _Up(), _Task(cid=cid), session_status="found"))


def _texts(parts) -> str:
    return "\n".join(p.root.text for p in parts if isinstance(p.root, TextPart))


def _reach_selected_consult(cid: str = "ctx-r15") -> tuple[executor.AideaExecutor, dict]:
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


def test_method_answer_passes_when_consult_state_is_present(monkeypatch):
    """A genuine method answer (e.g. '可以从评论中识别买家提到的高频表述再做归类…不编造品牌实际结论')
    with no unlabeled product-effect findings passes `_sanitize_consult_output` when `st` is set,
    and `reply_consult` returns it directly (`last_consult_llm_status == 'ok'`).
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    with llm.use_mock_responder(lambda agent_name, prompt, llm_request: None):
        ex, st = _reach_selected_consult("ctx-r15-method-pass")

    user_q = "卖点和差评主题一般会怎么归纳？不要编造我们品牌的实际结论。"
    method_reply = (
        "围绕「评论挖掘：卖点与差评主题」，可以从评论中识别买家提到的高频表述再做归类，不会编造你们品牌的实际结论：\n"
        "- **原始评价脱敏与清洗**：先由运营导出电商或独立站后台评价文本，剥离订单号、昵称等个人标识字段。\n"
        "- **高频表述多维聚类**：按买家在评论里提到的功能体验、使用场景、包装物流与预期落差等通用维度归类，并保留原话索引。\n"
        "- **人工终审与回写校验**：AI 仅产出候选主题簇与摘要草稿，经品牌和运营负责人人工复核后再进入详情页或客服话术。"
    )

    cleaned, reason = consult._sanitize_consult_with_reason(method_reply, st=st, user_text=user_q)
    assert reason is None
    assert cleaned is not None and "高频表述再做归类" in cleaned

    def method_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return method_reply, None
        return None

    with llm.use_mock_responder(method_responder):
        parts = _step(ex, st, text=user_q, cid="ctx-r15-method-pass")
        reply = _texts(parts)
        assert "可以从评论中识别买家提到的高频表述再做归类" in reply
        assert "原始评价脱敏与清洗" in reply
        assert "生成详细落地规划" not in reply
        assert st["last_consult_llm_status"] == "ok"


def test_method_answer_with_explicit_example_labels_passes_and_preserves_labels(monkeypatch):
    """Method answer + explicit `举例（非实际观测结论）：如「除臭效果好」「猫砂带出」` passes and keeps the labels."""
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    with llm.use_mock_responder(lambda agent_name, prompt, llm_request: None):
        ex, st = _reach_selected_consult("ctx-r15-labeled-method")

    user_q = "卖点和差评主题一般会怎么归纳？不要编造我们品牌的实际结论。"
    labeled_method_reply = (
        "围绕「评论挖掘：卖点与差评主题」，可以从评论中识别买家提到的高频表述再做归类，不预设你们品牌的实际结论：\n"
        "- **多维语义归堆**：将脱敏评价按核心体验、操作便利性与售后预期拆解为正负向二级标签。\n"
        "- **标签颗粒度参考**：举例（非实际观测结论）：如「除臭效果好」「猫砂带出」，仅用于说明标签颗粒度，实际标签须以你们导出的真实评论为准。\n"
        "- **人工复核定稿**：所有归纳结果须经业务负责人核对原话语境后再采纳。"
    )

    cleaned = consult._sanitize_consult_output(labeled_method_reply, st=st, user_text=user_q)
    assert cleaned is not None
    assert "举例（非实际观测结论）" in cleaned
    assert "「除臭效果好」" in cleaned and "「猫砂带出」" in cleaned

    def responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return labeled_method_reply, None
        return None

    with llm.use_mock_responder(responder):
        parts = _step(ex, st, text=user_q, cid="ctx-r15-labeled-method")
        reply = _texts(parts)
        assert "举例（非实际观测结论）" in reply
        assert "「除臭效果好」" in reply and "「猫砂带出」" in reply
        assert st["last_consult_llm_status"] == "ok"


def test_unlabeled_invented_findings_single_rewrite_or_clarification_and_safe_logging(monkeypatch, caplog):
    """Unlabeled '目前看到买家评价集中在「除臭效果好」与「猫砂带出」' is never returned as observed brand findings:
    - Case 1: Repaired on the single constrained rewrite -> returns labeled rewrite (`sanitizer_rewrite`, never `ok`).
    - Case 2: Unrepaired after single rewrite -> returns clear explanation + clarifying question (`sanitizer_clarification`),
      never the generic '生成详细落地规划' template, with reason-only logs (no raw body or session data).
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    with llm.use_mock_responder(lambda agent_name, prompt, llm_request: None):
        ex, st = _reach_selected_consult("ctx-r15-ungrounded-repair")

    unlabeled_bad = (
        "围绕「买家评论与客服之声洞察」，目前看到买家评价集中在「除臭效果好」与「猫砂带出」：\n"
        "- **正向卖点**：重点突出「除臭效果好」。\n"
        "- **负向痛点**：针对「猫砂带出」补充清洁提示。"
    )
    repaired_good = (
        "围绕「买家评论与客服之声洞察」，在未读取真实评价前不会预设贵品牌结论，可按以下步骤归纳正负向主题：\n"
        "- **分类维度说明**：举例（非实际观测结论）：如正向关注「除臭效果好」、负向关注「猫砂带出」，实际主题以脱敏样本聚类为准。\n"
        "- **人工复核把关**：由运营与品牌负责人核对原话摘录后再定稿。"
    )

    calls_case1: list[str] = []

    def repairing_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            calls_case1.append(prompt)
            if "【重要修订要求】" in prompt and "ungrounded_claim" in prompt:
                return repaired_good, None
            return unlabeled_bad, None
        return None

    with llm.use_mock_responder(repairing_responder):
        p1 = _step(ex, st, text="卖点和差评主题一般会怎么归纳？", cid="ctx-r15-ungrounded-repair")
        r1 = _texts(p1)
        assert len(calls_case1) == 2
        assert "目前看到买家评价集中在" not in r1
        assert "举例（非实际观测结论）" in r1
        assert st["last_consult_llm_status"] == "sanitizer_rewrite"

    calls_case2: list[str] = []

    def stubborn_ungrounded_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            calls_case2.append(prompt)
            if "【重要修订要求】" in prompt:
                return (
                    "围绕「买家评论与客服之声洞察」，你们的买家评论集中在「除臭效果好」与「猫砂带出」：\n"
                    "- **重点结论**：优先处理「猫砂带出」。",
                    None,
                )
            return unlabeled_bad, None
        return None

    caplog.set_level(logging.WARNING, logger="aidea_agent.consult")
    caplog.clear()
    with llm.use_mock_responder(stubborn_ungrounded_responder):
        p2 = _step(ex, st, text="我们品牌的差评主要是什么？", cid="ctx-r15-ungrounded-repair")
        r2 = _texts(p2)
        assert len(calls_case2) == 2  # Strictly bounded: 1 initial + 1 rewrite, no loop
        assert "除臭效果好" not in r2
        assert "猫砂带出" not in r2
        assert "生成详细落地规划" not in r2
        assert "不会编造" in r2 and "？" in r2
        assert st["last_consult_llm_status"] == "sanitizer_clarification"

    log_messages = [rec.getMessage() for rec in caplog.records if rec.name == "aidea_agent.consult"]
    assert any("sanitizer_reject reason=ungrounded_claim" in m for m in log_messages)
    assert any("rewrite_reject reason=ungrounded_claim" in m for m in log_messages)
    joined_logs = "\n".join(log_messages)
    assert "除臭效果好" not in joined_logs
    assert "猫砂带出" not in joined_logs
    assert "petlibro" not in joined_logs.lower()


def test_number_laden_method_sentence_is_never_mutilated_into_price_range(monkeypatch, caplog):
    """'先抽取50到100条脱敏评论…' never comes out mutilated as '先抽取覆盖多个价位条脱敏评论…';
    it either produces a complete number-free sentence (`sanitizer_rewrite`) or a clear clarification
    (`sanitizer_clarification`), logging only `reason=number_mutilation`.
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    with llm.use_mock_responder(lambda agent_name, prompt, llm_request: None):
        ex, st = _reach_selected_consult("ctx-r15-number-method")

    numbered_method = (
        "围绕「评论挖掘：卖点与差评主题」，建议按分步抽样与人工复核推进归纳，不预设品牌实际结论：\n"
        "- **小样本预打标**：先抽取50到100条脱敏评论做预打标，测试分类口径是否清晰。\n"
        "- **高频主题收敛**：按体验维度归纳3到5个高频卖点与差评方向，并保留买家原话索引。\n"
        "- **人工终审定稿**：由品牌负责人复核确认后再同步详情页与客服团队。"
    )

    cleaned_direct, reason_direct = consult._sanitize_consult_with_reason(
        numbered_method,
        st=st,
        user_text="卖点和差评主题一般会怎么归纳？",
    )
    assert cleaned_direct is None
    assert reason_direct == "number_mutilation"

    calls_count: list[str] = []

    def stateless_number_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            calls_count.append(prompt)
            return numbered_method, None
        return None

    caplog.set_level(logging.WARNING, logger="aidea_agent.consult")
    caplog.clear()
    with llm.use_mock_responder(stateless_number_responder):
        parts = _step(ex, st, text="卖点和差评主题一般会怎么归纳？不要编造我们品牌的实际结论。", cid="ctx-r15-number-method")
        reply = _texts(parts)
        assert len(calls_count) == 2
        assert "覆盖多个价位" not in reply
        assert "50到100" not in reply
        assert "3到5" not in reply
        assert guards.number_violations(reply) == []
        assert "先抽取一批脱敏评论做预打标（不编造具体条数，数量待结合实际样本确定）" in reply
        assert "归纳若干高频卖点与差评方向" in reply
        assert st["last_consult_llm_status"] == "sanitizer_rewrite"

    log_messages = [rec.getMessage() for rec in caplog.records if rec.name == "aidea_agent.consult"]
    assert any("sanitizer_reject reason=number_mutilation" in m for m in log_messages)
    assert "50到100" not in "\n".join(log_messages)

    # Unrepairable fabricated KPI/timeline numbers -> clear clarification (`sanitizer_clarification`), never mutilated
    def unrepairable_kpi_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name == "consult_advisor":
            return (
                "围绕「评论挖掘：卖点与差评主题」，预计2周内可将商品页转化率提升30%：\n"
                "- **收益测算**：投产比可达3倍以上。",
                None,
            )
        return None

    with llm.use_mock_responder(unrepairable_kpi_responder):
        p_kpi = _step(ex, st, text="大概多久能出效果？", cid="ctx-r15-number-method")
        r_kpi = _texts(p_kpi)
        assert "覆盖多个价位" not in r_kpi
        assert "30%" not in r_kpi and "2周" not in r_kpi
        assert guards.number_violations(r_kpi) == []
        assert "生成详细落地规划" not in r_kpi
        assert "不会编造" in r_kpi and "？" in r_kpi
        assert st["last_consult_llm_status"] == "sanitizer_clarification"
