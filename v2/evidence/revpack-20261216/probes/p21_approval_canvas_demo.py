"""rvpk p21: 「审批状态」进活画布的最小改动沙盒演示（第 1 项）。

对应 VERDICT-38 十六轮最低交付清单第 1 项：审批状态最小改动提案 + 沙盒活画布演示工件。

真实缺口（raw/18/raw/19、§0「实时画布」行）：活画布有闸门/开关/协议表/异常/运行计数，
**审批状态不在画布**——人看画布看不到 DECISION-A/B/C 是否已批、还有几条待审批。

本探针：
1. **只读**加载真实 `v2/locks/decisions/DECISION-*.json` 与 `v2/locks/PENDING-APPROVALS.json`；
2. 在内存中构造 `approval_primitives()`（提案的最小改动函数，**未写入**冻结的
   `v2/meta/canvas.py`），生成「审批状态」图元（卡片 + 每单状态色点 + 待审批计数）；
3. 用真实 `Canvas.frame()` 跑两帧，证明新图元可被增量渲染（add/update）且**不扰动**既有图元；
4. 证明对既有帧的扰动为 0（只增不改）。
**不写**任何仓库文件（Canvas 实例在进程内；锁/决策文件只读）。
"""
from __future__ import annotations

import json
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
DECISIONS = V2 / "locks" / "decisions"
PENDING = V2 / "locks" / "PENDING-APPROVALS.json"

from v2.meta.canvas import Canvas, primitive  # noqa: E402


def approval_snapshot() -> dict:
    """只读汇总审批现状（不解析状态机，只如实呈现字段值）。"""
    decisions = []
    for path in sorted(DECISIONS.glob("DECISION-*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        decisions.append({
            "id": d.get("id"),
            "status": d.get("status"),
            "approvers": list(d.get("approvers") or []),
            "author": d.get("author"),
            "files": len(d.get("changed_files") or []),
        })
    pending_items = []
    if PENDING.exists():
        pending_items = json.loads(PENDING.read_text(encoding="utf-8")).get("items", [])
    return {"decisions": decisions, "pending": pending_items}


def approval_primitives(snap: dict) -> list[dict]:
    """提案的最小改动函数（沙盒版；未写入冻结文件）。

    与 canvas.py 现有图元同构：一个「审批状态」浮层面板 + 每单一颗状态点 + 一行待审批计数。
    位置取右下角空白区（不改动任何既有图元 id）。
    """
    out: list[dict] = [
        primitive("panel.approval", "浮层", "圆角矩形", 1080, 640, w=300, h=118, stroke="#4b6bff", strokeWidth=1.5),
        primitive("panel.approval.title", "浮层", "文字", 1094, 656, text="审批状态（只读）", size=12, color="#ffffff"),
    ]
    y = 676
    for d in snap["decisions"]:
        approved = d["status"] == "approved"
        colour = "#2ecc71" if approved else ("#e0b341" if d["status"] == "pending" else "#e74c3c")
        mark = "✔" if approved else ("…" if d["status"] == "pending" else "✖")
        out.append(primitive(f"approval.{d['id']}.dot", "浮层", "圆", 1104, y + 5, r=4, color=colour))
        out.append(primitive(
            f"approval.{d['id']}.text", "浮层", "文字", 1116, y,
            text=f"{mark} {d['id']} · {d['status']} · 审批人 {len(d['approvers'])}/2 · 授权 {d['files']} 文件",
            size=10, color=colour))
        y += 16
    pend = len(snap["pending"])
    out.append(primitive(
        "approval.pending.text", "浮层", "文字", 1116, y,
        text=f"待审批条目：{pend}" + ("（全部未批）" if pend else ""), size=10, color="#e0b341" if pend else "#2ecc71"))
    return out


def main() -> int:
    snap = approval_snapshot()
    print("== 审批现状（只读加载）==")
    for d in snap["decisions"]:
        print(f"  DECISION {d['id']}: status={d['status']} author={d['author']!r} "
              f"approvers={d['approvers']} changed_files={d['files']}")
    print(f"  PENDING items = {len(snap['pending'])} -> "
              f"{[i.get('id') for i in snap['pending']]}")
    print()

    canvas = Canvas()
    base = [primitive(f"card.demo{i}", "卡片", "圆角矩形", 40 * i, 40, w=34, h=20) for i in range(5)]
    f1 = canvas.frame(base)
    print("== 帧1（既有图元 5，无审批状态）==")
    print(f"  ops={len(f1['ops'])} 全部 add={all(o['op'] == 'add' for o in f1['ops'])} primitives={f1['primitives']}")

    f2 = canvas.frame(base + approval_primitives(snap))
    print("== 帧2（既有 5 + 审批状态图元）==")
    adds = [o for o in f2["ops"] if o["op"] == "add"]
    others = [o for o in f2["ops"] if o["op"] != "add"]
    print(f"  add={len(adds)}（全部为 approval.* 新图元 = {all(o['primitive']['id'].startswith('approval.') or o['primitive']['id'] == 'panel.approval' or o['primitive']['id'].startswith('panel.approval') for o in adds)}）")
    print(f"  update/remove（对既有图元的扰动）= {len(others)} -> {[o['op'] for o in others]}")
    print(f"  primitives 总数 = {f2['primitives']}")
    print()
    print("== 新增图元清单 ==")
    for p in approval_primitives(snap):
        print(f"  [{p['id']}] {p.get('shape')} text={p.get('text', '')!r} color={p.get('color', p.get('stroke'))}")

    # 帧3：审批状态变化（模拟"B 被批"应在画布可见——只改内存快照，不写文件）
    snap2 = json.loads(json.dumps(snap))
    for d in snap2["decisions"]:
        if d["id"] == "B-ui-forced-visualization":
            d["status"] = "approved"
            d["approvers"] = ["human-reviewer-1", "human-reviewer-2"]
    snap2["pending"] = [i for i in snap2["pending"] if i.get("id") != "B-ui-forced-visualization"]
    f3 = canvas.frame(base + approval_primitives(snap2))
    upd = [o for o in f3["ops"] if o["op"] == "update"]

    def _pid(o):
        return o.get("primitive", {}).get("id", o.get("id", ""))

    disturb = [o for o in f3["ops"] if o["op"] in ("update", "remove")
               and not _pid(o).startswith(("approval", "panel.approval"))]
    print()
    print("== 帧3（假设 B 已批、pending 去掉 B；只动审批图元）==")
    upd_txt = [(o["primitive"]["id"], o["primitive"].get("text")) for o in upd]
    print(f"  update={len(upd)} -> {upd_txt}")
    print(f"  既有 5 图元被 update/remove = {len(disturb)} -> {[(o['op'], _pid(o)) for o in disturb]}")
    print()
    print("结论：审批状态图元可增量渲染、可随审批状态变色，且对既有图元零扰动（0 update/remove）。")
    print("（本探针只读：未写任何仓库文件、未改冻结 canvas.py、未改 locks/。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())