"""Hardening: site: retry + direct-fetch fallback when Google grounding misses the official site."""
from __future__ import annotations

import asyncio
import os
import socket
from unittest.mock import AsyncMock

import httpx
import pytest

os.environ.setdefault("AIDEA_LLM_MODE", "mock")

from aidea_agent import diagnosis, guards  # noqa: E402
from aidea_agent.diagnosis import DiagItem, Diagnosis  # noqa: E402


def _empty_diag(site_url: str) -> Diagnosis:
    items = [DiagItem(i, diagnosis.ITEMS[i - 1], "", "未获取到", "", "") for i in range(1, 6)]
    return Diagnosis(
        site_url=site_url,
        brand="X",
        items=items,
        signals={},
        grounding_domains=["other.example"],
        grounding_present=True,
        customer_text_used=False,
        mode="mock",
        access_issue="no_official_source",
    )


def _filled_from_fetch(site_url: str) -> Diagnosis:
    """Simulate a pass that produced observations; supports merged from fetch → 需客户确认."""
    items = [
        DiagItem(1, diagnosis.ITEMS[0], "无线图传与直播设备", "需客户确认", f"{site_url.rstrip('/')}/collections/all", "直连官网抓取"),
        DiagItem(2, diagnosis.ITEMS[1], "面向多国站销售", "需客户确认", f"{site_url.rstrip('/')}/pages/shipping", "直连官网抓取"),
        DiagItem(3, diagnosis.ITEMS[2], "有产品与帮助页面", "需客户确认", site_url, "直连官网抓取"),
        DiagItem(4, diagnosis.ITEMS[3], "写明退换与保修政策", "需客户确认", f"{site_url.rstrip('/')}/pages/returns", "直连官网抓取"),
        DiagItem(5, diagnosis.ITEMS[4], "提供邮件订阅入口", "需客户确认", f"{site_url.rstrip('/')}/pages/newsletter", "直连官网抓取"),
    ]
    return Diagnosis(
        site_url=site_url,
        brand="Hollyland",
        items=items,
        signals={"has_catalog": True},
        grounding_domains=[],
        grounding_present=True,
        customer_text_used=True,
        mode="mock",
        access_issue="",
    )


def test_site_retry_triggered_when_no_official_source(monkeypatch):
    site = "https://store.hollyland.com/"
    calls: list[dict] = []

    async def fake_once(site_url, customer_text="", prompt_extra="", extra_fetch_urls=None, official_page_text=""):
        calls.append({
            "prompt_extra": prompt_extra or "",
            "has_fetch": bool(extra_fetch_urls),
            "customer_text": customer_text or "",
            "official_page_text": official_page_text or "",
        })
        if len(calls) < 3:
            return _empty_diag(site_url)
        return _filled_from_fetch(site_url)

    async def fake_fetch(site_url):
        return [
            (site_url, "Hollyland wireless video transmission products homepage text " * 3),
            (site_url.rstrip("/") + "/collections/all", "collections of wireless systems " * 3),
            (site_url.rstrip("/") + "/pages/returns", "return and warranty policy " * 3),
        ]

    monkeypatch.setattr(diagnosis, "_diagnose_once", fake_once)
    monkeypatch.setattr(diagnosis, "fetch_official_pages", fake_fetch)

    d = asyncio.run(diagnosis.diagnose(site))
    assert len(calls) == 3
    assert f"site:store.hollyland.com" in calls[1]["prompt_extra"]
    assert calls[2]["has_fetch"]
    assert "Hollyland" in calls[2]["official_page_text"]
    assert "Hollyland" not in calls[2]["customer_text"]
    assert "不能当作网站观察" not in calls[2]["official_page_text"]
    assert d.access_issue == ""
    assert any(i.status == "需客户确认" and i.observation for i in d.items)
    assert all(i.status != "来自官网" for i in d.items)  # fetch-only must not claim Google grounding


