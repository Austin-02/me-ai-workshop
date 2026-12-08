"""Offline fake-LLM regression tests for production 13-section plan generation (`plan.create_plan_version`).

Verifies without live Vertex network calls:
1. `create_plan_version` invokes `LlmAgent(name="plan_writer", output_schema=DetailedPlanDraft)` through the real
   `llm.run_once` + ADK `Runner` pipeline (including when `AIDEA_LLM_MODE=vertex` is intercepted by a fake responder).
2. Prompt context passed to `plan_writer` contains the selected scenario (`id` + `name`), accumulated consult `facts`
   and `constraints`, current `version`, and on revision (`v2`) the previous-version metadata and revision request.
3. Unique model-generated section bodies (non-boilerplate sentinels) flow into `plan_versions` records, Markdown,
   HTML exports, and the confirmed 12-slide `aidea-plan-v1` PPTX, while revision invalidates old confirmation and
   switching scenarios invalidates the active plan.
4. Simulated model exceptions and unusable/invalid JSON outputs produce an explicit `degraded_draft` (`失败/降级草稿`)
   that stays `confirmed=False`, refuses confirmation, and blocks PPT rendering.
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import zipfile
from typing import Any

import pytest

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from a2a.types import DataPart, FilePart, TextPart  # noqa: E402

from aidea_agent import delivery, executor, llm, mock_fixtures, plan, ppt_client, state  # noqa: E402


class _Up:
    async def update_status(self, *a: Any, **k: Any) -> None:
        pass


class _Task:
    def __init__(self, cid: str = "ctx-plan-gen", tid: str = "task-plan-gen") -> None:
        self.id = tid
        self.context_id = cid


def _step(ex: executor.AideaExecutor, st: dict, name: str | None = None, ctx: dict | None = None, text: str = "", cid: str = "ctx-plan-gen"):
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


def _files(parts) -> list[tuple[str, str, bytes]]:
    out = []
    for p in parts:
        if isinstance(p.root, FilePart):
            f = p.root.file
            out.append((f.name, f.mime_type, base64.b64decode(f.bytes)))
    return out


def _extract_plan_ctx(prompt: str) -> dict[str, Any]:
    m = re.search(r"<<PLAN_CTX>>(.*?)<</PLAN_CTX>>", prompt, re.S)
    assert m is not None, "Expected <<PLAN_CTX>> JSON block in plan_writer prompt"
    return json.loads(m.group(1))


def _reach_selected_consult(cid: str = "ctx-plan-gen") -> tuple[executor.AideaExecutor, dict]:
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
    _step(ex, st, text="就做评论挖掘", cid=cid)
    assert st["stage"] == "consult" and st["selected_scenario"]["id"] == "S09-1"
    return ex, st


def test_create_plan_version_and_revision_invoke_real_adk_runner_and_write_custom_sections(monkeypatch):
    """Under AIDEA_LLM_MODE=vertex with an offline fake responder + real llm.run_once spy:
    1) Proves plan_writer is invoked via real llm.run_once with output_schema=DetailedPlanDraft on both v1 and v2.
    2) Verifies prompt context includes selected scenario, accumulated facts & constraints, version, and v1->v2 revision context.
    3) Verifies unique model-generated section bodies (non-fixture sentinels) land in plan records, MD, HTML, and confirmed 12-slide PPTX,
       while preserving revision confirmation invalidation and scenario-switch plan invalidation.
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    monkeypatch.setenv("AIDEA_FILE_DELIVERY", "inline")
    monkeypatch.delenv("PPT_SERVICE_URL", raising=False)
    monkeypatch.delenv("PPT_RENDER_MODE", raising=False)

    real_run_once = llm.run_once
    run_once_spy_calls: list[dict[str, Any]] = []

    async def spy_run_once(agent, prompt: str, *args: Any, **kwargs: Any):
        run_once_spy_calls.append({
            "agent_name": agent.name,
            "output_schema": agent.output_schema,
            "prompt": prompt,
        })
        return await real_run_once(agent, prompt, *args, **kwargs)

    monkeypatch.setattr(llm, "run_once", spy_run_once)

    plan_responder_calls: list[dict[str, Any]] = []

    def fake_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name != "plan_writer":
            return None  # delegate diagnosis / deck_writer / consult_advisor to offline fixtures without network
        ctx = _extract_plan_ctx(prompt)
        ver = ctx["version"]
        tag = "ALPHA" if ver == "v1" else "BETA"
        base_json_str, _ = mock_fixtures.plan_response(prompt)
        draft = json.loads(base_json_str)
        draft["goals"] = [
            f"【定制目标{tag}】围绕Petlibro喂食器真实买家原声建立结构化卖点提炼闭环",
            f"【次级目标{tag}】沉淀可复用的详情页首屏与复购邮件素材审核规范",
        ]
        draft["process_steps"][0] = {
            "name": f"原声采集{tag}",
            "trigger_input": f"【流程输入{tag}】由运营从独立站后台导出原始英文评价样本",
            "role": "品类运营专员",
            "review_gate": f"【门禁{tag}】人工核验隐私字段剥离完毕",
        }
        draft["ai_does"] = [
            f"【AI职责{tag}】聚合买家评论正负向主题并保留原始评价片段索引",
            "围绕高频关注点生成候选卖点改写初稿供业务团队比选",
        ]
        draft["human_does"] = [
            f"【人工职责{tag}】品牌与合规负责人逐项复核产品参数表述并签批放行",
            "决定试点上线页面范围及异常情况下的手工回退操作",
        ]
        draft["phases"][1]["goal"] = f"【阶段目标{tag}】在选定喂食器详情页跑通受控人机审校闭环"
        draft["risks"][0] = f"【风险识别{tag}】新品早期评价沉淀偏少可能影响长尾主题覆盖度"
        draft["experiment_design"] = f"【实验设计{tag}】采用选定喂食器页面上线前同口径历史基线与试点期纵向对照"
        plan_responder_calls.append({"ctx": ctx, "llm_request": llm_request})
        return json.dumps(draft, ensure_ascii=False), None

    with llm.use_mock_responder(fake_responder):
        assert llm.llm_mode() == "vertex"
        cid = "ctx-vertex-fake-plan"
        ex, st = _reach_selected_consult(cid=cid)

        # Accumulate both constraints and facts during consult before generating v1
        _step(
            ex,
            st,
            text="我们不接广告平台自动投放，我们主打智能喂食器核心产品线，后台可以导出英文买家评论",
            cid=cid,
        )
        assert any("不接广告平台自动投放" in c for c in st["consult_memory"]["constraints"])
        assert any("主打智能喂食器核心产品线" in f for f in st["consult_memory"]["facts"])

        # Generate v1 plan via production executor -> plan.create_plan_version
        p_v1 = _step(ex, st, text="请生成一份详细落地规划", cid=cid)
        assert st["stage"] == "plan" and st["current_plan_id"] == "S09-1-v1"

        # 1) Verify real llm.run_once + ADK Runner + DetailedPlanDraft schema were executed
        plan_spy_v1 = [c for c in run_once_spy_calls if c["agent_name"] == "plan_writer"]
        assert len(plan_spy_v1) == 1
        assert plan_spy_v1[0]["output_schema"] is plan.DetailedPlanDraft
        assert len(plan_responder_calls) == 1

        # 2) Verify v1 prompt context has selected scenario, accumulated facts + constraints, and v1 metadata
        ctx_v1 = plan_responder_calls[0]["ctx"]
        assert ctx_v1["version"] == "v1"
        assert ctx_v1["previous_version"] is None
        assert ctx_v1["revision_context"] is None
        assert ctx_v1["scenario"]["id"] == "S09-1"
        assert "评论挖掘" in ctx_v1["scenario"]["name"]
        assert any("不接广告平台自动投放" in c for c in ctx_v1["constraints"])
        assert any("主打智能喂食器核心产品线" in f for f in ctx_v1["facts"])
        assert any("后台可以导出英文买家评论" in f for f in ctx_v1["facts"])

        # 3) Verify unique ALPHA model outputs landed in plan record, Markdown, and HTML
        rec_v1 = st["plan_versions"][0]
        assert rec_v1["generation_status"] == "ok" and not plan.is_degraded_plan(rec_v1)
        assert rec_v1["confirmed"] is False

        p_html_v1 = _step(ex, st, text="导出 HTML", cid=cid)
        md_v1 = _files(p_v1)[0][2].decode("utf-8")
        html_v1 = _files(p_html_v1)[0][2].decode("utf-8")

        for alpha_sentinel in (
            "【定制目标ALPHA】围绕Petlibro喂食器真实买家原声建立结构化卖点提炼闭环",
            "【流程输入ALPHA】由运营从独立站后台导出原始英文评价样本",
            "【AI职责ALPHA】聚合买家评论正负向主题并保留原始评价片段索引",
            "【人工职责ALPHA】品牌与合规负责人逐项复核产品参数表述并签批放行",
            "【阶段目标ALPHA】在选定喂食器详情页跑通受控人机审校闭环",
            "【风险识别ALPHA】新品早期评价沉淀偏少可能影响长尾主题覆盖度",
            "【实验设计ALPHA】采用选定喂食器页面上线前同口径历史基线与试点期纵向对照",
        ):
            assert alpha_sentinel in md_v1, f"missing ALPHA sentinel in MD v1: {alpha_sentinel}"
            assert alpha_sentinel in html_v1, f"missing ALPHA sentinel in HTML v1: {alpha_sentinel}"
        assert rec_v1["sections"]["goals"][0].startswith("【定制目标ALPHA】")

        # Confirm v1 first, then revise in conversation -> creates unconfirmed v2 with previous_version context
        _step(ex, st, text="确认 v1", cid=cid)
        assert st["plan_versions"][0]["confirmed"] is True

        p_v2 = _step(ex, st, text="新增限制：必须由品牌合规负责人书面终审签字", cid=cid)
        assert st["current_plan_id"] == "S09-1-v2" and len(st["plan_versions"]) == 2
        assert len(plan_responder_calls) == 2

        ctx_v2 = plan_responder_calls[1]["ctx"]
        assert ctx_v2["version"] == "v2"
        assert ctx_v2["previous_version"] == "v1"
        assert ctx_v2["revision_context"]["previous_version"] == "v1"
        assert any("【定制目标ALPHA】" in g for g in ctx_v2["revision_context"]["previous_goals"])
        assert any("不接广告平台自动投放" in c for c in ctx_v2["constraints"])
        assert any("必须由品牌合规负责人书面终审签字" in c for c in ctx_v2["constraints"])
        assert "必须由品牌合规负责人书面终审签字" in ctx_v2["user_request"]

        rec_v2 = st["plan_versions"][1]
        assert rec_v2["generation_status"] == "ok"
        assert rec_v2["confirmed"] is False  # Revision invalidates confirmation on active version

        # Unconfirmed v2 blocks PPT generation even though v1 was previously confirmed
        p_ppt_blocked = _step(ex, st, text="生成 PPT", cid=cid)
        assert not _files(p_ppt_blocked) and "尚未确认" in _texts(p_ppt_blocked)

        md_v2 = _files(p_v2)[0][2].decode("utf-8")
        html_v2 = plan.render_html(rec_v2)
        for beta_sentinel in (
            "【定制目标BETA】围绕Petlibro喂食器真实买家原声建立结构化卖点提炼闭环",
            "【人工职责BETA】品牌与合规负责人逐项复核产品参数表述并签批放行",
            "【风险识别BETA】新品早期评价沉淀偏少可能影响长尾主题覆盖度",
        ):
            assert beta_sentinel in md_v2
            assert beta_sentinel in html_v2
        assert "【定制目标ALPHA】" not in md_v2

        # Confirm v2 and generate 12-slide aidea-plan-v1 PPTX -> BETA model content is rendered into slides
        _step(ex, st, text="确认 v2", cid=cid)
        assert rec_v2["confirmed"] is True
        p_ppt_ok = _step(ex, st, text="生成 PPT", cid=cid)
        ppt_files = _files(p_ppt_ok)
        assert len(ppt_files) == 1 and ppt_files[0][0].endswith("_S09-1_plan_v2.pptx")
        with zipfile.ZipFile(io.BytesIO(ppt_files[0][2])) as zf:
            slides = [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
            assert len(slides) >= 12
            core_xml = zf.read("docProps/core.xml").decode("utf-8") if "docProps/core.xml" in zf.namelist() else ""
            assert "aidea-plan-v1" in core_xml and "aidea-10p-v1" not in core_xml
            xml_blob = "".join(zf.read(n).decode("utf-8") for n in slides)
            assert "【定制目标BETA】" in xml_blob
            assert "【人工职责BETA】" in xml_blob
            assert "【风险识别BETA】" in xml_blob
            assert "必须由品牌合规负责人书面终审签字" in xml_blob

        # Switching scenario invalidates current_plan_id and blocks PPT until new scenario has a confirmed plan
        _step(ex, st, text="换成第二个场景", cid=cid)
        assert st["selected_scenario"]["id"] == "S04-3"
        assert st["current_plan_id"] is None
        p_after_switch = _step(ex, st, text="生成 PPT", cid=cid)
        assert not _files(p_after_switch) and "还没有对应的详细落地规划" in _texts(p_after_switch)


@pytest.mark.parametrize("failure_mode", ["exception", "invalid_schema_json"])
def test_plan_writer_failure_marks_degraded_draft_and_blocks_confirmation_and_ppt(monkeypatch, failure_mode):
    """Both model runtime exceptions and invalid/empty schema outputs MUST:
    - Mark the version as `generation_status == 'degraded_draft'` (`失败/降级草稿`), never a normal plan.
    - Explicitly warn in chat, Markdown, HTML, and A2UI card (`失败/降级草稿` + `不可直接确认`).
    - Keep `confirmed == False`, reject `confirm_current_plan` / `confirm_plan` / `'确认 v1'`, and block PPT generation.
    """
    monkeypatch.setenv("AIDEA_LLM_MODE", "vertex")
    monkeypatch.setenv("AIDEA_FILE_DELIVERY", "inline")

    real_run_once = llm.run_once
    plan_writer_attempts = 0

    async def spy_run_once(agent, prompt: str, *args: Any, **kwargs: Any):
        nonlocal plan_writer_attempts
        if agent.name == "plan_writer":
            plan_writer_attempts += 1
        return await real_run_once(agent, prompt, *args, **kwargs)

    monkeypatch.setattr(llm, "run_once", spy_run_once)

    def broken_responder(agent_name: str, prompt: str, llm_request: Any):
        if agent_name != "plan_writer":
            return None
        if failure_mode == "exception":
            raise RuntimeError("simulated model outage")
        return '{"goals": []}', None

    with llm.use_mock_responder(broken_responder):
        cid = f"ctx-degraded-{failure_mode}"
        ex, st = _reach_selected_consult(cid=cid)
        _step(ex, st, text="我们不接广告平台自动投放", cid=cid)

        p_deg = _step(ex, st, text="给我出一份详细落地规划", cid=cid)
        assert plan_writer_attempts == 1
        assert st["current_plan_id"] == "S09-1-v1"

        rec = st["plan_versions"][0]
        assert rec["generation_status"] == "degraded_draft"
        assert plan.is_degraded_plan(rec) is True
        assert rec["confirmed"] is False
        assert rec["deck"] is None

        # Chat overview, A2UI card, Markdown, and HTML must all explicitly surface 失败/降级草稿 (not normal 待你确认)
        chat_txt = _texts(p_deg)
        card_blob = _all_blob(p_deg)
        md_txt = _files(p_deg)[0][2].decode("utf-8")
        html_txt = plan.render_html(rec)

        assert "失败/降级草稿" in chat_txt and "不可直接确认" in chat_txt
        assert "待你确认" not in chat_txt
        assert "失败/降级草稿" in card_blob
        assert "失败/降级草稿" in md_txt and "不可直接确认" in md_txt
        assert "失败/降级草稿" in html_txt and "不可直接确认" in html_txt

        # Direct function gate: confirm_current_plan refuses degraded draft
        conf_rec, conf_status = plan.confirm_current_plan(st)
        assert conf_status == "degraded"
        assert conf_rec["confirmed"] is False

        # Executor confirmation gates (both text and button) refuse confirmation
        p_conf_txt = _step(ex, st, text="确认 v1", cid=cid)
        assert "失败/降级草稿" in _texts(p_conf_txt) and "不可直接确认" in _texts(p_conf_txt)
        assert rec["confirmed"] is False

        p_conf_btn = _step(ex, st, "confirm_plan", {"plan_id": "S09-1-v1"}, cid=cid)
        assert "失败/降级草稿" in _texts(p_conf_btn)
        assert rec["confirmed"] is False

        # Executor PPT gates (both text and button) block PPT rendering and emit zero files
        p_ppt_txt = _step(ex, st, text="生成 PPT", cid=cid)
        assert "失败/降级草稿" in _texts(p_ppt_txt)
        assert not _files(p_ppt_txt) and st["stage"] == "plan"

        p_ppt_btn = _step(ex, st, "generate_ppt", {"plan_id": "S09-1-v1"}, cid=cid)
        assert "失败/降级草稿" in _texts(p_ppt_btn)
        assert not _files(p_ppt_btn) and st["stage"] == "plan"

        # Low-level _deliver_plan_ppt invariant also rejects degraded drafts even if called directly
        with pytest.raises(ppt_client.PptRenderError) as exc_info:
            asyncio.run(ex._deliver_plan_ppt(st, rec, _Up(), _Task(cid=cid)))
        assert exc_info.value.code == "degraded_plan"


def test_restart_drops_ppt_cache_so_reused_plan_id_cannot_return_the_previous_brand(monkeypatch):
    cid = "ctx-ppt-cache-restart"
    executor._drop_ppt_cache(cid)
    renders: list[bytes] = []

    def fake_deck(plan_rec, st=None):
        return {"meta": {"template": "aidea-plan-v1", "plan_id": plan_rec["plan_id"], "brand": plan_rec["brand"]}}

    async def fake_render(deck):
        blob = f"pptx-{deck['meta']['brand']}".encode()
        renders.append(blob)
        return blob, {"mode": "test"}

    monkeypatch.setattr(plan, "build_plan_deck", fake_deck)
    monkeypatch.setattr(ppt_client, "render", fake_render)
    ex = executor.AideaExecutor(None)
    task = _Task(cid=cid)

    def rec(brand: str, site: str) -> dict:
        return {
            "plan_id": "S09-1-v1",
            "version": "v1",
            "scenario_id": "S09-1",
            "scenario_name": "评论挖掘",
            "brand": brand,
            "site_host": site,
            "confirmed": True,
            "generation_status": "ok",
        }

    st = state.new_state()
    first = asyncio.run(ex._deliver_plan_ppt(st, rec("Petlibro", "petlibro.com"), _Up(), task))
    asyncio.run(ex._deliver_plan_ppt(st, rec("Petlibro", "petlibro.com"), _Up(), task))
    assert renders == [b"pptx-Petlibro"]

    restarted = state.new_state()
    _step(ex, restarted, "restart", cid=cid)
    assert not any(k[0] == cid and v == b"pptx-Petlibro" for k, v in executor._PPT_MEM_CACHE.items())

    second = asyncio.run(ex._deliver_plan_ppt(restarted, rec("Allbirds", "allbirds.com"), _Up(), task))
    assert renders == [b"pptx-Petlibro", b"pptx-Allbirds"]

    def _pptx(parts) -> tuple[bytes, str]:
        file_part = next(p.root.file for p in parts if isinstance(p.root, FilePart))
        return base64.b64decode(file_part.bytes), file_part.name

    first_bytes, first_name = _pptx(first)
    second_bytes, second_name = _pptx(second)
    assert first_bytes == b"pptx-Petlibro" and "Petlibro" in first_name
    assert second_bytes == b"pptx-Allbirds" and "Allbirds" in second_name and "Petlibro" not in second_name
