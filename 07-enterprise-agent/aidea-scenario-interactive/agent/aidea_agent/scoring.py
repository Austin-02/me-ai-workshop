"""AIDEA v0.3 deterministic scorer (port of ../../score_v0.3.py, rules unchanged).

The scoring logic below is a line-by-line port of score_v0.3.py (sha256 3236beb0…, see data/SOURCES.sha256):
V cap 7, Q3b hit +2 (and counts as primary-pain match), category boost +0.5, required-channel miss −2;
F = (ai_fit + D)/2 + E adj + resource adj + stage adj, clipped 0–5; quadrants at 3.5;
sort key: quadrant > V×F > asset hit > E risk low > AI high > integration low > D high > ID;
Top 3 with ≤1 per L1 and ≤2 per group; Q3b 不确定 → all L1-level; same-family exact tie → L1-level.
Weights/thresholds are working assumptions (Working Draft), not validated with real clients.
Only additions vs. the original: extra output fields (hit, e_risk, ai_fit, integration) and helper
functions for the scoring record / AIDEA levels. They do not change ranking.
"""
from __future__ import annotations

import json
import os
from typing import Any

_D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
LIB = json.load(open(os.path.join(_D, "scenario_library_v0.3.json"), encoding="utf-8"))
OPT = json.load(open(os.path.join(_D, "q3b_options_v0.3.json"), encoding="utf-8"))
FAMS = {f["id"]: f for f in LIB["families"]}
SCN = {s["id"]: s for s in LIB["scenarios"]}
LV = {"A": 1, "B": 2, "C": 3, "D": 4}
ER = {"低": 0, "中": 1, "高": 2}
IN = {"否": 0, "低": 1, "中": 2, "高": 3}
QO = {"快赢": 0, "战略项": 1, "顺手提效": 2, "暂缓": 3}
UNSURE = (None, "", "不确定", "?", "X")


def q3b_targets(code):
    if code in UNSURE:
        return []
    return OPT["q3b"][code[0]]["opts"][code][1]


def readiness(F):
    return "就绪" if F >= 4 else ("部分就绪" if F >= 3 else "需先补基础")


def score(ans: dict[str, Any]) -> list[dict[str, Any]]:
    """Return eligible (V>=2) L2s sorted by the v0.3 sort key."""
    tgt = set(q3b_targets(ans.get("subpain")))
    out = []
    for s in LIB["scenarios"]:
        pains = s["pains"].split(",")
        ch = [c for c in s["channels"].split(",") if c]
        p = 3 if ans["pain1"] in pains else 2 if ans.get("pain2") in pains else 1 if set(ch) & set(ans["channels"]) else 0
        g = 2 if ans["goal"] in s["goals"].split(",") else 0
        sp = 2 if s["id"] in tgt else 0
        if sp:
            p = 3
        cb = 0.5 if ans.get("category") in OPT["category_boost"].get(s["id"], []) else 0
        req = [c for c in s["required_channels"].split(",") if c]
        miss = 2 if req and not set(req) & set(ans["channels"]) else 0
        V = max(0, min(7, p + g + sp + cb - miss))
        gap = LV[s["data_threshold"]] - LV[ans["data"]]
        D = 5 if gap <= 0 else (3 if gap == 1 else 1)
        ka = [a for a in s["key_assets"].split(",") if a]
        hit = 1 if ka and any(a in ans.get("assets", []) for a in ka) else 0
        if hit:
            D = min(5, D + 1)
        e = {"低": 0, "中": -1 if ans.get("review") == "C" else -0.5, "高": -1.5 if ans["team"] == "A" else -1}[s["e_risk"]]
        r = (-1 if IN[s["integration"]] >= 2 and ans["tech"] == "1" else 0) + (0.5 if ans["tech"] == "3" else 0)
        sr = OPT["stage_rule"]
        st = sr["f_adj"] if ans.get("stage") == sr["stage"] and s["integration"] == sr["integration"] else 0
        F = max(0, min(5, (s["ai_fit"] + D) / 2 + e + r + st))
        q = ("快赢" if F >= 3.5 else "战略项") if V >= 3.5 else ("顺手提效" if F >= 3.5 else "暂缓")
        out.append(dict(
            id=s["id"], name=s["name"], l1=s["l1_id"], l1_name=FAMS[s["l1_id"]]["name"], group=s["group"],
            V=V, F=F, D=D, quad=q, VF=V * F, q3b_hit=bool(sp), readiness=readiness(F), chan_ok=not miss,
            hit=bool(hit), e_risk=s["e_risk"], ai_fit=s["ai_fit"], integration=s["integration"],
            key=(QO[q], -V * F, -hit, ER[s["e_risk"]], -s["ai_fit"], IN[s["integration"]], -D, s["id"]),
        ))
    return sorted([o for o in out if o["V"] >= 2], key=lambda o: o["key"])


