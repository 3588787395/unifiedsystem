import copy
from v2.seal.viz_template_check import check_visual_templates

BASE = {"tpl": {"name": "tpl", "applies_to": ["factor"], "slot_schema": {"title": "str", "limit": "int"},
                "render": "title + str(limit)", "self_test": lambda: True, "defaults": {"title": "x", "limit": 3}}}

def test_v1_missing_template():
    r = check_visual_templates({}, "factor"); assert not r["ok"] and r["errors"][0]["code"] == "V1"

def test_v2_category_not_applies():
    t = copy.deepcopy(BASE); t["tpl"]["applies_to"] = ["other"]
    assert check_visual_templates(t, "factor")["errors"][0]["code"] == "V2"

def test_v3_bad_slot_schema():
    t = copy.deepcopy(BASE); t["tpl"]["slot_schema"] = []
    assert "V3" in [e["code"] for e in check_visual_templates(t, "factor")["errors"]]

def test_v4_impure_render():
    t = copy.deepcopy(BASE); t["tpl"]["render"] = "open('x')"
    assert "V4" in [e["code"] for e in check_visual_templates(t, "factor")["errors"]]

def test_v5_selftest_fail():
    t = copy.deepcopy(BASE); t["tpl"]["self_test"] = lambda: False
    assert "V5" in [e["code"] for e in check_visual_templates(t, "factor")["errors"]]

def test_v6_param_type_and_missing():
    errs = check_visual_templates(BASE, "factor", {"title": 1})["errors"]
    assert [e["code"] for e in errs] == ["V6", "V6"]
