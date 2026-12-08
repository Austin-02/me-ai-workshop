"""Non-scoring unit tests: guards, evidence rules (mock Petlibro), A2UI forms vs. the official GE catalog,
deck assembly vs. the deck schema for T1–T5 + Petlibro, schema copy parity."""
import asyncio
import re
import filecmp
import json
import os

import jsonschema
import pytest

os.environ.setdefault("AIDEA_LLM_MODE", "mock")
from aidea_agent import content, diagnosis, guards, scoring, ui  # noqa: E402
from aidea_agent.options import ASSETS  # noqa: E402
from tests.test_scoring import CASES, PETLIBRO  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_AGENT = os.path.join(HERE, "..", "aidea_agent", "data", "aidea_deck_v1.schema.json")
SCHEMA_PPT = os.path.join(HERE, "..", "..", "ppt_service", "schema", "aidea_deck_v1.schema.json")
PLAN_SCHEMA_AGENT = os.path.join(HERE, "..", "aidea_agent", "data", "aidea_plan_deck_v1.schema.json")
PLAN_SCHEMA_PPT = os.path.join(HERE, "..", "..", "ppt_service", "schema", "aidea_plan_deck_v1.schema.json")


# ---------- guards ----------
@pytest.mark.parametrize("raw,ok", [("petlibro.com", "https://petlibro.com/"), ("https://www.petlibro.com/x?y=1", "https://www.petlibro.com/x/"),
                                     ("http://127.0.0.1", None), ("http://localhost:8080", None), ("http://10.0.0.1", None),
                                     ("file:///etc/passwd", None), ("没有", None)])
def test_normalize_url(raw, ok):
    got = guards.normalize_url(raw)
    assert (got is None) if ok is None else got.rstrip("/") + "/" == ok


def test_same_site_and_numbers_and_sensitive():
    assert guards.same_site("https://shop.petlibro.com/a", "https://petlibro.com/")
    assert not guards.same_site("https://petlibro.com.evil.example/a", "https://petlibro.com/")
    assert guards.number_violations("转化率提升 30%")
    assert guards.number_violations("提升三成")
    assert not guards.number_violations("用 GA4 看漏斗")
    txt, hit = guards.strip_sensitive("联系 a@b.com 或 13800138000，年营收 5000 万")
    assert hit and "a@b.com" not in txt and "13800138000" not in txt
    assert guards.cta_violations("欢迎联系我们预约演示")


# ---------- diagnosis evidence rules (mock fixture) ----------
def test_petlibro_mock_evidence_rules():
    d = asyncio.run(diagnosis.diagnose("https://petlibro.com/")).to_dict()
    st = {i["no"]: i["status"] for i in d["items"]}
    assert d["mode"] == "mock"
    assert st[3] == "需客户确认"  # homepage-only source
    assert st[6] == "需客户确认"  # contains 推断
    assert st[1] == st[4] == "来自官网"


def test_unknown_site_mock_all_missing():
    d = asyncio.run(diagnosis.diagnose("https://plainbox-home.example/")).to_dict()
    assert all(i["status"] == "未获取到" for i in d["items"])
    assert d["access_issue"] == "no_official_source"


def test_rule_status_comes_from_grounding():
    raw = {"items": [{"no": 1, "observation": "宠物用品", "source_url": "https://petlibro.com/collections/all"},
                     {"no": 2, "observation": "美国", "source_url": "https://petlibro.com/pages/ship"},
                     {"no": 3, "observation": "有博客", "source_url": "https://petlibro.com/blogs"},
                     {"no": 4, "observation": "退货政策", "source_url": "https://petlibro.com/pages/returns"}]}
    sup = {1: ["https://other.example/p"], 2: ["https://uk.petlibro.com/pages/ship"], 3: ["https://petlibro.com/"]}
    a = {i.no: i for i in diagnosis.apply_evidence_rules(raw, "https://petlibro.com/", sup)}
    assert a[1].status == "未获取到" and a[1].note == "来源不是客户官网" and a[1].observation == "" and a[1].source_url == ""
    assert a[2].status == "来自官网" and a[2].source_url == "https://uk.petlibro.com/pages/ship"
    assert a[3].status == "需客户确认" and a[3].note == "只有首页支持"
    assert a[4].status == "需客户确认" and a[4].note == "无搜索引用支持"


