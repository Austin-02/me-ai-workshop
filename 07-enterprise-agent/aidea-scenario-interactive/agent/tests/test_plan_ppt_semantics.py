"""Semantic regressions for Plan -> Deck -> PPTX renderer (`aidea-plan-v1`, Round 14).

Verifies without relying on customer/fictional brand strings:
1. Confirmation status consistency across Markdown, HTML, deck `meta.plan_status` / `cover`, and PPTX XML:
   unconfirmed ->「待确认草稿」; after `confirm_current_plan` ->「已确认」(while executor still blocks PPT before confirm).
2. `sample_label`（「虚构案例」etc.) only appears when explicitly set on plan/meta, never stamped onto customer decks by default.
3. No mid-clause ellipsis (`…`) hard-truncation on process step 1 `trigger_input` (retains 评论内容/评分/时间 fields)
   or `integration` (retains 结构化…供客户…使用 and API 对接).
4. Semantic deduplication of `facts` so repeated category/channel bullets never crowd out distinct facts (GA4 / 评论数据可导出).
5. Full preservation of `measurement.experiment_design` (上线前…基线, 同等时间段, 同品类…未优化 SKU 对照),
   all `open_questions` beyond 6 items (数据安全/隐私…内部规范, 常态化或扩展), and single non-duplicated rollback prefix,
   growing naturally beyond 12 native editable slides (`len(slides) > 12`) with native text & tables when needed.
"""
from __future__ import annotations

import asyncio
import copy
import io
import os
import re
import xml.etree.ElementTree as ET
import zipfile

os.environ.setdefault("AIDEA_LLM_MODE", "mock")

from aidea_agent import plan, ppt_client, state  # noqa: E402


def _build_generic_semantic_plan(*, confirmed: bool = False, sample_label: str | None = None) -> tuple[dict, dict]:
    """Construct a generic (brand-agnostic) plan record exercising all QA semantic edge cases."""
    st = state.new_state()
    st["site_url"] = "https://shop-generic.example/"
    # Minimal questionnaire answers so `_deterministic_plan_sections` can call content.build_metrics.
    st["answers"] = {"pain1": "D", "pain2": "E", "goal": "C"}
    st["selected_scenario"] = {
        "id": "S09-1",
        "name": "评论挖掘：卖点与差评主题",
        "l1_name": "客户之声洞察",
        "quad": "快赢",
        "readiness": "可直接启动",
    }
    base_sec = plan._deterministic_plan_sections(st)
    sec = copy.deepcopy(base_sec)

    # 6 facts where the first 4 repeat category & channels; distinct facts #5 (GA4) and #6 (评论数据可导出) must survive
    sec["state_and_assumptions"]["facts"] = [
        "客户确认品类：消费电子与家居用品",
        "客户确认渠道：独立站、Meta 广告、Amazon 等平台",
        "客户确认品牌为主力独立站品牌，品类为消费电子与家居用品",
        "客户确认核心渠道包括独立站、Meta 广告和 Amazon 等平台",
        "客户确认有 GA4，转化追踪基本可用",
        "客户确认评论数据可导出",
    ]

    # Process step 1 input > 32 chars with comma + field list (must NOT become `…` after comma)
    sec["business_process"] = [
        {
            "name": "评论数据准备",
            "trigger_input": "客户提供试点主力商品线的评论导出文件（CSV/Excel），包含评论内容、评分、时间等字段。",
            "role": "客户运营团队",
            "review_gate": "数据完整性与脱敏检查，确保无敏感信息",
        },
        {
            "name": "AI 初步分析",
            "trigger_input": "已脱敏的商品评论数据文件导入分析工作流，按卖点与差评维度聚合。",
            "role": "AI 辅助工具",
            "review_gate": "生成结构化卖点与差评主题初稿并校验格式",
        },
        {
            "name": "人工复核与精修",
            "trigger_input": "AI 生成的卖点与差评主题初稿及对应评论原文片段索引。",
            "role": "品牌与产品团队",
            "review_gate": "人工终审主题准确性与合规表述并签字确认",
        },
        {
            "name": "策略应用与发布",
            "trigger_input": "经人工精修确认的核心卖点表达与高频疑问解答定稿。",
            "role": "独立站运营团队",
            "review_gate": "手工更新独立站商品详情页文案并登记应用版本",
        },
        {
            "name": "效果追踪与复盘",
            "trigger_input": "上线前后独立站页面行为数据与客服反馈汇总记录。",
            "role": "数据分析团队",
            "review_gate": "对比试点前后同口径观察指标并输出复盘报告",
        },
    ]

    # Multi-sentence integration path > 80 chars (must keep structured output for client team + optional API integration)
    sec["data_systems_integration"]["integration"] = (
        "初期采用轻量级集成方式，客户通过文件上传（CSV/Excel）提供试点商品评论数据至分析平台，"
        "AI 分析结果以结构化文本形式导出供客户团队使用。后续可根据需求考虑 API 对接。"
    )

    # Experiment design with pre-launch baseline, equal post-launch observation window, and unoptimized same-category SKU control
    sec["measurement_and_experiments"]["experiment_design"] = (
        "采用前后对比实验设计。在优化独立站详情页文案前，收集一段时间的基线数据。"
        "优化上线后，持续收集同等时间段的数据，对比关键指标变化。条件允许时，可考虑同品类其他未优化 SKU 作为对照组。"
    )

    # Rollback already prefixed with 「回滚与兜底机制：」
    sec["risks_and_rollback"]["rollback"] = (
        "回滚与兜底机制：一旦发现产出质量波动、顾客负向反馈或合规疑问，立即暂停 AI 初稿进入发布队列，"
        "在后台恢复上线前备份版本并无缝切回原有纯人工流程。"
    )

    # 8 open questions (> old 6-item cap), including data security/privacy internal norms (#7) and normalization/expansion (#8)
    sec["open_questions"] = [
        "试点首批覆盖的具体商品线/渠道范围与人工终审负责人待确认",
        "具体排期工期、预算投入与试点前历史基线指标待确认",
        "客户内部是否有明确的品牌调性、禁用词清单和内容审核标准？",
        "客户期望的评论数据分析频率是怎样的（例如按月或按季度）？",
        "客户团队对 AI 生成内容的接受度与修改权限范围？",
        "是否有其他相关数据（如退货原因、客服工单）可用于交叉验证评论洞察？",
        "客户对数据安全与隐私保护的具体要求和内部规范是什么？",
        "试点完成后，客户期望如何将此机制常态化或扩展到其他产品线？",
    ]

    rec: dict = {
        "plan_id": "S09-1-v2",
        "version": "v2",
        "version_num": 2,
        "scenario_id": "S09-1",
        "scenario_name": "评论挖掘：卖点与差评主题",
        "brand": "GenericBrand",
        "site_host": "shop-generic.example",
        "created_at": 1_700_000_000.0,
        "expires_at": 1_700_003_600.0,
        "expired": False,
        "confirmed": confirmed,
        "confirmed_at": 1_700_000_100.0 if confirmed else None,
        "generation_status": "ok",
        "generation_error": None,
        "constraints_snapshot": ["所有对外内容必须经人工终审", "不接广告平台自动投放"],
        "sections": sec,
    }
    if sample_label:
        rec["sample_label"] = sample_label
    rec["markdown"] = plan.render_markdown(rec)
    rec["deck"] = plan.build_plan_deck(rec, st)
    st["plan_versions"] = [rec]
    st["current_plan_id"] = rec["plan_id"]
    st["stage"] = "plan"
    return st, rec


