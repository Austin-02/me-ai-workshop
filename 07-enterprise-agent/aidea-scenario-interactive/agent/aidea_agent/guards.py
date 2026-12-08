"""Deterministic guards replacing the prompt-level self-checks of the no-code version.

- URL validation for search targets, plus a public-address check before any direct fetch
- sensitive-info stripping (rule 6), number scan (rules 4–5), specific-finding scan (rule 3), CTA scan (rule 12)
"""
from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

URL_RE = re.compile(r"(https?://[^\s，。；、）)\]]+|(?<![@\w])(?:www\.)?[a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)+(?:/[^\s，。；、）)\]]*)?)", re.I)


def normalize_url(raw: str) -> str | None:
    """Return a canonical https URL for a public-looking hostname, else None."""
    if not raw:
        return None
    raw = raw.strip()
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    try:
        u = urlparse(raw)
    except ValueError:
        return None
    host = (u.hostname or "").lower().rstrip(".")
    if not host or "." not in host or len(host) > 253:
        return None
    if host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
        return None
    try:
        ipaddress.ip_address(host)
        return None  # bare IPs are not accepted as brand websites
    except ValueError:
        pass
    if not re.fullmatch(r"[a-z0-9.\-]+", host):
        return None
    path = u.path or "/"
    return f"{u.scheme.lower()}://{host}{path}"


def extract_url(text: str) -> str | None:
    for m in URL_RE.finditer(text or ""):
        u = normalize_url(m.group(0))
        if u:
            return u
    return None


def _is_global_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    mapped = getattr(addr, "ipv4_mapped", None)
    if mapped is not None:
        addr = mapped
    return bool(addr.is_global)


def public_ips(host: str) -> list[str] | None:
    """Resolved addresses for host, or None when any address is missing or not a public IP.

    Callers must connect only to these addresses. A later lookup can change.
    """
    host = (host or "").lower().rstrip(".")
    if not host or host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
        return None
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        return [host] if _is_global_ip(host) else None
    if "." not in host:
        return None
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return None
    ips: list[str] = []
    for info in infos:
        ip = info[4][0]
        if not _is_global_ip(ip):
            return None
        if ip not in ips:
            ips.append(ip)
    return ips or None


def public_http_destination(url: str) -> bool:
    """True for http(s) on the default port whose hostname resolves only to public IPs."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False
    port = parsed.port
    if parsed.scheme == "http" and port not in (None, 80):
        return False
    if parsed.scheme == "https" and port not in (None, 443):
        return False
    return public_ips(host) is not None


def site_host(url: str) -> str:
    h = (urlparse(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def same_site(source_url: str, site_url: str) -> bool:
    """True if source is the client's site or one of its regional subdomains (e.g. uk.brand.com)."""
    s, c = site_host(source_url), site_host(site_url)
    return bool(s) and (s == c or s.endswith("." + c))


_SENSITIVE = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "邮箱"),
    (re.compile(r"(?<!\d)(?:\+?\d[\d\s-]{7,}\d)(?!\d)"), "电话"),
    # Quantitative business figures only — keep qualitative pains like「利润率不高」intact.
    (re.compile(
        r"(?:营收|营业额|利润|毛利|GMV|订单量|销售额|客单价)\s*[:=：]?\s*[\$￥€£]?\s*\d|"
        r"(?:营收|营业额|利润|毛利|GMV|订单量|销售额|客单价)[^\n，。；]{0,24}(?:\d|万|亿|%|％)",
        re.I,
    ), "经营数据"),
    (re.compile(r"(密码|password|合同)[^\n，。；]*", re.I), "保密信息"),
]
SENSITIVE_NOTICE = "这部分属于敏感信息，本次体验不需要，我已忽略"


def strip_sensitive(text: str) -> tuple[str, bool]:
    hit = False
    for rx, _ in _SENSITIVE:
        if rx.search(text or ""):
            hit = True
            text = rx.sub("［已忽略］", text)
    return text, hit


# Rule 4/5: no numbers in model-written plan text. Alphanumeric product tokens such as "GA4" are allowed.
_CN_NUM_UNIT = re.compile(r"[一二三四五六七八九十百千万两几半]+(?:成|倍|个百分点|条|天|周|个月|月|年|名|家|款|位|人次|单)")
_DIGIT = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?(?![A-Za-z])|%|％|‰")


def number_violations(text: str) -> list[str]:
    return [m.group(0) for m in _DIGIT.finditer(text or "")] + [m.group(0) for m in _CN_NUM_UNIT.finditer(text or "")]


_SPECIFIC = ["顾客普遍", "用户普遍", "大量用户", "大量顾客", "多数顾客", "常见投诉", "故障", "缺陷", "问题集中在", "据统计", "研究表明",
             "抱怨", "差评集中", "投诉集中", "占比"]
