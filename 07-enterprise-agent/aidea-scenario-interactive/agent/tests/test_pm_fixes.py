"""Tests for the PM-review fixes (2026-11-13): pain2 post-selection rule, stale-button guard + restart, no scores in
chat, client-facing status labels, chips without codes, directional first steps/periods, FAST whole-message only,
sandbox detection, anonymized answer log, punctuation tidy."""
import asyncio
import json
import os
import re

import pytest

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from a2a.types import DataPart, TextPart  # noqa: E402

from aidea_agent import content, diagnosis, directional, executor, guards, scoring, state, ui  # noqa: E402
from aidea_agent.options import PAINS  # noqa: E402
from tests.test_scoring import CASES, PETLIBRO  # noqa: E402

CONV_RET = dict(category="C", channels=["A", "C"], pain1="D", pain2="E", subpain="X", goal="C", data="A",
                team="B", tech="1", stage="2", assets=["1"])


# ---------- pain2 rule ----------
@pytest.mark.parametrize("ans", [CONV_RET, dict(CONV_RET, data="C"), dict(CONV_RET, subpain="D1"), PETLIBRO])
def test_pain2_rule_covers_second_pain(ans):
    sel = scoring.apply_pain2_rule(scoring.select(ans), ans)
    assert any("E" in scoring.slot_pains(s) for s in sel["slots"]), sel["pain2_rule"]
    assert all(s["quad"] != "暂缓" for s in sel["slots"] if s.get("pain2_rule"))
    l1 = [s["l1"] for s in sel["slots"]]
    assert len(l1) == len(set(l1)) == 3


def test_pain2_rule_keeps_first_two_and_original_when_covered():
    base = scoring.select(CONV_RET)
    sel = scoring.apply_pain2_rule(base, CONV_RET)
    assert [s["l1"] for s in sel["slots"][:2]] == [s["l1"] for s in base["slots"][:2]]
    assert sel["pain2_rule"].startswith("replaced_slot3")
    for case in CASES.values():  # no pain2 or already covered → unchanged
        b = scoring.select(case)
        s2 = scoring.apply_pain2_rule(b, case)
        if s2["pain2_rule"] in ("n/a", "already_covered", "no_candidate"):
            assert [x["l1"] for x in s2["slots"]] == [x["l1"] for x in b["slots"]]


def test_pain2_rule_does_not_change_select():
    """v0.3 parity: select() itself is untouched (rule is a separate post-step)."""
    a = scoring.select(CONV_RET)
    scoring.apply_pain2_rule(a, CONV_RET)
    assert a == scoring.select(CONV_RET)


# ---------- chat summary / names / reasons ----------
def _ctx(ans):
    ans = dict(ans, subpain_label=None, defaults_used=[])
    if ans["subpain"] not in scoring.UNSURE:
        ans["subpain_label"] = scoring.OPT["q3b"][ans["pain1"]]["opts"][ans["subpain"]][0]
    sel = scoring.apply_pain2_rule(scoring.select(ans), ans)
    diag = asyncio.run(diagnosis.diagnose("https://petlibro.com/")).to_dict()
    return {"answers": ans, "provenance": {}, "diagnosis": diag, "slots": sel["slots"], "library": {}}, sel


@pytest.mark.parametrize("ans", [*CASES.values(), PETLIBRO, CONV_RET])
def test_chat_has_no_scores_ids_or_numbering(ans):
    ctx, sel = _ctx(ans)
    text, _, _ = asyncio.run(content.write_text(ctx))
    summary = content.chat_summary(ctx, text, scoring.scoring_record(ctx["answers"]), sel)
    assert not re.search(r"S\d{2}-\d|V×F|查表键|评分记录|合格场景|\bV\d|\bF\d", summary)
    assert "诊断第" not in summary and "第三项" not in summary
    assert len(set(text["chat_reasons"])) == 3 and len(set(text["top3_reasons"])) == 3
    for r in text["chat_reasons"]:
        assert r.startswith("你")  # 你的情况 → 场景解决什么 → 为什么能做
        assert r.count("；") >= 2
    deck = content.assemble_deck(ctx, text)
    assert all("对应" in r["name"] for r in deck["top3"]["rows"])


def test_metrics_follow_both_pains():
    ctx, _ = _ctx(PETLIBRO)
    text, _, _ = asyncio.run(content.write_text(ctx))
    names = [m["name"] for m in text["metrics"]]
    assert "试点页面转化率" in names and "复购率" in names


def test_deck_has_no_periods_quantities_or_internal_terms():
    for ans in [*CASES.values(), PETLIBRO, CONV_RET]:
        ctx, _ = _ctx(ans)
        text, _, _ = asyncio.run(content.write_text(ctx))
        deck = content.assemble_deck(ctx, text)
        blob = json.dumps({k: v for k, v in deck.items() if k != "meta"}, ensure_ascii=False)
        for w in ("Working Draft", "v0.6", "周起", "–2 周", "个类目页", "1 个"):
            assert w not in blob, w
        for ph in deck["roadmap"]["phases"]:
            assert not guards.number_violations(ph["period"]) and all(not guards.number_violations(a) for a in ph["actions"])
        for o in deck["others"]["items"]:
            assert not guards.number_violations(o["first_step"])
        assert not re.search(r"\s[，。、；：）」]", blob)


def test_all_first_steps_directional():
    for s in scoring.LIB["scenarios"]:
        assert not guards.number_violations(directional.first_step(s["id"], s["first_step"])), s["id"]