def test_fetch_fallback_not_all_empty(monkeypatch):
    site = "https://giratree.com/"
    n = {"once": 0}

    async def fake_once(site_url, customer_text="", prompt_extra="", extra_fetch_urls=None, official_page_text=""):
        n["once"] += 1
        if n["once"] <= 2:
            return _empty_diag(site_url)
        assert extra_fetch_urls and all(guards.same_site(u, site_url) for u in extra_fetch_urls)
        return _filled_from_fetch(site_url)

    monkeypatch.setattr(diagnosis, "_diagnose_once", fake_once)
    monkeypatch.setattr(
        diagnosis,
        "fetch_official_pages",
        AsyncMock(return_value=[
            ("https://giratree.com/", "Giratree brand home " * 5),
            ("https://giratree.com/collections/all", "product catalog " * 5),
        ]),
    )

    d = asyncio.run(diagnosis.diagnose(site))
    assert n["once"] == 3
    assert d.access_issue != "no_official_source"
    assert any(i.observation and i.status != "未获取到" for i in d.items)
    assert any(i.note == "直连官网抓取" for i in d.items)


def test_offdomain_grounding_still_discarded():
    raw = {"items": [
        {"no": 1, "observation": "卖电子产品", "source_url": "https://cogolinks.com/x"},
        {"no": 2, "observation": "全球配送", "source_url": "https://m.media-amazon.com/y"},
        {"no": 4, "observation": "有退货", "source_url": "https://opendocs.alipay.com/z"},
    ]}
    sup = {
        1: ["https://cogolinks.com/x"],
        2: ["https://m.media-amazon.com/y"],
        4: ["https://opendocs.alipay.com/z"],
    }
    items = diagnosis.apply_evidence_rules(raw, "https://store.hollyland.com/", sup)
    by = {i.no: i for i in items}
    assert by[1].status == "未获取到" and by[1].observation == "" and by[1].note == "来源不是客户官网"
    assert by[2].status == "未获取到" and by[2].observation == ""
    assert by[4].status == "未获取到" and by[4].observation == ""


def test_fetch_only_support_caps_at_confirm():
    site = "https://store.hollyland.com/"
    raw = {"items": [
        {"no": 1, "observation": "无线图传设备", "source_url": f"{site}collections/all"},
        {"no": 4, "observation": "提供退换保障", "source_url": f"{site}pages/returns"},
    ]}
    fetch = {f"{site}collections/all", f"{site}pages/returns"}
    # No Google supports — only fetch URLs merged in
    sup = {1: [f"{site}collections/all"], 4: [f"{site}pages/returns"]}
    items = diagnosis.apply_evidence_rules(raw, site, sup, fetch_urls=fetch)
    by = {i.no: i for i in items}
    assert by[1].status == "需客户确认" and by[1].note == "直连官网抓取" and by[1].observation
    assert by[4].status == "需客户确认" and by[4].note == "直连官网抓取"


def test_google_same_site_still_official_with_fetch_urls_present():
    """If Google already grounded on-site, other fetch_urls must not downgrade 来自官网."""
    site = "https://petlibro.com/"
    raw = {"items": [{"no": 1, "observation": "宠物智能用品", "source_url": f"{site}collections/all"}]}
    google = f"{site}collections/all"
    sup = {1: [google]}
    # fetch_urls = fetch-ONLY set (URLs not already in Google supports)
    items = diagnosis.apply_evidence_rules(raw, site, sup, fetch_urls={f"{site}pages/about"})
    by = {i.no: i for i in items}
    assert by[1].status == "来自官网" and by[1].note != "直连官网抓取"


