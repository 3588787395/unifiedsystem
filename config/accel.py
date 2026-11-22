"""任务 18 单元 4（②VU-17、①F7/F8，设计规范 v1.4 13.6/13.11）：四层加速体系与
函数加速判定清单十项——诚实裁决（禁桩：未做即未做，证据带文件:行号）。

四层（13.6.5 排查顺序）：算法层→实现层→架构层→硬件层。
十项（13.11.1-13.11.10）：accel_checklist() 逐项 verdict ∈ {pass, partial, fail,
not_applied}＋evidence；运行时证据（交叉验证 all_pass、热点分配计数）由调用方
（run.py accel_view）注入，本模块只持静态注册表与判定逻辑。
"""

from __future__ import annotations

ACCEL_VERSION = "v1"

# 四层注册表：13.6.1-13.6.4，每层 goal/means/evidence（文件:行号）
FOUR_LAYERS = [
    {
        "key": "algorithm",
        "name": "算法层（13.6.1）",
        "goal": "把每次更新复杂度从 O(window) 降到 O(1) 或 O(log n)",
        "means": ["Welford 增删", "单调队列滚动极值", "双累加器 VWAP", "EMA/RSI 递推", "P² 流式分位数"],
        "verdict": "pass",
        "evidence": [
            "formulas/family_b.py:184 rolling_var（Welford 环形增删）",
            "formulas/family_b.py:339/360 rolling_max/min（单调双端队列均摊 O(1)）",
            "formulas/family_b.py:684 vwap（双累加器）",
            "config/xvalidate.py run_xvalidate（增量 vs 批量交叉验证，13.5.2）",
            "config/slots.py L 槽模式（buf/window/ema/closes/history/returns——状态归属 L 槽）",
        ],
    },
    {
        "key": "implementation",
        "name": "实现层（13.6.2）",
        "goal": "消灭解释器开销与动态分派（向量化/JIT/原生内核/SIMD/编译期特化）",
        "means": ["候选选型属详细设计：向量化、JIT、原生内核、SIMD、编译期特化"],
        "verdict": "fail",
        "evidence": [
            "诚实裁决：当前 formulas/ 全部纯 Python 解释执行，生产热点未选型向量化/JIT/原生内核/SIMD/编译期特化之一（13.11.8 → 否）",
            "config/xvalidate.py inc_ns/batch_ns 提供逐对耗时基线（选型前测量在）",
        ],
    },
    {
        "key": "architecture",
        "name": "架构层（13.6.3）",
        "goal": "减少跨边界调用、路由判断与队列开销",
        "means": ["折叠内联", "批处理", "B 槽预展开", "编译期执行计划", "E 槽列式", "S 槽 O(1)"],
        "verdict": "pass",
        "evidence": [
            "sdk/composite.py:242 expanded_children（B 槽预展开——19.11 构造期展开）",
            "engine 批处理：iterate 单 fn 调用收全部事件（core.py:146）",
            "config/linter.py lint_graph（结构 linter＝编译期执行计划检查）",
            "config/slots.py E/S 槽模式（实体/计数器 O(1) 摘要）",
        ],
    },
    {
        "key": "hardware",
        "name": "硬件与工程层（13.6.4）",
        "goal": "热点路径零分配、预热、亲和性——让已快代码不在 CPU 上浪费",
        "means": ["热点路径零分配", "预分配缓冲", "预热", "CPU 亲和性", "冷热路径分离"],
        "verdict": "partial",
        "evidence": [
            "run.py:631-647 sys.getallocatedblocks 热点帧分配计数（任务 17 缺口 12 通道在）",
            "_FnSampler 每调用 alloc 采样（任务 18 单元 4：recent[].alloc）",
            "诚实裁决：日志/诊断走冷路径 ✓（debug-views 门控）；CPU 亲和性/缓存行对齐未做（13.6.4 部分）",
        ],
    },
]