# ---------- labels / diagnosis display ----------
def test_status_labels_and_hidden_offdomain():
    raw = {"items": [{"no": 1, "observation": "卖宠物用品", "source_url": "https://other.example/p"}]}
    items = diagnosis.apply_evidence_rules(raw, "https://petlibro.com/", {1: ["https://other.example/p"]})
    d = {i.no: i for i in items}
    assert d[1].status == "未获取到" and d[1].observation == ""
    line = ui.diag_line(d[1].__dict__)
    assert "未在官网找到公开信息" in line and "other.example" not in line and "卖宠物用品" not in line
    assert set(i.status for i in items) <= set(diagnosis.STATUSES)


def test_short_source_and_r1_form_has_no_full_urls_or_codes():
    diag = asyncio.run(diagnosis.diagnose("https://petlibro.com/")).to_dict()
    msgs = ui.r1_form(diag, diagnosis.prefill(diag["signals"]))
    blob = json.dumps([c for c in msgs[1]["updateComponents"]["components"]], ensure_ascii=False)
    assert "https://" not in blob and "待核实" not in blob and "网站观察" not in blob
    for c in msgs[1]["updateComponents"]["components"]:
        if c["component"] == "ChoicePicker":
            for o in c["options"]:
                assert not re.match(r"^[A-Z0-9] ", o["label"]), o["label"]
    assert ui.short_source("https://www.petlibro.com/pages/faqs?x=1") == "petlibro.com/pages/faqs"
    ui.to_parts("", msgs)  # still validates against the GE catalog


@pytest.mark.parametrize("url,issue", [("https://meet-wear-me.myshopify.com/", "sandbox"),
                                       ("https://plainbox-home.example/", "no_official_source"),
                                       ("https://petlibro.com/", "")])
def test_access_issue_detection(url, issue):
    d = asyncio.run(diagnosis.diagnose(url)).to_dict()
    assert d["access_issue"] == issue
    if issue:
        blob = json.dumps(ui.r1_form(d, diagnosis.prefill(d["signals"])), ensure_ascii=False)
        assert "换一个官网再试" in blob


# ---------- executor: stale guard, restart, FAST, anon log ----------
class _Up:
    async def update_status(self, *a, **k):
        pass


class _Task:
    id, context_id = "t", "c"


def _step(ex, st, name=None, ctx=None, text=""):
    ev = {"name": name, "context": ctx or {}} if name else None
    return asyncio.run(ex._step(st, ev, text, _Up(), _Task()))


def _txt(parts):
    out = []
    for p in parts:
        r = p.root
        if isinstance(r, TextPart):
            out.append(r.text)
        elif isinstance(r, DataPart):
            out.append(json.dumps(r.data, ensure_ascii=False))
    return "\n".join(out)


def _flow_to_r2():
    ex = executor.AideaExecutor(None)
    st = state.new_state()
    _step(ex, st, text="你好")
    _step(ex, st, "submit_url", {"url": "https://petlibro.com", "basics": "我的邮箱 a@b.com，虚构信息"})
    _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A", "C"], "pain1": ["D"], "pain2": ["E"], "other1": "跳过广告不谈，主要是转化"})
    return ex, st


def test_fast_keyword_only_whole_message():
    ex, st = _flow_to_r2()
    assert st["stage"] == "r2"  # 「跳过」 inside a longer custom text must not skip step 2
    assert executor.FAST.search("跳过") and executor.FAST.search("直接出结果。")
    assert not executor.FAST.search("广告先跳过不谈")


def test_stale_r1_click_does_not_produce_result():
    ex, st = _flow_to_r2()
    parts = _step(ex, st, "submit_r1", {"category": ["F"], "channels": ["A"], "pain1": ["A"], "pain2": ["0"]}, text="提交第 1 步")
    assert st["stage"] == "r2" and "已经提交过了" in _txt(parts)
    assert "aidea-r2" in _txt(parts)  # current form re-shown
    parts = _step(ex, st, "generate_ppt", {}, text="生成 PPT")
    assert st["stage"] == "r2" and "已经提交过了" in _txt(parts)


def test_skip_keeps_selected_answers_and_restart_resets(caplog):
    ex, st = _flow_to_r2()
    import logging
    with caplog.at_level(logging.INFO):
        parts = _step(ex, st, "skip_to_result", {"subpain": ["D2"], "goal": ["C"], "data": [], "assets": ["1", "6"]})
    assert st["stage"] == "result" and st["answers"]["subpain"] == "D2" and st["answers"]["assets"] == ["1", "6"]
    t = _txt(parts)
    assert not re.search(r"S\d{2}-\d|V×F|查表键", t) and "重新开始" in t
    logged = [r.getMessage() for r in caplog.records if "AIDEA_ANSWERS" in r.getMessage()]
    assert logged
    rec = json.loads(logged[0].split("AIDEA_ANSWERS ", 1)[1])
    assert rec["domain"] == "petlibro.com" and rec["codes"]["pain2"] == "E" and len(rec["top3"]) == 3
    blob = logged[0]
    for leak in ("a@b.com", "虚构信息", "主要是转化", "https://"):
        assert leak not in blob
    assert any("AIDEA_SCORE" in r.getMessage() for r in caplog.records)
    stale = _step(ex, st, "submit_r2", {"subpain": ["D1"]})
    assert "已经提交过了" in _txt(stale) and st["stage"] == "result"
    parts = _step(ex, st, "restart", {})
    assert st["stage"] == "start" and st["answers"] == {} and "aidea-start" in _txt(parts)


def test_done_stage_offers_restart():
    st = state.new_state()
    st["stage"] = "done"
    parts = _step(executor.AideaExecutor(None), st, text="还有吗")
    assert "换一个官网再试" in _txt(parts)


def test_pain_labels_in_names():
    ctx, sel = _ctx(CONV_RET)
    names = [content._slot_name(s, ctx["answers"]) for s in sel["slots"]]
    assert any("复购留存低" in n for n in names)
    assert all("›" not in n for n in names)
    assert PAINS["E"].startswith("复购留存低")
