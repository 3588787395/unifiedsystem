# 「审批状态进活画布」最小改动提案 + 沙盒演示（草案 · **未登记 · 待人类裁定**）

> 对应 VERDICT-38 十六轮最低交付清单第 1 项：审批状态最小改动提案 + 沙盒活画布演示工件。
> 本件为**实现侧备料**：给出两段**精确补丁文本**（Part A out-of-seal 注入 / Part B 冻结层渲染）
> 与沙盒演示工件（raw/51，p21）。**未写入**任何仓库文件。应用与签批属人类侧。

## 0. 缺口（事实）
活画布现有图元覆盖闸门/开关/协议表/异常/运行计数（raw/18、raw/19），
「审批状态不在画布」——人看画布**看不到** DECISION-A/B/C 是否已批、还剩几条待审批。
审批现状（raw/51 只读加载实测）：

| DECISION | status | author | approvers | changed_files |
|---|---|---|---|---|
| A-form-bit-order | pending | lead | [] | 1 |
| B-ui-forced-visualization | pending | lead | [] | 9 |
| C-module-switch-compile-elimination-syncviz | pending | lead | [] | 12 |

PENDING-APPROVALS.json：3 项，全部 pending（A/B/C）。

## 1. 改动拆分（关键：两段分属不同冻结域）

| 部分 | 文件 | 冻结域 | 是否需人类批准 | 内容 |
|---|---|---|---|---|
| Part A | `v2/cli.py` | **out-of-seal**（§10.2 明列） | **不需要**（但入库仍需 §10.5 流程与 GATE 核查） | 启动时把 locks/ 的审批现状只读注入 `meta.state["审批状态"]` |
| Part B | `v2/meta/canvas.py` + `v2/meta/meta_body.py` | **冻结组 meta** | **需要**（新 DECISION + 重封 + 人类批准） | 加 `approval_primitives()` 并在 `_primitives()` 末尾 extend |

> 诚实地讲：**光有 Part A 画不出东西**——`_primitives()` 不认识 `审批状态` 这个 state 键，
> 必须有 Part B 才会出现在画布上。所以第 1 项的真正关闭条件 = Part B 获批并实施 + Part A 注入。

## 2. Part A 精确补丁文本（`v2/cli.py`，out-of-seal）

插入位置：现有 L117–123「六件事证据注入」之后（即 L123 `break` 与 L125 `server = ...` 之间）。

```python
    # 审批状态（locks/decisions/*.json + PENDING-APPROVALS.json）只读注入：
    # 与「六件事证据」同构，让画布/详情查询能如实显示审批现状（原始字段值，不派生不解释）。
    _dec_dir = ROOT / "locks" / "decisions"
    _approval: dict[str, Any] = {"decisions": [], "pending": []}
    if _dec_dir.is_dir():
        for _p in sorted(_dec_dir.glob("DECISION-*.json")):
            try:
                _d = json.loads(_p.read_text(encoding="utf-8"))
            except ValueError:
                continue
            _approval["decisions"].append({
                "id": _d.get("id"), "status": _d.get("status"),
                "author": _d.get("author"), "approvers": list(_d.get("approvers") or []),
                "changed_files": len(_d.get("changed_files") or []),
            })
    _pend = ROOT / "locks" / "PENDING-APPROVALS.json"
    if _pend.exists():
        try:
            _approval["pending"] = [i.get("id") for i in json.loads(_pend.read_text(encoding="utf-8")).get("items", [])]
        except ValueError:
            _approval["pending"] = []
    meta.state["审批状态"] = _approval
```

依赖：`json`、`Any`、`ROOT` 均已在 cli.py 现有作用域内（L122 已用 `json.loads`）。
只读：不写 locks/、不缓存、不解释状态机。

## 3. Part B 精确补丁文本（冻结组 meta；**示意用，需 DECISION**）

### 3.1 `v2/meta/canvas.py`：新增函数（放在 `link_primitives` 之后、`class Canvas` 之前）