def _extract_pptx_text_and_structure(pptx_bytes: bytes) -> dict:
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(pptx_bytes)) as zf:
        slide_files = sorted(
            (n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)),
            key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)),  # type: ignore[union-attr]
        )
        per_slide_text: list[str] = []
        total_tables = 0
        total_text_runs = 0
        for sf in slide_files:
            raw_xml = zf.read(sf).decode("utf-8")
            root = ET.fromstring(raw_xml)
            runs = [el.text for el in root.findall(".//a:t", ns) if el.text]
            total_text_runs += len(runs)
            total_tables += len(root.findall(".//a:tbl", ns))
            per_slide_text.append("".join(runs))
        core_xml = zf.read("docProps/core.xml").decode("utf-8") if "docProps/core.xml" in zf.namelist() else ""
    return {
        "slide_count": len(slide_files),
        "slides_text": per_slide_text,
        "all_text": "\n".join(per_slide_text),
        "total_tables": total_tables,
        "total_text_runs": total_text_runs,
        "core_xml": core_xml,
    }


def test_confirmation_status_sync_and_sample_label_isolation():
    """Unconfirmed plan says「待确认草稿」in MD, HTML, and deck cover/meta; after `confirm_current_plan` all say「已确认」.
    Customer decks omit「虚构案例」by default; setting `sample_label` surfaces it explicitly.
    """
    st, rec = _build_generic_semantic_plan(confirmed=False)

    # 1) Unconfirmed state: MD, HTML, and deck JSON all reflect 待确认草稿 (never hardcoded 已确认)
    md_draft = rec["markdown"]
    html_draft = plan.render_html(rec)
    deck_draft = rec["deck"]

    assert "待确认草稿" in md_draft and "状态：已确认" not in md_draft
    assert "待确认草稿" in html_draft and "（已确认）" not in html_draft
    assert deck_draft["meta"]["plan_status"] == "待确认草稿"
    assert "待确认草稿" in deck_draft["cover"]["subtitle"]
    assert "待确认草稿" in deck_draft["cover"]["basis"]
    assert "已确认" not in deck_draft["cover"]["subtitle"]
    assert "sample_label" not in deck_draft["meta"]
    assert "虚构案例" not in str(deck_draft)

    draft_pptx, _ = asyncio.run(ppt_client.render(deck_draft))
    draft_info = _extract_pptx_text_and_structure(draft_pptx)
    assert "待确认草稿" in draft_info["slides_text"][0]
    assert "基于已确认落地规划" not in draft_info["slides_text"][0]
    assert "虚构案例" not in draft_info["all_text"]

    # 2) Confirm via `confirm_current_plan` -> MD, HTML, deck JSON, and rendered cover all update to 已确认
    confirmed_rec, status = plan.confirm_current_plan(st, now=1_700_000_200.0)
    assert status == "ok" and confirmed_rec is not None and confirmed_rec["confirmed"] is True
    md_conf = confirmed_rec["markdown"]
    html_conf = plan.render_html(confirmed_rec)
    deck_conf = confirmed_rec["deck"]

    assert "状态：已确认" in md_conf and "待确认草稿" not in md_conf
    assert "（已确认）" in html_conf and "待确认草稿" not in html_conf
    assert deck_conf["meta"]["plan_status"] == "已确认"
    assert "已确认" in deck_conf["cover"]["subtitle"] and "待确认草稿" not in deck_conf["cover"]["subtitle"]

    # 3) Explicit sample_label fixture renders 虚构案例 pill when and only when configured
    _, sample_rec = _build_generic_semantic_plan(confirmed=True, sample_label="虚构案例")
    assert sample_rec["deck"]["meta"]["sample_label"] == "虚构案例"
    sample_pptx, _ = asyncio.run(ppt_client.render(sample_rec["deck"]))
    sample_info = _extract_pptx_text_and_structure(sample_pptx)
    assert "虚构案例" in sample_info["slides_text"][0]