def test_parse_lines():
    r = diagnosis.parse_lines("BRAND|X\n1|品类定位与主营产品：卖猫粮|https://x.com/c\n2|目标市场：未获取|\nSIGNALS|{\"has_catalog\":true}")
    assert r["brand"] == "X" and r["items"][0]["observation"] == "卖猫粮" and r["items"][1]["observation"] == ""
    assert r["signals"]["has_catalog"] is True


# ---------- A2UI forms validate against the official GE composite catalog ----------
def test_forms_validate():
    d = asyncio.run(diagnosis.diagnose("https://petlibro.com/")).to_dict()
    pre = diagnosis.prefill(d["signals"])
    for msgs in (ui.start_form(), ui.start_form("请先提供官网网址"), ui.r1_form(d, pre), ui.r2_form("D", "C", pre["assets"]),
                 ui.result_card(["① a", "② b", "③ c"]),
                 ui.select_confirm_card("商品评论挖掘", 0, [{"id": "S09-1", "name": "商品评论挖掘", "quad": "快赢", "readiness": "就绪"}]),
                 ui.consult_card("商品评论挖掘", 1),
                 ui.plan_card("商品评论挖掘", "S09-1-v1", "v1", False),
                 ui.plan_card("商品评论挖掘", "S09-1-v1", "v1", True),
                 ui.download_card("https://storage.googleapis.com/x/y.pptx?sig=1", 30)):
        parts = ui.to_parts("lead", msgs)  # raises A2uiValidationError on catalog violations
        assert parts


def test_invalid_component_rejected():
    bad = ui.start_form()
    bad[1]["updateComponents"]["components"][0]["bogusProp"] = 1
    with pytest.raises(Exception):
        ui.to_parts("", bad)


# ---------- deck assembly ----------
def _ctx(ans, diag):
    ans = dict(ans, subpain_label=None, defaults_used=[])
    if ans["subpain"] != "不确定":
        ans["subpain_label"] = scoring.OPT["q3b"][ans["pain1"]]["opts"][ans["subpain"]][0]
    sel = scoring.select(ans)
    lib = {}
    for s in sel["slots"]:
        sid = s["item"]["id"] if s["level"] == "L2" else s["lead"]["id"]
        lib[sid] = scoring.SCN[sid]
    prov = {k: "客户提供" for k in ("category", "channels", "pain1", "goal", "data", "stage")}
    return {"answers": ans, "provenance": prov, "diagnosis": diag, "slots": sel["slots"], "library": lib}, sel


@pytest.mark.parametrize("case", [*sorted(CASES), "PETLIBRO"])
def test_deck_assembles_and_validates(case):
    ans = PETLIBRO if case == "PETLIBRO" else CASES[case]
    url = "https://petlibro.com/" if case == "PETLIBRO" else "https://fictional-shop.example/"
    diag = asyncio.run(diagnosis.diagnose(url)).to_dict()
    ctx, sel = _ctx(ans, diag)
    text, fallbacks, mode = asyncio.run(content.write_text(ctx))
    deck = content.assemble_deck(ctx, text, sample_label="内部测试版")
    jsonschema.validate(deck, json.load(open(SCHEMA_AGENT)))
    blob = json.dumps(deck, ensure_ascii=False)
    for word in ("Deloitte", "德勤", "Thank You", "联系我们", "预约"):
        assert word not in blob
    assert len(deck["top3"]["rows"]) == 3
    if all(s["level"] == "L1" for s in sel["slots"]):
        assert "方向，具体做法待定" in blob
    summary = content.chat_summary(ctx, text, scoring.scoring_record(ans), sel)
    # C1: no scoring record / IDs / scores in the client-facing summary
    assert "查表键" not in summary and "V×F" not in summary and "评分记录" not in summary
    assert not re.search(r"S\d{2}-\d|\bV\d|\bF\d", summary)


def test_schema_copies_identical():
    assert filecmp.cmp(SCHEMA_AGENT, SCHEMA_PPT, shallow=False)
    assert filecmp.cmp(PLAN_SCHEMA_AGENT, PLAN_SCHEMA_PPT, shallow=False)


