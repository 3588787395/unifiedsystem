"""R83：设计器/注册表事件动作与查询从宿主 Workbench 私有方法迁至资源线 workbench_ops，
生成产物只依赖资源线算子 + 宿主公开定义 API，不再回调宿主私有方法（非阻断观察收口）。"""
from __future__ import annotations
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_no_host_private_workbench_event_methods_in_impl_or_generated():
    for rel in ("v2/workbench.py", "v2/resources/operators.py", "v2/resources/codegen_templates.py",
                "v2/artifacts/workbench.designer.generated.py", "v2/artifacts/workbench.registry.generated.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "_designer_event_action" not in text, rel
        assert "_registry_event_query" not in text, rel
    assert "def _designer_event_action" not in (ROOT / "v2/workbench.py").read_text(encoding="utf-8")
    assert "def _registry_event_query" not in (ROOT / "v2/workbench.py").read_text(encoding="utf-8")


def test_generated_workbench_bodies_import_resource_line_ops():
    dp = (ROOT / "v2/artifacts/workbench.designer.generated.py").read_text(encoding="utf-8")
    rp = (ROOT / "v2/artifacts/workbench.registry.generated.py").read_text(encoding="utf-8")
    assert "from v2.resources.workbench_ops import designer_event_action" in dp
    assert "result = designer_event_action(wb, action, data)" in dp
    assert "from v2.resources.workbench_ops import registry_event_query" in rp
    assert "result = registry_event_query(wb, query)" in rp
    ops_src = (ROOT / "v2/resources/operators.py").read_text(encoding="utf-8")
    # R100-09/ARCH-03：旧同名兼容 factory 条目已删除，三服务体的实现只来自生成产物与 workbench_ops
    for removed in ("sdk.workbench.designer", "sdk.workbench.registry", "sdk.test.runner"):
        assert removed not in ops_src, removed
    # 资源模块真实存在且可独立 import，不反向依赖 workbench（避免循环依赖）
    mod_src = (ROOT / "v2/resources/workbench_ops.py").read_text(encoding="utf-8")
    assert "import" in mod_src and "from ..workbench" not in mod_src and "v2.workbench" not in mod_src


def test_resource_line_ops_drive_workbench_event_flow_with_public_host_api_only():
    from v2.resources.workbench_ops import designer_event_action, registry_event_query
    from v2.workbench import Workbench
    tmp = Path(tempfile.mkdtemp())
    try:
        c = tmp / "config"; a = tmp / "artifacts"; shutil.copytree(ROOT / "v2/config", c); shutil.copytree(ROOT / "v2/artifacts", a)
        wb = Workbench(c, a)
        out = designer_event_action(wb, "state", {})
        assert isinstance(out, dict) and out.get("ok") is True and out.get("slots") and isinstance(out.get("topology"), dict)
        reg = registry_event_query(wb, "snapshot")
        assert reg.get("ok") is True and reg.get("total") == len(reg.get("bodies") or []) and reg.get("total", 0) >= 17
        assert len(reg.get("config_digest") or "") == 64
        # 经主引擎事件流：两次 dispatch 各让对应配置体计数 +1
        rt = wb._unified_runtime(); d0 = rt["designer"].state.get("commands", 0); r0 = rt["registry"].state.get("queries", 0)
        s = wb.designer_state(); q = wb.registry_dispatch("snapshot")
        assert s.get("ok") is not False and q.get("ok") is True
        assert rt["designer"].state.get("commands", 0) == d0 + 1
        assert rt["registry"].state.get("queries", 0) == r0 + 1
        # 未知动作/查询仍由资源算子显式返回失败，不吞异常
        bad = designer_event_action(wb, "no_such_action", {})
        assert bad.get("ok") is False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