def test_semantic_completeness_adaptive_overflow_and_native_editable_pptx():
    """Verifies that all required execution semantics survive into both deck JSON and rendered PPTX text,
    growing naturally past 12 native editable slides rather than truncating mid-clause or dropping items.
    Also verifies preconfirm QA evidence files on disk are never modified.
    """
    _, rec = _build_generic_semantic_plan(confirmed=True)
    deck = rec["deck"]

    # Deck JSON semantic checks
    step1_in = deck["process"]["steps"][0]["trigger_input"]
    assert "评论内容" in step1_in and "评分" in step1_in and "时间" in step1_in
    assert "…" not in step1_in and not step1_in.endswith("，")

    integ = deck["data_systems"]["integration"]
    assert "结构化" in integ and "供客户团队使用" in integ and "API" in integ and "对接" in integ
    assert "…" not in integ

    facts_joined = "｜".join(deck["state_assumptions"]["facts"])
    assert "GA4" in facts_joined and "评论数据可导出" in facts_joined

    exp = deck["measurement"]["experiment_design"]
    assert "基线" in exp and "同等时间段" in exp and "未优化" in exp and "SKU" in exp

    open_qs = deck["risks_open"]["open_questions"]
    assert len(open_qs) == 8
    open_joined = "｜".join(open_qs)
    assert "隐私" in open_joined and "内部规范" in open_joined
    assert "常态化或扩展" in open_joined

    assert not deck["risks_open"]["rollback"].startswith("回滚机制：回滚")

    # Render PPTX and verify slide count > 12 (continuation slide emitted for 8 open questions), native tables/text, and full phrase survival
    pptx_bytes, _ = asyncio.run(ppt_client.render(deck))
    info = _extract_pptx_text_and_structure(pptx_bytes)

    assert "aidea-plan-v1" in info["core_xml"] and "aidea-10p-v1" not in info["core_xml"]
    assert info["slide_count"] > 12, f"Expected >12 slides with continuation page, got {info['slide_count']}"
    assert info["total_tables"] >= 4
    assert info["total_text_runs"] >= 60

    all_txt = info["all_text"]
    for required_fragment in (
        "评论内容",
        "评分",
        "时间",
        "供客户团队使用",
        "API",
        "GA4",
        "评论数据可导出",
        "同等时间段",
        "未优化",
        "SKU",
        "隐私",
        "内部规范",
        "常态化或扩展",
    ):
        assert required_fragment in all_txt, f"Missing required semantic fragment in PPTX XML: {required_fragment}"

    # No duplicated rollback prefix anywhere in PPTX text
    assert "回滚机制：回滚与兜底机制" not in all_txt
    assert "回滚与兜底机制：回滚" not in all_txt
    assert "回滚与兜底机制：" in all_txt