def top3(elig):
    """L2-level pick: each L1 at most 1, each group at most 2."""
    pick, l1, grp = [], set(), {}
    for o in elig:
        if o["l1"] in l1 or grp.get(o["group"], 0) >= 2:
            continue
        pick.append(o)
        l1.add(o["l1"])
        grp[o["group"]] = grp.get(o["group"], 0) + 1
        if len(pick) == 3:
            break
    return pick


def select(ans, max_options=5):
    """Final output slots (identical semantics to score_v0.3.select)."""
    elig = score(ans)
    unsure = ans.get("subpain") in UNSURE
    slots = [_make_slot(o, elig, unsure, max_options) for o in top3(elig)]
    return dict(slots=slots, no_quick_win=not any(s["quad"] == "快赢" for s in slots), eligible=len(elig))


def _make_slot(o, elig, unsure, max_options=5):
    fam = [x for x in elig if x["l1"] == o["l1"]]
    tied = [x for x in fam if x["key"][:-1] == o["key"][:-1]]
    if unsure or len(tied) > 1:
        ok = [x for x in fam if x["chan_ok"]] or fam
        opts = ok[:max_options]
        return dict(level="L1", reason="Q3b 不确定" if unsure else "族内并列", l1=o["l1"], l1_name=o["l1_name"],
                    quad=o["quad"], readiness=o["readiness"], lead=o,
                    tied=[x["id"] for x in tied] if len(tied) > 1 else [],
                    options=[dict(id=x["id"], name=x["name"], quad=x["quad"], readiness=x["readiness"]) for x in opts])
    return dict(level="L2", l1=o["l1"], l1_name=o["l1_name"], item=o, quad=o["quad"], readiness=o["readiness"])


def fmt(res):
    lines = []
    for i, s in enumerate(res["slots"], 1):
        if s["level"] == "L2":
            o = s["item"]
            lines.append(f'{i}. [L2] {s["l1_name"]} › {o["name"]} ({o["id"]}) {s["quad"]}｜{s["readiness"]} V{o["V"]:g}/F{o["F"]:g}')
        else:
            ops = "；".join(f'{x["id"]} {x["name"]}（{x["quad"]}/{x["readiness"]}）' for x in s["options"])
            lines.append(f'{i}. [L1·{s["reason"]}] {s["l1_name"]}（以首选项计：{s["quad"]}｜{s["readiness"]}）可选：{ops}')
    return "\n".join(lines)


# ---------------- helpers added for the custom agent (do not affect ranking) ----------------

def lookup_key(ans) -> str:
    """Key used by the v0.5.1 lookup table (kept for traceability in the scoring record)."""
    if ans.get("subpain") in UNSURE:
        return f'{ans["pain1"]}X-{ans["goal"]}-{ans.get("pain2") or "0"}'
    return f'{ans["subpain"]}-{ans["goal"]}'