```python
def approval_primitives(state: dict[str, Any]) -> list[dict[str, Any]]:
    """审批状态浮层：每张 DECISION 一颗状态点（approved=绿 / pending=黄 / 其他=红）+ 一行待审批计数。

    数据来自 `state["审批状态"]`（cli.py 只读注入），只呈现原始字段，不派生判定。
    位置取右下角空白区，id 以 `approval.` / `panel.approval` 前缀命名，不与既有图元冲突。
    """
    out: list[dict[str, Any]] = [
        primitive("panel.approval", "浮层", "圆角矩形", 1080, 640, w=300, h=118, stroke="#4b6bff", strokeWidth=1.5),
        primitive("panel.approval.title", "浮层", "文字", 1094, 656, text="审批状态（只读）", size=12, color="#ffffff"),
    ]
    y = 676
    for d in state.get("decisions") or []:
        status = d.get("status")
        colour = {"approved": "#2ecc71", "pending": "#e0b341"}.get(status, "#e74c3c")
        mark = {"approved": "✔", "pending": "…"}.get(status, "✖")
        did = d.get("id")
        out.append(primitive(f"approval.{did}.dot", "浮层", "圆", 1104, y + 5, r=4, color=colour))
        out.append(primitive(
            f"approval.{did}.text", "浮层", "文字", 1116, y,
            text=f"{mark} {did} · {status} · 审批人 {len(d.get('approvers') or [])}/2 · 授权 {d.get('changed_files', 0)} 文件",
            size=10, color=colour))
        y += 16
    pend = len(state.get("pending") or [])
    out.append(primitive(
        "approval.pending.text", "浮层", "文字", 1116, y,
        text=f"待审批条目：{pend}" + ("（全部未批）" if pend else ""),
        size=10, color="#e0b341" if pend else "#2ecc71"))
    return out
```

### 3.2 `v2/meta/meta_body.py`：`_primitives()` 末尾 extend

在 `_primitives()` 的 `return prims ...` 之前加一行（保持既有返回结构不变）：

```python
        prims.extend(canvas_mod.approval_primitives(self.state.get("审批状态") or {}))
```

或若不愿新增 import：`from v2.meta import canvas as canvas_mod` 放进文件既有 import 区。
（若 `approval_primitives` 直接定义在 meta_body 内则无需新 import；两种写法等价，取冻结面更小的一种由人类裁定。）

## 4. 沙盒演示工件（raw/51，p21）——证明「不改冻结文件也能先验证行为」

p21 在进程内构造同一函数（**未写入** canvas.py）、用真实 `Canvas.frame()` 跑三帧：

| 帧 | 内容 | 结果 |
|---|---|---|
| 帧1 | 既有 5 图元 | ops=5，全 add |
| 帧2 | 既有 5 + 审批 9 图元 | add=9（全为 approval.*）；对既有图元 **update/remove = 0**；primitives=14 |
| 帧3 | 假设「B 已批 + pending 去掉 B」 | update=3（仅 B 的点/文本与待审批计数行）；既有图元扰动 **0** |

新增 9 图元清单与文案见 raw/51 L20–29（例：`approval.B-…text = '… B-ui-forced-visualization · pending · 审批人 0/2 · 授权 9 文件'`，
帧3 变为 `'✔ B-ui-forced-visualization · approved · 审批人 2/2 · 授权 9 文件'`）。

**证明的事**：审批图元可被 `Canvas.frame()` 增量渲染；审批状态变化只更新审批自身图元；
对既有图元**零扰动**（不破坏现有画布行为，回归面 = 0 既有图元受影响）。

## 5. 边界与不能宣称
- 本提案**未登记、未实施**；Part B 属冻结组改动，须新 DECISION + 重封 + 人类批准；
- 沙盒演示**不等于**已在活画布上线（当前 cli.py 无注入、canvas.py 无该函数）；
- 演示中的「假设 B 已批」是内存快照，**未修改**任何 DECISION JSON / PENDING-APPROVALS.json；
- 实施后仍需 §10.5 的重封与 `lock.py status`/`verify` 复核（第 4 项 raw/47 已证修复版判据）。

---
*本件为十六轮实现侧备料；登记、实施、重封均待人类指令。*