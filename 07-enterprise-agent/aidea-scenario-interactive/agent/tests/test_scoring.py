"""Scoring tests against the v0.5.2 hand-calculated reference (ge_pkg_v0.5.2/test/v0.5.2_手算对照答案.md)
and the Petlibro reference (真实站点诊断参考_Petlibro.md), plus randomized parity vs. the original score_v0.3.py."""
import importlib.util
import os
import random
import re

import pytest

from aidea_agent import scoring

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, "..", "..", ".."))  # AIDEA_Scenario_Agent/
REF_MD = os.path.join(PKG, "ge_pkg_v0.5.2", "test", "v0.5.2_手算对照答案.md")
PET_MD = os.path.join(PKG, "ge_pkg_v0.5.2", "test", "真实站点诊断参考_Petlibro.md")
ORIG = os.path.join(PKG, "score_v0.3.py")

# Answers transcribed from the reference's 「客户回复」 lines (same dicts as test/scripts/verify_cases.py).
CASES = {
    "T1": dict(category="E", stage="2", channels=["A", "C", "E"], pain1="A", pain2="B", subpain="A2", goal="B", data="B", assets=["1", "2", "4"], team="B", tech="2"),
    "T2": dict(category="B", stage="3", channels=["A", "C", "F"], pain1="D", pain2=None, subpain="D1", goal="C", data="C", assets=["1", "4", "6"], team="C", tech="3"),
    "T3": dict(category="A", stage="2", channels=["A", "F", "G"], pain1="E", pain2="D", subpain="不确定", goal="D", data="C", assets=["1", "6"], team="B", tech="1"),
    "T4": dict(category="C", stage="1", channels=["B", "A"], pain1="F", pain2=None, subpain="F1", goal="E", data="A", assets=["3", "5"], team="A", tech="1"),
    "T5": dict(category=None, stage="2", channels=["A"], pain1="H", pain2=None, subpain="不确定", goal="E", data="A", assets=[], team="B", tech="1"),
}
PETLIBRO = dict(category="F", stage="3", channels=["A", "C", "B"], pain1="D", pain2="E", subpain="D2", goal="C", data="B", assets=["1", "5", "6"], team="C", tech="2")


def _ref_blocks(md_path):
    txt = open(md_path, encoding="utf-8").read()
    out = {}
    for m in re.finditer(r"^## (T\d)[^\n]*\n(.*?)(?=^## |\Z)", txt, re.S | re.M):
        body = m.group(2)
        code = re.search(r"```\n(.*?)\n```", body, re.S)
        key = re.search(r"查表键：(\S+)（候选", body)
        elig = re.search(r"合格场景数 (\d+)", body)
        if code:
            out[m.group(1)] = dict(top3=code.group(1).strip(), key=key.group(1), eligible=int(elig.group(1)))
    return out


REF = _ref_blocks(REF_MD) if os.path.exists(REF_MD) else {}

EXPECTED_IN_REPO = {
    "T1": ("A2-B", 21, ["S01-2", "S12-2", "S10-1"]),
    "T2": ("D1-C", 21, ["S03-1", "S09-1", "S04-3"]),
    "T3": ("EX-D-D", 25, ["S06-5", "S07-1", "S13-2"]),
    "T4": ("F1-E", 13, ["S09-3", "S08-3", "S14-3"]),
    "T5": ("HX-E-0", 15, ["S09-3", "S10-5", "S03-3"]),
    "PETLIBRO": ("D2-C", 24, ["S09-1", "S04-3", "S05-2"]),
}


@pytest.mark.parametrize("case", sorted(EXPECTED_IN_REPO))
def test_top3_expected_regression(case):
    ans = PETLIBRO if case == "PETLIBRO" else CASES[case]
    exp_key, exp_elig, exp_ids = EXPECTED_IN_REPO[case]
    res = scoring.select(ans)
    assert scoring.lookup_key(ans) == exp_key
    assert res["eligible"] == exp_elig
    assert [scoring.slot_row(s)["id"] for s in res["slots"]] == exp_ids


@pytest.mark.skipif(not os.path.exists(REF_MD), reason="external ge_pkg_v0.5.2 reference not in isolated workspace")
def test_reference_parsed():
    assert set(REF) == set(CASES)


@pytest.mark.skipif(not os.path.exists(REF_MD), reason="external ge_pkg_v0.5.2 reference not in isolated workspace")
@pytest.mark.parametrize("case", sorted(CASES))
def test_top3_matches_hand_reference(case):
    res = scoring.select(CASES[case])
    assert scoring.fmt(res) == REF[case]["top3"]
    assert res["eligible"] == REF[case]["eligible"]
    assert scoring.lookup_key(CASES[case]) == REF[case]["key"]


@pytest.mark.skipif(not os.path.exists(PET_MD), reason="external Petlibro reference md not in isolated workspace")
def test_petlibro_reference():
    txt = open(PET_MD, encoding="utf-8").read()
    exp = re.search(r"预期 Top 3.*?```\n(.*?)\n```", txt, re.S).group(1).strip()
    res = scoring.select(PETLIBRO)
    assert scoring.fmt(res) == exp
    assert res["eligible"] == 24
    assert scoring.lookup_key(PETLIBRO) == "D2-C"


def test_t3_all_l1_and_t4_known_behaviour():
    assert all(s["level"] == "L1" for s in scoring.select(CASES["T3"])["slots"])
    t4 = scoring.select(CASES["T4"])["slots"]
    assert t4[2]["item"]["id"] == "S14-3" and t4[2]["item"]["chan_ok"] is False  # documented v0.3 behaviour


def test_scoring_record_top5():
    rec = scoring.scoring_record(PETLIBRO)
    assert rec["key"] == "D2-C" and len(rec["rows"]) == 5 and rec["rest"] == 24 - 5
    assert rec["rows"][0]["id"] == "S09-1" and rec["rows"][0]["result"] == "入选 ①"


def _load_original():
    spec = importlib.util.spec_from_file_location("score_v03_orig", ORIG)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(not os.path.exists(ORIG), reason="external score_v0.3.py not in isolated workspace")
def test_random_parity_with_original_script():
    orig = _load_original()
    rnd = random.Random(20261113)
    q3b_codes = [c for g in scoring.OPT["q3b"].values() for c in g["opts"]]
    for _ in range(3000):
        pain1 = rnd.choice("ABCDEFGHI")
        subs = [c for c in q3b_codes if c[0] == pain1] + ["不确定"]
        ans = dict(category=rnd.choice([None, *"ABCDEFGH"]), stage=rnd.choice("123"),
                   channels=rnd.sample(list("ABCDEFGHIJ"), rnd.randint(1, 4)), pain1=pain1,
                   pain2=rnd.choice([None, *"ABCDEFGHI"]), subpain=rnd.choice(subs), goal=rnd.choice("ABCDEF"),
                   data=rnd.choice("ABCD"), assets=rnd.sample(list("1234567"), rnd.randint(0, 4)),
                   team=rnd.choice("ABC"), tech=rnd.choice("123"))
        assert scoring.fmt(scoring.select(ans)) == orig.fmt(orig.select(ans))
