"""Round 16 regressions for plain-text normalization of plan note fields (P5 guardrail, P8 timeline,
P10 budget, P11 KPI), idempotent repeated confirm/export without stacked Markdown markers,
and exclusive title vs `sample_label` badge geometry on content & cover slides.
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

EMU_PER_INCH = 914400.0
XML_NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}


def _make_base_plan_record(*, confirmed: bool = False, sample_label: str | None = None) -> tuple[dict, dict]:
    st = state.new_state()
    st["site_url"] = "https://shop-generic.example/"
    st["answers"] = {"pain1": "D", "pain2": "E", "goal": "C"}
    st["selected_scenario"] = {
        "id": "S09-1",
        "name": "评论挖掘：卖点与差评主题",
        "l1_name": "客户之声洞察",
        "quad": "快赢",
        "readiness": "可直接启动",
    }
    sec = copy.deepcopy(plan._deterministic_plan_sections(st))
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
        "constraints_snapshot": ["所有对外内容必须经人工终审"],
        "sections": sec,
    }
    if sample_label:
        rec["sample_label"] = sample_label
    st["plan_versions"] = [rec]
    st["current_plan_id"] = rec["plan_id"]
    st["stage"] = "plan"
    return st, rec


def _extract_slide_shapes(pptx_bytes: bytes) -> list[list[dict]]:
    """Return per-slide shape geometry in inches: `[{'text': str, 'x': float, 'y': float, 'w': float, 'h': float}, ...]`."""
    slides_out: list[list[dict]] = []
    with zipfile.ZipFile(io.BytesIO(pptx_bytes)) as zf:
        slide_names = sorted(
            (n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)),
            key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)),  # type: ignore[union-attr]
        )
        for sf in slide_names:
            root = ET.fromstring(zf.read(sf).decode("utf-8"))
            shapes: list[dict] = []
            for sp in root.findall(".//p:sp", XML_NS):
                xfrm = sp.find(".//p:spPr/a:xfrm", XML_NS)
                if xfrm is None:
                    continue
                off = xfrm.find("a:off", XML_NS)
                ext = xfrm.find("a:ext", XML_NS)
                if off is None or ext is None:
                    continue
                x_in = int(off.attrib.get("x", "0")) / EMU_PER_INCH
                y_in = int(off.attrib.get("y", "0")) / EMU_PER_INCH
                w_in = int(ext.attrib.get("cx", "0")) / EMU_PER_INCH
                h_in = int(ext.attrib.get("cy", "0")) / EMU_PER_INCH
                text = "".join(t.text for t in sp.findall(".//a:t", XML_NS) if t.text)
                shapes.append({"text": text, "x": x_in, "y": y_in, "w": w_in, "h": h_in})
            slides_out.append(shapes)
    return slides_out


def _boxes_overlap_2d(a: dict, b: dict, eps: float = 1e-4) -> bool:
    ax2, ay2 = a["x"] + a["w"], a["y"] + a["h"]
    bx2, by2 = b["x"] + b["w"], b["y"] + b["h"]
    return (a["x"] < bx2 - eps) and (ax2 > b["x"] + eps) and (a["y"] < by2 - eps) and (ay2 > b["y"] + eps)


def test_polluted_notes_stripped_across_md_html_deck_and_idempotent_confirm():
    """Polluted `guardrail_note` (`> **> **…****`), `timeline_placeholder` with trailing `### 阶段 1…`,
    `budget_placeholder` with `- **…**`, and `kpi_placeholder` with trailing `| 观察指标 | … |` table header:
    1) Keep semantic 控制底线 / 待确认 prose in MD, HTML, deck JSON, and rendered PPTX.
    2) Never emit stacked `> **> **`, `****`, raw `### 阶段` inside the timeline note, or bare pipe table headers inside KPI note.
    3) Re-rendering / re-confirming twice (including feeding rendered MD lines back into sections) is strictly idempotent.
    """
    st, rec = _make_base_plan_record(confirmed=False)
    sec = rec["sections"]

    sec["human_ai_split"]["guardrail_note"] = (
        "> **> **AI 仅负责脱敏资料归纳与初稿辅助，所有对外发布、页面修改及规则上线必须经人工审核确认，"
        "广告投放与预算调整绝不自动执行。****"
    )
    sec["phases_and_dependencies"]["timeline_placeholder"] = (
        "- **排期与工期：待确认（需结合团队排期、样本整理进度与内部审批节奏核定，本规划不预设固定周数或工期数字）\n\n"
        "### 阶段 1：准备与数据就绪**"
    )
    sec["delivery_and_acceptance"]["budget_placeholder"] = (
        "- **预算与资源投入：待确认（涉及内部人力工时分配、模型调用配额或外部工具采购费用，均需由客户按内部预算口径核定）**"
    )
    sec["measurement_and_experiments"]["kpi_placeholder"] = (
        "- **具体 KPI 目标值：待确认（需在试点启动前读取历史基线数据并结合业务阶段由客户设定，本规划绝不编造目标百分比或提升幅度）\n\n"
        "| 观察指标 | 期望方向 | 实验与对照方式 | 业务关联说明 |**\n"
        "|---|---|---|---|"
    )

    md1 = plan.render_markdown(rec)
    html1 = plan.render_html(rec)
    deck1 = plan.build_plan_deck(rec, st)

    # 1) Deck JSON fields are clean plain text with 待确认 / 控制底线 meaning preserved
    assert deck1["human_ai"]["guardrail_note"].startswith("AI 仅负责脱敏资料归纳与初稿辅助")
    assert ">" not in deck1["human_ai"]["guardrail_note"]
    assert "**" not in deck1["human_ai"]["guardrail_note"]

    assert "待确认" in deck1["phases"]["timeline_note"]
    assert "###" not in deck1["phases"]["timeline_note"]
    assert "阶段 1" not in deck1["phases"]["timeline_note"]
    assert "**" not in deck1["phases"]["timeline_note"]

    assert "待确认" in deck1["delivery_acceptance"]["budget_note"]
    assert "**" not in deck1["delivery_acceptance"]["budget_note"]

    assert "待确认" in deck1["measurement"]["kpi_note"]
    assert "|" not in deck1["measurement"]["kpi_note"]
    assert "观察指标" not in deck1["measurement"]["kpi_note"]
    assert "**" not in deck1["measurement"]["kpi_note"]

    # 2) Markdown has single clean wrappers, no stacked `> **> **`, no unclosed multiline `**`, no duplicate heading/table header
    assert "> **> **" not in md1
    assert "****" not in md1
    assert "> **AI 仅负责脱敏资料归纳与初稿辅助" in md1
    assert "### 阶段 1：准备与数据就绪**" not in md1
    assert "| 观察指标 | 期望方向 | 实验与对照方式 | 业务关联说明 |**" not in md1
    assert md1.count("| 观察指标 | 期望方向 | 实验与对照方式 | 业务关联说明 |") == 1

    # 3) HTML note divs have zero leaked Markdown syntax
    for note_body in re.findall(r'<div class="note">(.*?)</div>', html1, flags=re.S):
        assert "&gt; **" not in note_body and "> **" not in note_body
        assert "**" not in note_body
        assert "###" not in note_body
        assert "| 观察指标 |" not in note_body

    # 4) Idempotency: render twice + simulate re-reading MD wrapped lines on confirm + confirm twice
    md2 = plan.render_markdown(rec)
    assert md2 == md1

    # Even if an external confirm path re-reads the wrapped MD lines back into sections:
    guard_md_line = next(ln for ln in md2.splitlines() if ln.startswith("> **AI 仅负责"))
    timeline_md_line = next(ln for ln in md2.splitlines() if ln.startswith("- **排期与工期："))
    kpi_md_line = next(ln for ln in md2.splitlines() if ln.startswith("- **具体 KPI 目标值："))
    sec["human_ai_split"]["guardrail_note"] = guard_md_line
    sec["phases_and_dependencies"]["timeline_placeholder"] = timeline_md_line
    sec["measurement_and_experiments"]["kpi_placeholder"] = kpi_md_line

    confirmed_rec, status = plan.confirm_current_plan(st, now=1_700_000_200.0)
    assert status == "ok" and confirmed_rec is not None
    confirmed_rec_again, status2 = plan.confirm_current_plan(st, now=1_700_000_300.0)
    assert status2 == "ok" and confirmed_rec_again is not None

    md_conf = confirmed_rec_again["markdown"]
    assert "> **> **" not in md_conf
    assert "****" not in md_conf
    assert confirmed_rec_again["deck"]["human_ai"]["guardrail_note"] == deck1["human_ai"]["guardrail_note"]
    assert confirmed_rec_again["deck"]["phases"]["timeline_note"] == deck1["phases"]["timeline_note"]
    assert confirmed_rec_again["deck"]["measurement"]["kpi_note"] == deck1["measurement"]["kpi_note"]


def test_heading_or_table_only_note_falls_back_to_pending_confirmation_prose():
    """Never treat a bare ATX heading or Markdown table header as timeline, budget, or KPI content."""
    tl = plan.normalize_plain_note("### 阶段 1：准备与数据就绪", plan.DEFAULT_TIMELINE_NOTE)
    bd = plan.normalize_plain_note("## 10. 交付与验收", plan.DEFAULT_BUDGET_NOTE)
    kp = plan.normalize_plain_note("| 观察指标 | 期望方向 | 实验与对照方式 | 业务关联说明 |", plan.DEFAULT_KPI_NOTE)

    assert "待确认" in tl and "阶段 1" not in tl and "###" not in tl
    assert "待确认" in bd and "##" not in bd
    assert "待确认" in kp and "|" not in kp and "观察指标" not in kp


def test_renderer_defense_in_depth_strips_polluted_bars_in_pptx():
    """Even if a pre-built deck JSON with polluted note strings is sent directly to `ppt_service/render.cjs`,
    rendered PPTX slides strip `> **`, `### 阶段…`, and `| 观察指标 | … |` from visible callout bars.
    """
    _, rec = _make_base_plan_record(confirmed=True)
    deck = plan.build_plan_deck(rec)
    deck["human_ai"]["guardrail_note"] = "> **> **AI 仅负责初稿辅助，人工终审后方可发布。****"
    deck["phases"]["timeline_note"] = "- **排期与工期：待确认\n### 阶段 1：准备与数据就绪**"
    deck["delivery_acceptance"]["budget_note"] = "- **预算与资源投入：待确认**"
    deck["measurement"]["kpi_note"] = "- **具体 KPI 目标值：待确认\n| 观察指标 | 期望方向 | 实验与对照方式 | 业务关联说明 |**"

    pptx_bytes, _ = asyncio.run(ppt_client.render(deck))
    slides = _extract_slide_shapes(pptx_bytes)
    all_runs = "\n".join(sh["text"] for sl in slides for sh in sl if sh["text"])

    assert "> **" not in all_runs
    assert "****" not in all_runs
    assert "### 阶段" not in all_runs
    assert "| 观察指标 |" not in all_runs
    assert "AI 仅负责初稿辅助，人工终审后方可发布。" in all_runs
    assert "排期与工期：待确认" in all_runs
    assert "具体 KPI 目标值：待确认" in all_runs


def test_sample_label_exclusive_title_badge_geometry_and_unlabeled_full_width():
    """Unlabeled client decks omit `sample_label` and preserve the 12.0-inch full-width title box.
    When `sample_label` is set (e.g. '虚构案例'), every content slide shrinks the title/subtitle x-range so
    `title_right <= badge_left` with a clean gap and zero 2D bounding-box intersections on any slide (including cover).
    """
    # 1) Unlabeled deck: no sample_label, full-width 12.0" title preserved on slides 2..N
    _, clean_rec = _make_base_plan_record(confirmed=True, sample_label=None)
    clean_deck = plan.build_plan_deck(clean_rec)
    assert "sample_label" not in clean_deck["meta"]

    clean_pptx, _ = asyncio.run(ppt_client.render(clean_deck))
    clean_slides = _extract_slide_shapes(clean_pptx)
    assert len(clean_slides) >= 12
    for slide_idx, shapes in enumerate(clean_slides[1:], start=2):
        title_shape = next(sh for sh in shapes if abs(sh["x"] - 0.62) < 0.05 and abs(sh["y"] - 0.42) < 0.05)
        assert abs(title_shape["w"] - 12.0) < 0.02, f"Unlabeled slide {slide_idx} titleW changed: {title_shape['w']}"

    # 2) Labeled test deck (`sample_label='虚构案例'`): exclusive x-ranges on slides 2..N and zero 2D overlap on slide 1..N
    _, labeled_rec = _make_base_plan_record(confirmed=True, sample_label="虚构案例")
    labeled_deck = plan.build_plan_deck(labeled_rec)
    assert labeled_deck["meta"]["sample_label"] == "虚构案例"

    labeled_pptx, _ = asyncio.run(ppt_client.render(labeled_deck))
    labeled_slides = _extract_slide_shapes(labeled_pptx)
    assert len(labeled_slides) >= 12

    # Cover (slide 1): badge at y=0.8 must not intersect cover title box
    cover_shapes = labeled_slides[0]
    cover_title = next(sh for sh in cover_shapes if labeled_deck["cover"]["title"][:6] in sh["text"])
    cover_badges = [sh for sh in cover_shapes if sh["x"] >= 9.9 and sh["y"] <= 1.2]
    assert any("虚构案例" in sh["text"] for sh in cover_badges)
    for b_sh in cover_badges:
        assert not _boxes_overlap_2d(cover_title, b_sh), f"Cover title overlaps sample badge: {cover_title} vs {b_sh}"

    # Content slides (slides 2..N): title right edge <= badge left edge (with gap), zero 2D overlap
    for slide_idx, shapes in enumerate(labeled_slides[1:], start=2):
        title_shape = next(sh for sh in shapes if abs(sh["x"] - 0.62) < 0.05 and abs(sh["y"] - 0.42) < 0.05)
        # Pill emits both a roundRect container (x=10.0, w=2.7) and centered label text (x=10.1, w=2.5)
        badge_shapes = [sh for sh in shapes if sh["x"] >= 9.9 and sh["y"] < 0.8]
        assert any("虚构案例" in sh["text"] for sh in badge_shapes), f"Missing badge on slide {slide_idx}"
        min_badge_left = min(sh["x"] for sh in badge_shapes)
        title_right = title_shape["x"] + title_shape["w"]
        assert title_right <= min_badge_left - 0.15, (
            f"Slide {slide_idx} title right ({title_right:.2f}) must stay left of badge ({min_badge_left:.2f})"
        )
        for b_sh in badge_shapes:
            assert not _boxes_overlap_2d(title_shape, b_sh), f"Slide {slide_idx} overlap: {title_shape} vs {b_sh}"
