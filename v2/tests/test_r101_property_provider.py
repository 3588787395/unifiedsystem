"""R101 v25.0 V11：性质推导器可替换，替换后协议校验语义不变（性质只是视图，不是本体）。"""
from __future__ import annotations

from v2.seal.properties import (
    current_property_provider, derive_properties, register_property_provider,
    use_property_provider,
)


def _body():
    return {"id": "p.op", "fn": "sdk.factor.rsi14", "state": None,
            "subscribe": [{"stream": "in.a"}], "produce": [{"stream": "out.b"}],
            "timer": [], "children": [],
            "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
                   "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"},
                   "timer": {"field": "timer"}, "children": {"field": "children"}}}


def test_r101_v25_v11_property_provider_is_replaceable_and_semantics_stay_builtin():
    body = _body()
    builtin = derive_properties(body)
    assert builtin["provider"] == "builtin" and builtin["role"] == "纯算子"
    calls = []

    def custom(cfg):
        calls.append(cfg)
        cfg["role"] = "被篡改"  # 证明 provider 拿到的是深拷贝，不能改原配置
        return {"role": "自定义性质视图", "valence": 7, "view_note": "替换推导器"}

    register_property_provider("r101.alt", custom)
    try:
        use_property_provider("r101.alt")
        assert current_property_provider() == "r101.alt"
        alt = derive_properties(body)
        assert alt["provider"] == "r101.alt" and alt["role"] == "自定义性质视图" and alt["valence"] == 7
        # 协议核心语义（自洽/稳定性/形态/方向/记忆/角色本体）仍来自内置校验，不被视图替换篡改
        assert alt["consistent"] is True and alt["builtin_consistent"] is True
        assert alt["builtin_role"] == "纯算子" and alt["stability"] is True
        assert alt["direction"] == "neutral" and alt["memory"] is False and alt["form"] == builtin["form"]
        assert "role" not in body, "provider 不得修改调用方原配置"
        assert len(calls) >= 1
        # 显式 provider 参数可临时覆盖而不改变全局选择
        from v2.seal.properties import properties_of
        one = properties_of(body, provider="builtin")
        assert one["provider"] == "builtin" and one["role"] == "纯算子"
        assert current_property_provider() == "r101.alt"
    finally:
        use_property_provider("builtin")
    assert current_property_provider() == "builtin"
    restored = derive_properties(body)
    assert restored["provider"] == "builtin" and restored["role"] == "纯算子" and "view_note" not in restored