def test_sandbox_skips_retry(monkeypatch):
    calls = {"n": 0}

    async def fake_once(site_url, customer_text="", prompt_extra="", extra_fetch_urls=None, official_page_text=""):
        calls["n"] += 1
        items = [DiagItem(i, diagnosis.ITEMS[i - 1], "", "未获取到", "", "") for i in range(1, 6)]
        return Diagnosis(
            site_url=site_url, brand="S", items=items, signals={}, grounding_domains=[],
            grounding_present=False, customer_text_used=False, mode="mock", access_issue="sandbox",
        )

    fetch = AsyncMock(return_value=[])
    monkeypatch.setattr(diagnosis, "_diagnose_once", fake_once)
    monkeypatch.setattr(diagnosis, "fetch_official_pages", fetch)
    d = asyncio.run(diagnosis.diagnose("https://meet-wear-me.myshopify.com/"))
    assert calls["n"] == 1
    fetch.assert_not_called()
    assert d.access_issue == "sandbox"


def test_merge_fetch_supports_only_when_missing_same_site():
    site = "https://store.hollyland.com/"
    raw = {"items": [
        {"no": 1, "observation": "无线设备", "source_url": ""},
        {"no": 2, "observation": "多国", "source_url": ""},
    ]}
    google = {1: ["https://cogolinks.com/a"]}  # off-site only
    fetch_urls = [
        f"{site}collections/wireless",
        f"{site}pages/shipping-policy",
        site,
    ]
    merged = diagnosis.merge_fetch_supports(raw, site, google, fetch_urls)
    assert any(guards.same_site(u, site) for u in merged[1])
    assert any("shipping" in u or "collections" in u for u in merged[2])


def test_public_destination_rejects_non_public_addresses(monkeypatch):
    assert guards.public_ips("23.227.38.74") == ["23.227.38.74"]
    assert guards.public_ips("127.0.0.1") is None
    assert guards.public_ips("10.0.0.1") is None
    assert guards.public_ips("192.168.1.8") is None
    assert guards.public_ips("169.254.169.254") is None
    assert guards.public_ips("::1") is None
    assert guards.public_ips("::ffff:127.0.0.1") is None
    assert guards.public_ips("localhost") is None
    assert guards.public_ips("metadata.google.internal") is None
    assert guards.public_http_destination("http://10.0.0.1/") is False
    assert guards.public_http_destination("https://user:pw@shop.example/") is False
    assert guards.public_http_destination("https://shop.example:8443/") is False
    assert guards.public_http_destination("file:///etc/passwd") is False

    def fake_getaddrinfo(host, port, *args, **kwargs):
        table = {
            "public.example": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
            "private.example": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 0))],
            "meta.example": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 0))],
            "loop.example": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))],
            "mixed.example": [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.0.5", 0)),
            ],
        }
        if host not in table:
            raise socket.gaierror("nx")
        return table[host]

    monkeypatch.setattr(guards.socket, "getaddrinfo", fake_getaddrinfo)
    assert guards.public_ips("public.example") == ["93.184.216.34"]
    assert guards.public_ips("private.example") is None
    assert guards.public_ips("meta.example") is None
    assert guards.public_ips("loop.example") is None
    assert guards.public_ips("mixed.example") is None
    assert guards.public_ips("missing.example") is None
    assert guards.public_http_destination("https://public.example/path") is True
    assert guards.public_http_destination("https://private.example/") is False


def _public_for(*hosts: str):
    allowed = set(hosts)

    def fake(host: str):
        return ["93.184.216.34"] if host in allowed else None

    return fake


def test_fetch_one_does_not_request_private_or_offsite_redirects(monkeypatch):
    monkeypatch.setattr(guards, "public_ips", _public_for("shop.example", "www.shop.example"))
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.path == "/go-private":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})
        if request.url.path == "/go-offsite":
            return httpx.Response(302, headers={"location": "https://evil.example/steal"})
        if request.url.path == "/go-next":
            return httpx.Response(302, headers={"location": "https://www.shop.example/pages/about"})
        body = "about page with enough public storefront text for the fetch floor"
        return httpx.Response(200, text=body)

    async def run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
            private = await diagnosis._fetch_one(client, "https://shop.example/go-private", "https://shop.example/")
            offsite = await diagnosis._fetch_one(client, "https://shop.example/go-offsite", "https://shop.example/")
            followed = await diagnosis._fetch_one(client, "https://shop.example/go-next", "https://shop.example/")
        return private, offsite, followed

    private, offsite, followed = asyncio.run(run())
    assert private is None and offsite is None
    assert followed is not None and followed[0] == "https://www.shop.example/pages/about"
    assert "http://169.254.169.254/latest/meta-data" not in seen
    assert "https://evil.example/steal" not in seen
    assert seen.count("https://www.shop.example/pages/about") == 1


