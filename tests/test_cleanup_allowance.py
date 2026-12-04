from datetime import date

from tools.field_management import cleanup_allowance as ca


def seasons():
    return ca.parse_settings([ca.SETTINGS_HEADER] + ca.default_settings_rows())


def test_roundtrip_defaults():
    ss = seasons()
    tp = next(s for s in ss if s.area == "台北")
    assert tp.phases[1].thresholds == [100, 130]
    assert tp.phases[2].tier_add[5] == [45, 55]
    ty = next(s for s in ss if s.area == "桃園")
    assert ty.phases[2].thresholds == [75, 90, 113]
    assert ty.phases[1].holiday[4] == 65


def test_find_season_by_month():
    ss = seasons()
    assert ca.find_season(ss, "台北", "202612").label == "2026"
    assert ca.find_season(ss, "台北", "202702").label == "2026"
    assert ca.find_season(ss, "台北", "202611") is None
    assert ca.find_season(ss, "台中", "202612").label == "2026"
    assert ca.find_season(ss, "新竹", "202701").phases[2].thresholds == [60, 75, 90]


def test_taipei_matches_existing_formula_shape():
    tp = ca.find_season(seasons(), "台北", "202612")
    wd, we, ev = ca.part_formulas(tp.phases[1], "台北", 3)
    assert wd == ("=X3+CHOOSE(MIN(MAX(N(W3),0),5)+1,10,20,20,30,30,30)"
                  "+IF(N(N3)>=130,CHOOSE(MIN(MAX(N(W3),0),5)+1,35,35,35,45,45,45),"
                  "IF(N(N3)>=100,CHOOSE(MIN(MAX(N(W3),0),5)+1,25,25,25,35,35,35),0))")
    assert (we, ev) == ("=AA3", "=AB3")
    _, we2, ev2 = ca.part_formulas(tp.phases[2], "台北", 7)
    assert (we2, ev2) == ("=AD7", "=AE7")


def test_taoyuan_weekend_and_no_evening():
    ty = ca.find_season(seasons(), "桃園", "202701")
    wd, we, ev = ca.part_formulas(ty.phases[1], "桃園", 4)
    assert "IF(N(N4)>=150,35,IF(N(N4)>=120,25,IF(N(N4)>=90,15,0)))" in wd
    assert we == "=X4+CHOOSE(MIN(MAX(N(W4),0),5)+1,45,45,55,55,65,65)"
    assert ev == ""


def test_allowance_formula_and_updates():
    tiers = ca.parse_tiers([ca.TIERS_HEADER] + ca.default_tier_rows())
    f = ca.allowance_formula(tiers[("台北", "202701")], 3)
    assert f.startswith('=IFNA(IF(OR(C3="5星",C3="4星",C3="3星"),IF(N(N3)>=240,5760,IF(N(N3)>=216,5184')
    data = ca.build_updates("202701調薪資料", "台北", "202701", 5,
                            ca.find_season(seasons(), "台北", "202701"), tiers[("台北", "202701")])
    assert [d["range"] for d in data] == ["'202701調薪資料'!O3:O5", "'202701調薪資料'!AA3:AC5",
                                           "'202701調薪資料'!AD3:AF5"]
    assert ca.build_updates("x", "台北", "202611", 5, None, None) == []


def test_areas_for_user():
    assert ca.areas_for_user("jenny@lemon") == ["台北", "台中", "桃園", "新竹"]
    assert ca.areas_for_user("taipei@lemonclean.com.tw") == ["台北", "台中"]


def test_phase_overlap():
    p = ca.Phase(1, date(2026, 12, 15), date(2027, 1, 21))
    assert p.overlaps("202612") and p.overlaps("202701") and not p.overlaps("202702")


def test_taichung_and_hsinchu_defaults():
    ss = seasons()
    tc = ca.find_season(ss, "台中", "202612")
    wd, we, ev = ca.part_formulas(tc.phases[1], "台中", 3)
    assert "IF(N(N3)>=90,CHOOSE(MIN(MAX(N(W3),0),5)+1,35,35,35,45,45,45),IF(N(N3)>=75," in wd
    assert (we, ev) == ("=AA3", "=AB3")
    hc = ca.find_season(ss, "新竹", "202612")
    wd, we, ev = ca.part_formulas(hc.phases[1], "新竹", 3)
    assert "IF(N(N3)>=120,35,IF(N(N3)>=90,25,IF(N(N3)>=60,15,0)))" in wd
    assert we == "=X3+CHOOSE(MIN(MAX(N(W3),0),5)+1,45,45,55,55,65,65)" and ev == ""