# 13.11 十项：id/text/verdict/evidence；verdict ∈ pass/partial/fail/not_applied
ACCEL_CHECKLIST = [
    {"id": "13.11.1", "text": "函数是否归入 A/B/C/D 之一？",
     "verdict": "pass",
     "evidence": ["formulas/family_a.py..family_d.py 四模块", "run.py _FnSampler._family_of（族别＝模块尾字母）"]},
    {"id": "13.11.2", "text": "形态 A 无隐式状态？形态 B 状态在 L 槽并随快照？",
     "verdict": "pass",
     "evidence": ["formulas/family_a.py 纯函数（无模块级可变状态）", "config/slots.py L 槽（buf/window/last_weights/ema/closes/history/returns）＋引擎 state 平铺快照"]},
    {"id": "13.11.3", "text": "形态 B 是否 O(1)/O(log n) 增量算法？是否与批量交叉验证？",
     "verdict": "runtime",
     "evidence": ["formulas/family_b.py rolling_*（环形/Welford/单调队列均摊 O(1)）", "config/xvalidate.py run_xvalidate——运行时结果由 accel_view 注入（11 精确对＋1 近似对）"]},
    {"id": "13.11.4", "text": "是否不订阅、不产出、不注册定时？",
     "verdict": "pass",
     "evidence": ["formulas 函数签名只收 (state, x[, params])——无 bus/timer 接线（纯函数面）"]},
    {"id": "13.11.5", "text": "是否不跨统一体共享可变状态？",
     "verdict": "pass",
     "evidence": ["状态经参数显式传入传出（fn(state,[events]) 单签名）；无模块级共享可变对象"]},
    {"id": "13.11.6", "text": "是否不改引擎代码、不改统一体签名、不新增扩展点？",
     "verdict": "pass",
     "evidence": ["任务 18 约束：engine/sdk/formulas/bodies 零改动（本任务全程只改 run.py/config/ui/tests）"]},
    {"id": "13.11.7", "text": "热点路径是否零分配？是否预热？",
     "verdict": "partial",
     "evidence": ["run.py:631-647 分配计数通道 ✓＋_FnSampler recent[].alloc 每调用采样 ✓；开盘前 JIT/分支预热未做（诚实）"]},
    {"id": "13.11.8", "text": "生产热点是否已选型向量化/JIT/原生内核/SIMD/编译期特化之一？",
     "verdict": "fail",
     "evidence": ["未选型——纯 Python 解释执行（诚实裁决；选型属详细设计 13.7.5）"]},
    {"id": "13.11.9", "text": "研究路径与生产路径是否分离且共享同一函数契约？",
     "verdict": "pass",
     "evidence": ["config/xvalidate.py 批量重算＝研究路径；formulas.family_b 增量＝生产路径；同一函数契约（同一 family_b 函数）"]},
    {"id": "13.11.10", "text": "是否未引入第二套调度器、独立算子引擎或函数名动态分派？",
     "verdict": "pass",
     "evidence": ["无第二套调度器/独立算子引擎（0.5 卡片唯一语法矩阵行 ✅）；函数名分派仅 lint/pattern 静态注册表"]},
]


def accel_checklist(xvalidate: dict | None = None) -> list[dict]:
    """十项清单（13.11）；13.11.3 运行时结论由交叉验证结果注入（无则保持 runtime 待跑）。"""
    rows = []
    for item in ACCEL_CHECKLIST:
        row = dict(item)
        if item["id"] == "13.11.3" and xvalidate is not None:
            ok = bool(xvalidate.get("all_pass"))
            row["verdict"] = "pass" if ok else "fail"
            row["evidence"] = list(item["evidence"][:-1]) + [
                "config/xvalidate.py 实跑：seed=%s n=%s——%s 对全过（最差精确 max|Δ|=%s ≤ 1e-12；P² 相对误差 ≤ 5%%）"
                % (xvalidate.get("seed"), xvalidate.get("n"),
                   "全部" if ok else "存在未过",
                   xvalidate.get("exact_worst_diff"))]
        rows.append(row)
    return rows


def accel_summary(xvalidate: dict | None = None) -> dict:
    """右下角摘要＋加速层标签页数据源（graph() 内嵌轻量静态部分）。"""
    checklist = accel_checklist(xvalidate)
    counts = {"pass": 0, "partial": 0, "fail": 0, "runtime": 0}
    for row in checklist:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    return {
        "version": ACCEL_VERSION,
        "four_layers": [dict(layer) for layer in FOUR_LAYERS],
        "checklist": checklist,
        "checklist_counts": counts,
        # 交叉验证运行时面（VU-14/F4）：增量 vs 批量逐对 max|Δ|（13.5.2）
        "xvalidate": xvalidate,
        "xvalidate_available": True,
    }