def test_pin_transport_connects_to_resolved_public_ip(monkeypatch):
    monkeypatch.setattr(guards, "public_ips", lambda host: ["93.184.216.34"] if host == "shop.example" else None)
    captured: list[httpx.Request] = []

    class Capture(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(200, text="ok")

        async def aclose(self) -> None:
            return None

    async def run():
        transport = diagnosis._PublicPinTransport(Capture())
        async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
            ok = await client.get("https://shop.example/page")
            blocked = None
            try:
                await client.get("https://secret.example/")
            except httpx.ConnectError as exc:
                blocked = exc
        return ok, blocked

    ok, blocked = asyncio.run(run())
    assert ok.status_code == 200 and blocked is not None
    assert len(captured) == 1
    assert captured[0].url.host == "93.184.216.34"
    assert captured[0].headers["host"] == "shop.example"
    assert captured[0].extensions["sni_hostname"] == "shop.example"


# Currency wall + meta description modeled on a public Shopify homepage (attributes, nav, currency <select>).
_SHOP_HTML = """<!doctype html><html><head>
<title>The GUU Shop - Hip Hop Jewelry - Bling Bling Chains</title>
<meta name="description" content="GUU offers Jewelry and Apparel From Grillz to Chains, Earrings, Bracelets, Pendants, Cuban Link Chain, Jesus Piece &amp; Rings.">
<meta property="og:description" content="should not override the name description">
</head><body>
<nav>HOME Collections GRILLZ</nav>
<select class="currency-picker" name="currencies">
<option>US Dollar</option><option>Euro</option><option>British Pound Sterling</option>
<option>Canadian Dollar</option><option>Albanian Lek</option><option>Afghan Afghani</option>
</select>
<ul>
<li class="currencies option">Albanian Lek</li>
<li class="currencies option">Afghan Afghani</li>
</ul>
<main>Shop hip-hop jewelry, grillz and cuban link chains.</main>
<a href="mailto:service@theguushop.com">service@theguushop.com</a>
</body></html>"""


def test_strip_html_keeps_brand_and_drops_currency_wall():
    text = diagnosis._strip_html_to_text(_SHOP_HTML)
    head = text[: diagnosis.MAX_FETCH_TEXT_CHARS]
    assert "标题：" in head and "Hip Hop Jewelry" in head
    assert "简介：" in head and "Grillz to Chains" in head
    assert "hip-hop jewelry" in head
    assert "should not override" not in text
    for noise in ("Albanian Lek", "Afghan Afghani", "US Dollar", "service@theguushop.com"):
        assert noise not in text
    assert head.index("Jewelry") < 400


def test_official_page_text_is_not_labeled_as_customer_paste():
    prompt = diagnosis._diagnosis_user_prompt(
        "https://www.theguushop.com/",
        customer_text="我们主要做饰品",
        official_page_text="页面：https://www.theguushop.com/\n标题：Hip Hop Jewelry",
    )
    paste, official = prompt.split("官网公开页面正文", 1)
    assert "不能当作网站观察" in paste and "我们主要做饰品" in paste
    assert "Hip Hop Jewelry" not in paste
    assert "Hip Hop Jewelry" in official
    assert "不能当作网站观察" not in official
    assert "可以据此写方向性官网观察" in official


def test_fetched_public_homepage_is_not_empty_diagnosis(monkeypatch):
    """Model still says 未获取; a fetched public page with brand/category must not become the empty card."""
    site = "https://www.theguushop.com/"
    text = diagnosis._strip_html_to_text(_SHOP_HTML)

    async def fake_fetch(site_url):
        return [(site_url, text)]

    monkeypatch.setattr(diagnosis, "fetch_official_pages", fake_fetch)
    d = asyncio.run(diagnosis.diagnose(site))
    assert d.access_issue == ""
    item = next(i for i in d.items if i.no == 1)
    assert item.status == "需客户确认" and item.note == "直连官网抓取"
    assert "Jewelry" in item.observation
    assert "Albanian" not in item.observation
    assert not guards.number_violations(item.observation)
    assert not d.signals.get("category_code")
    from aidea_agent import ui
    blob = str(ui.r1_form(d.to_dict(), diagnosis.prefill(d.signals)))
    assert "没有找到可引用的公开页面" not in blob
    assert "未在官网找到公开信息" not in ui.diag_line(item.__dict__)


def _assert_fetch_stays_empty(monkeypatch, html: str, site: str = "https://shop.example/") -> None:
    async def fake_fetch(site_url):
        return [(site_url, diagnosis._strip_html_to_text(html))]

    monkeypatch.setattr(diagnosis, "fetch_official_pages", fake_fetch)
    d = asyncio.run(diagnosis.diagnose(site))
    assert d.access_issue == "no_official_source"
    assert all(not i.observation for i in d.items)


def test_challenge_page_stays_unofficial(monkeypatch):
    _assert_fetch_stays_empty(
        monkeypatch,
        "<title>Just a moment...</title><body>Checking your browser</body>",
    )


def test_service_unavailable_is_not_a_category(monkeypatch):
    _assert_fetch_stays_empty(
        monkeypatch,
        "<title>Service Unavailable</title><body>Service Unavailable</body>",
    )


def test_challenge_description_does_not_clear_empty_diagnosis(monkeypatch):
    _assert_fetch_stays_empty(
        monkeypatch,
        "<title>Just a moment...</title>"
        '<meta name="description" content="Please enable JavaScript and cookies to continue.">'
        "<body>Please enable JavaScript and cookies to continue.</body>",
    )


def test_storefront_sign_in_nav_still_has_brand_lead():
    text = diagnosis._strip_html_to_text(
        "<title>The GUU Shop - Hip Hop Jewelry</title>"
        '<meta name="description" content="GUU offers Jewelry and Apparel From Grillz to Chains.">'
        "<body>SIGN IN Shop hip-hop jewelry</body>"
    )
    lead = diagnosis._brand_category_lead(text, "https://www.theguushop.com/")
    assert "Jewelry" in lead or "Grillz" in lead


def test_model_uses_official_page_text_as_observation(monkeypatch):
    site = "https://www.theguushop.com/"
    text = diagnosis._strip_html_to_text(_SHOP_HTML)
    seen: list[str] = []

    def responder(agent_name, prompt, req):
        seen.append(prompt)
        if "官网公开页面正文" not in prompt:
            return "\n".join(["BRAND|"] + [f"{i}|未获取|" for i in range(1, 7)] + ["SIGNALS|{}"]), None
        assert "不能当作网站观察" not in prompt
        assert "Hip Hop Jewelry" in prompt
        return "\n".join([
            "BRAND|GUU",
            "1|品类定位与主营产品：嘻哈饰品与服饰|https://www.theguushop.com/",
            "2|目标市场：未获取|",
            "3|站点结构与内容：未获取|",
            "4|转化路径与信任元素：未获取|",
            "5|会员与私域入口：未获取|",
            "6|可见营销工具：未获取|",
            "SIGNALS|{}",
        ]), None

    async def fake_fetch(site_url):
        return [(site, text)]

    monkeypatch.setattr(diagnosis, "fetch_official_pages", fake_fetch)
    from aidea_agent import llm
    with llm.use_mock_responder(responder):
        d = asyncio.run(diagnosis.diagnose(site))
    assert any("官网公开页面正文" in p for p in seen)
    item = next(i for i in d.items if i.no == 1)
    assert "嘻哈饰品" in item.observation
    assert item.status == "需客户确认" and item.note == "直连官网抓取"
    assert d.access_issue == ""