def scoring_record(ans, top_n=5) -> dict[str, Any]:
    """Top-N rows with selection result, mirroring the v0.6 「附：评分记录」 format."""
    elig = score(ans)
    picked = {o["id"]: i for i, o in enumerate(top3(elig), 1)}
    l1_seen, grp = set(), {}
    rows = []
    for rank, o in enumerate(elig, 1):
        if o["id"] in picked:
            res = f"入选 {'①②③'[picked[o['id']] - 1]}"
            l1_seen.add(o["l1"]); grp[o["group"]] = grp.get(o["group"], 0) + 1
        elif o["l1"] in l1_seen:
            res = "同族已选"
        elif grp.get(o["group"], 0) >= 2:
            res = "大类已满"
        else:
            res = "未入选"
        if rank <= top_n:
            rows.append(dict(rank=rank, id=o["id"], V=o["V"], F=o["F"], quad=o["quad"], VF=o["VF"],
                             hit=o["hit"], e_risk=o["e_risk"], result=res))
    return dict(key=lookup_key(ans), eligible=len(elig), rows=rows, rest=max(0, len(elig) - top_n))


def level_value(V) -> str:
    return "高" if V >= 5 else ("中" if V >= 3.5 else "低")


def level_ai(ai) -> str:
    return "高" if ai >= 4 else ("中" if ai == 3 else "低")


def level_data(D) -> str:
    return "高" if D >= 5 else ("中" if D >= 3 else "低")


def aidea_levels(o) -> dict[str, str]:
    """AIDEA four-dimension levels (高/中/低 only; no scores) for a scored L2 row."""
    return dict(achievement=level_value(o["V"]), ai=level_ai(o["ai_fit"]), data=level_data(o["D"]),
                experience=o["e_risk"])


# ---------------- post-selection rule added for the custom agent (user decision 2026-11-13) ----------------
# 「Top 3 至少包含一个回应第二痛点的场景」: v0.3 weights/sort are unchanged. After select(), if a second pain is
# given and none of the three slots lists it in its pains, the third slot is replaced by the best-ranked eligible
# scenario (v0.3 sort order) that lists pain2 and is not 「暂缓」, while keeping the v0.3 Top-3 limits
# (≤1 per L1 family, ≤2 per group) against the two kept slots. If no such scenario exists, nothing changes.

def slot_row(slot) -> dict:
    return slot["item"] if slot["level"] == "L2" else slot["lead"]


def slot_pains(slot) -> list[str]:
    return SCN[slot_row(slot)["id"]]["pains"].split(",")


def apply_pain2_rule(sel: dict, ans: dict, max_options=5) -> dict:
    p2 = ans.get("pain2")
    sel = dict(sel, pain2_rule="n/a")
    if not p2 or p2 == ans.get("pain1") or not sel["slots"]:
        return sel
    if any(p2 in slot_pains(s) for s in sel["slots"]):
        sel["pain2_rule"] = "already_covered"
        return sel
    elig = score(ans)
    keep = sel["slots"][:2] if len(sel["slots"]) >= 3 else sel["slots"]
    l1s = {s["l1"] for s in keep}
    grp: dict[str, int] = {}
    for s in keep:
        g = slot_row(s)["group"]
        grp[g] = grp.get(g, 0) + 1
    for o in elig:
        if o["quad"] == "暂缓" or p2 not in SCN[o["id"]]["pains"].split(","):
            continue
        if o["l1"] in l1s or grp.get(o["group"], 0) >= 2:
            continue
        new = _make_slot(o, elig, ans.get("subpain") in UNSURE, max_options)
        new["pain2_rule"] = True
        replaced = sel["slots"][2]["l1"] if len(sel["slots"]) >= 3 else None
        slots = list(keep) + [new]
        return dict(sel, slots=slots, no_quick_win=not any(s["quad"] == "快赢" for s in slots),
                    pain2_rule=f"replaced_slot3:{replaced}->{o['id']}")
    sel["pain2_rule"] = "no_candidate"
    return sel
