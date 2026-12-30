"""开发即可视化 v18.0：完成看六件事（不看 AI 声明）的真实门禁。

C1 产物文件存在；C2 重新生成哈希一致；C3 测试通过；C4 端到端跑出数据；
C5 快照能恢复；C6 删掉任一顶层统一体，其余仍能编译运行。
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from .program_meta import ProgramMeta


def _check(cid: str, name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"id": cid, "name": name, "ok": bool(ok), "detail": detail}


def six_checks(config_dir: str | Path, *, programs_dir: str | Path | None = None) -> dict[str, Any]:
    config_dir = Path(config_dir)
    tmp = Path(tempfile.mkdtemp(prefix="completion-"))
    checks: list[dict[str, Any]] = []
    try:
        meta = ProgramMeta(config_dir, programs_dir=programs_dir, artifact_dir=tmp)
        g1 = meta.generate()
        g2 = meta.generate()
        path = Path(g1["path"]) if g1.get("path") else None
        checks.append(_check("C1", "产物文件存在", bool(path and path.is_file()),
                             str(path or "generate 未产出文件")))
        checks.append(_check("C2", "重新生成哈希一致",
                             bool(g1.get("ok") and g2.get("ok") and g1.get("artifact_hash") and g1["artifact_hash"] == g2.get("artifact_hash")),
                             f"{g1.get('artifact_hash')} == {g2.get('artifact_hash')}"))
        t = meta.test()
        checks.append(_check("C3", "测试通过", bool(t.get("ok")), str(t.get("problems") or "ok")))
        # C4 端到端真跑出输出事件
        c4_ok, c4_detail = False, "未运行"
        try:
            from ..runtime.program_spawn import spawn_program
            from ..engine.engine import dispatch
            rt = spawn_program(clock=lambda: 0.0, config_dir=config_dir, programs_dir=programs_dir)
            eng = rt["engine"]
            target = None
            for unit in rt["plan"].subscriptions:
                if unit.get("stream") in eng.bus.streams:
                    target = unit["stream"]
                    break
            if target is None:
                c4_detail = "无可发布输入流"
            else:
                payload = {"value": 1}
                env = eng._envelope("Event", "sample", "completion", payload, 0.0)
                eng.publish(target, env)
                for _ in range(16):
                    before = len(eng.event_trace)
                    dispatch(eng, tick=False, max_rounds=64)
                    if len(eng.event_trace) == before:
                        break
                outputs = [o for rec in eng.event_trace for d in (rec.get("deliveries") or [])
                           for o in (d.get("outputs") or [])]
                if not outputs:
                    # 定时驱动配置：发布样本不足以触发计时源时，推进真实时钟让引擎唯一定时器投递
                    now = [float(eng.clock())]
                    eng.clock = lambda: now[0]
                    for _step in range(8):
                        now[0] += 1.0
                        dispatch(eng, tick=True, max_rounds=64)
                    outputs = [o for rec in eng.event_trace for d in (rec.get("deliveries") or [])
                               for o in (d.get("outputs") or [])]
                c4_ok = bool(outputs)
                c4_detail = f"stream={target} outputs={len(outputs)}"
        except Exception as exc:
            c4_detail = f"{type(exc).__name__}: {exc}"
        checks.append(_check("C4", "端到端跑出数据", c4_ok, c4_detail))
        # C5 快照往返恢复
        c5_ok, c5_detail = False, "未运行"
        try:
            rt = spawn_program(clock=lambda: 0.0, config_dir=config_dir, programs_dir=programs_dir)
            eng = rt["engine"]
            snap = eng.snapshot()
            for bid, body in eng.bodies.items():
                body.state = type(body.state)(owner=bid)
            restored = eng.restore()
            c5_ok = bool(snap) and isinstance(restored, dict) and all(bid in restored for bid in eng.bodies)
            c5_detail = f"bodies={sorted(restored) if isinstance(restored, dict) else []}"
        except Exception as exc:
            c5_detail = f"{type(exc).__name__}: {exc}"
        checks.append(_check("C5", "快照能恢复", c5_ok, c5_detail))
        # C6 删除任一顶层统一体，其余仍能编译运行
        c6_ok, c6_details = True, []
        try:
            from .config_loader import load_config
            cfg = load_config(config_dir)
            top_ids = [b.get("id") for b in cfg.get("bodies") or [] if isinstance(b, dict)]
            if len(top_ids) < 2:
                c6_ok = False
                c6_details.append("少于 2 个顶层统一体，无法验证删掉一个其余仍能跑")
            for rid in top_ids if len(top_ids) >= 2 else []:
                test_dir = tmp / f"delete-{rid}"
                shutil.copytree(config_dir, test_dir / "config")
                target_dir = test_dir / "config" / "bodies" / str(rid)
                if target_dir.is_dir():
                    shutil.rmtree(target_dir)
                rep = ProgramMeta(test_dir / "config", programs_dir=programs_dir).validate()
                if not rep.get("ok"):
                    c6_ok = False
                    c6_details.append(f"删 {rid} 后校验失败: {rep.get('problems')}")
                else:
                    rt = spawn_program(clock=lambda: 0.0, config_dir=test_dir / "config", programs_dir=programs_dir)
                    if not rt["engine"].bodies:
                        c6_ok = False
                        c6_details.append(f"删 {rid} 后无运行单元")
                    else:
                        c6_details.append(f"删 {rid} 后剩余 {sorted(rt['engine'].bodies)} 可运行")
        except Exception as exc:
            c6_ok = False
            c6_details.append(f"{type(exc).__name__}: {exc}")
        checks.append(_check("C6", "删掉它别的还能跑", c6_ok, "; ".join(c6_details)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "all_green": all(c["ok"] for c in checks)}