_CTA = ["预约", "联系我们", "下一步可以", "欢迎咨询", "扫码", "添加微信", "立即咨询", "联系方式"]


def specific_violations(text: str) -> list[str]:
    return [w for w in _SPECIFIC if w in (text or "")]


def cta_violations(text: str) -> list[str]:
    return [w for w in _CTA if w in (text or "")]


def text_ok(text: str, max_len: int) -> tuple[bool, list[str]]:
    problems = []
    if not text or not text.strip():
        problems.append("empty")
    if len(text or "") > max_len:
        problems.append(f"len>{max_len}")
    problems += [f"number:{v}" for v in number_violations(text)]
    problems += [f"specific:{v}" for v in specific_violations(text)]
    problems += [f"cta:{v}" for v in cta_violations(text)]
    return (not problems), problems


# ---- directional rewrite for diagnosis observations (user preference 2026-11-13: no numbers at all) ----
_N = r"(?:[$＄€£¥]\s?)?\d+(?:[.,]\d+)?\s*(?:%|％|美元|美金|加元|英镑|欧元|日元|元|刀|USD|CAD|GBP|EUR|JPY)?"
_DIRECTIONAL = [
    (rf"(?:(?:在|可在)?\s*{_N}\s*(?:天|日)(?:内)?(?:无理由|无条件)?(?:可)?(?:因个人原因)?)\s*(?:退货|退款|退换)(?:保证|保障|服务|政策)?", "可享退换保障"),
    (rf"(?:退货|退款|退换)(?:期|期限|时间)?(?:为|是)?\s*{_N}\s*(?:天|日)", "退换保障"),
    (rf"(?:{_N}\s*(?:个月|年))\s*(?:产品)?(?:质保|保修)(?:服务)?", "产品保修"),
    (rf"(?:质保|保修)(?:期)?(?:为|是)?\s*{_N}\s*(?:个月|年)", "产品保修"),
    (rf"(?:(?:美国|本土|部分地区)?(?:订单)?(?:金额)?满\s*{_N}\s*(?:以上)?(?:即可|可)?(?:享)?(?:免运费|免邮|包邮|免费配送|免费送货))", "设有免邮门槛"),
    (rf"{_N}\s*以上(?:订单)?(?:免运费|免邮|包邮|免费配送)", "设有免邮门槛"),
    (rf"(?:首单|新客|首次订阅)?(?:可享|享|获得|可获)?\s*{_N}\s*(?:折扣|优惠|off|OFF)", "首单优惠"),
    (rf"(?:价格|标价|售价)?(?:范围)?(?:从|在|约)?\s*{_N}\s*(?:到|至|-|~|–)\s*{_N}(?:不等|之间)?", "覆盖多个价位"),
    (rf"{_N}\s*(?:个|多个)?(?:国家|地区|站点)", "多个国家/地区"),
]


def directionalize(text: str) -> str:
    """Rewrite concrete numbers into directional wording; drop clauses that still contain numbers."""
    t = text or ""
    for pat, rep in _DIRECTIONAL:
        t = re.sub(pat, rep, t, flags=re.I)
    t = re.sub(r"[（(][^）)]*\d[^）)]*[）)]", "", t)  # parenthetical with numbers
    parts = re.split(r"([，、；,;。])", t)
    out = ""
    for i in range(0, len(parts), 2):
        clause, sep = parts[i], (parts[i + 1] if i + 1 < len(parts) else "")
        if clause.strip() and not number_violations(clause):
            out += clause + sep
    out = re.sub(r"(提供|和|及|与|、|，)可享", r"\1", out)
    out = re.sub(r"[，、；,;。]+$", "", out.strip())
    out = re.sub(r"([，、；])\1+", r"\1", out)
    out = re.sub(r"(退换保障|产品保修|设有免邮门槛|首单优惠)(?:[和、及与]\1)+", r"\1", out)
    return out


# ---- A5: spacing around Chinese punctuation ----
_SP_BEFORE = re.compile(r"[ \t\u3000]+([，。、；：！？）」』】])")
_SP_AFTER = re.compile(r"([（「『【，。、；：])[ \t\u3000]+")
_SP_CJK = re.compile(r"(?<=[\u4e00-\u9fff])[ \t\u3000]+(?=[\u4e00-\u9fff])")


def tidy_text(t: str) -> str:
    """No spaces before Chinese punctuation, after opening brackets/punctuation, or between two Chinese characters."""
    return _SP_CJK.sub("", _SP_AFTER.sub(r"\1", _SP_BEFORE.sub(r"\1", t or "")))