# ---------- no numbers in diagnosis (user preference 2026-11-13) ----------
@pytest.mark.parametrize("raw,must", [
    ("详情页有产品卖点，提供30天内退货服务，美国订单满75美元免运费", ["退换保障", "免邮门槛"]),
    ("美国订单在30天内可因个人原因退货；订单满$99免运费", ["退换保障", "免邮门槛"]),
    ("提供24个月产品保修和90天退款保证；支持PayPal", ["产品保修", "退换保障", "PayPal"]),
    ("提供邮件订阅（首单20%折扣）、会员账户登录、联盟营销计划和App下载", ["邮件订阅", "联盟营销计划"]),
    ("提供邮件订阅，首次订阅可享15%折扣，并有机会赢取免费奖励", ["首单优惠"]),
    ("主营自动喂食器等，产品价格范围从$12.99到$179.99", ["覆盖多个价位"]),
    ("支持美国、加拿大等7个国家", ["多个国家"]),
    ("Petlibro成立于2019年，主营智能宠物用品", ["主营智能宠物用品"]),
])
def test_directionalize_removes_numbers(raw, must):
    out = guards.directionalize(raw)
    assert not guards.number_violations(out), out
    for m in must:
        assert m in out, out


def test_diagnosis_items_never_contain_numbers():
    raw = {"items": [{"no": 1, "observation": "宠物智能用品，价格从$39到$179", "source_url": "https://petlibro.com/collections/all"},
                     {"no": 4, "observation": "提供30天退款保证，满$75免邮", "source_url": "https://petlibro.com/pages/returns"},
                     {"no": 5, "observation": "首单15%折扣", "source_url": "https://petlibro.com/pages/subscribe"},
                     {"no": 6, "observation": "2024年起使用", "source_url": "https://petlibro.com/pages/affiliate"}]}
    sup = {1: ["https://petlibro.com/collections/all"], 4: ["https://petlibro.com/pages/returns"],
           5: ["https://petlibro.com/pages/subscribe"], 6: ["https://petlibro.com/pages/affiliate"]}
    items = diagnosis.apply_evidence_rules(raw, "https://petlibro.com/", sup)
    for i in items:
        assert not guards.number_violations(i.observation), i
    by = {i.no: i for i in items}
    assert by[4].status == "来自官网" and "退换保障" in by[4].observation
    assert 6 not in by  # nothing left after removing numbers → omitted


def test_petlibro_mock_deck_has_no_numbers_in_diagnosis():
    d = asyncio.run(diagnosis.diagnose("https://petlibro.com/")).to_dict()
    assert all(not guards.number_violations(i["observation"]) for i in d["items"])


# ---------- clipping without redundant 「等」 ----------
@pytest.mark.parametrize("raw", [
    "网站包含关于我们、博客、联盟计划、帮助中心、运输政策、订单追踪、保修和退货政策等页面以及更多其他内容和说明文字",
    "宠物智能用品，包括智能喂食器、饮水机、猫砂盆、摄像头、猫爬架和玩具等等以及更多更多的其他配件类商品",
    "提供邮件订阅服务，订阅者可获得独家折扣和新品信息。 官网提供联盟营销计划。并且还有很多其他会员权益内容",
])
def test_clip_no_double_deng(raw):
    out = diagnosis.clip(raw)
    assert len(out) <= 48 and "等等" not in out and not out.endswith("页面等") and "。" not in out


def test_option_labels_have_no_numbers():
    from aidea_agent import options as O
    for table in (O.CATEGORY, O.CHANNELS, O.PAINS, O.GOALS, O.DATA, O.ASSETS, O.TEAM, O.TECH, O.STAGE):
        for v in table.values():
            assert not guards.number_violations(v), v
    for g in scoring.OPT["q3b"].values():
        assert not guards.number_violations(g["q"])
        for v in g["opts"].values():
            assert not guards.number_violations(v[0]), v


def test_forms_and_context_have_no_numbers():
    d = asyncio.run(diagnosis.diagnose("https://petlibro.com/")).to_dict()
    pre = diagnosis.prefill(d["signals"])
    allowed = {"Top 3"}  # product term kept
    for msgs in (ui.start_form(), ui.r1_form(d, pre), ui.r2_form("D", "C", pre["assets"]), ui.result_card(["a", "b", "c"])):
        for m in msgs:
            for c in m.get("updateComponents", {}).get("components", []):
                t = c.get("text") or c.get("label") or ""
                t = t if isinstance(t, str) else json.dumps(t, ensure_ascii=False)
                for a in allowed:
                    t = t.replace(a, "")
                t = re.sub(r"https?://\S+", "", re.sub(r"\*\*\d |(?<![\d])\d+\. ", "**", t))  # item/page numbers + URLs allowed
                assert not guards.number_violations(t), t
    for case in [*CASES.values(), PETLIBRO]:
        ctx, sel = _ctx(dict(case, defaults_used=["团队「中等规模团队」"]), d)
        bullets, note = content.build_context_bullets(ctx["answers"], ctx["provenance"], d)
        for b in bullets:
            assert not guards.number_violations(b["label"] + b["text"]), b
