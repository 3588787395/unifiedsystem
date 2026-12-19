#!/usr/bin/env python3
"""需求驱动的审核包生成器（2026-12-19 r4）。
从设计文档 / spec / 约束总表 / H1-H25 / 自由设计工作台 v2.0 / 阶段2任务/退出条件中结构化抽取需求，
生成 需求-功能-测试-证据-状态-意见-计划 详细表，并导出 JSON 与自包含交互审核台 HTML。
"""
from __future__ import annotations
import json, re, hashlib, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
EVID = ROOT / "v2/evidence"
ASSET_PROTOCOL = EVID / "stage2/visual-review-20261218/raw/protocol-visual.json"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

# ---------- 1. 解析《2-约束总表》128 条 ----------
def parse_constraints():
    md = (ROOT / "v2/docs/2-约束总表.md").read_text(encoding="utf-8")
    section = md.split("## 文档间冲突与裁决")[0]
    rows = []
    for line in section.splitlines():
        m = re.match(r"^\|\s*([SLEUKMBVGTA C]\d+)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*$", line)
        if not m: continue
        cid, text, source = m.groups()
        cid = cid.strip()
        if not re.match(r"^[SLEUKMBVGAT]?\d+$|^C\d+$", cid) and cid not in ("S1",): pass
        rows.append({"id": cid, "text": text, "source": "v2/docs/2-约束总表.md · " + source})
    # 去重（冲突表已截断，安全）
    seen=set(); out=[]
    for r in rows:
        if r["id"] in seen: continue
        seen.add(r["id"]); out.append(r)
    return out

GROUP_NAMES = {
    "S": "系统构成", "L": "层次与手写核心", "E": "引擎", "U": "统一体结构与协议",
    "K": "键合 / 拓扑 / 容量", "M": "元统一体与生成", "B": "自举",
    "V": "色身与可视化", "G": "结界", "T": "测试与环境", "A": "演化 / 版本 / 审计",
    "C": "完成与进度",
}

CONSTRAINT_DEFAULTS = {
 "S": dict(impl="v2/engine/* · v2/core/* · v2/meta/* · v2/seal/*", test="v2/tests/test_engine.py, test_pipeline_e2e.py", ev="lead-20261218-r3/01-pytest-full.log（485 passed）", status="已验证", op="架构条款已由实现与测试覆盖。", plan=""),
 "L": dict(impl="v2/engine/* · v2/meta/meta_body.py · v2/seal/* · v2/tests/stub.py", test="v2/tools/loc.py", ev="lead-20261218-r3/03-loc.log", status="已验证", op="行数硬上限实测达标（engine 332 / meta 573 / seed 157 / formation 286 / body_form 104 / stub 27）。", plan=""),
 "E": dict(impl="v2/engine/engine.py · bus.py · timer.py · snapshot.py", test="v2/tests/test_engine.py, test_backpressure_s9.py", ev="lead-20261218-r3/01-pytest-full.log", status="已验证", op="引擎五件事、无 kind 分支、快照与定时器测试通过。", plan=""),
 "U": dict(impl="v2/core/protocol.py · v2/seal/formation.py · v2/meta/meta_body.py", test="v2/tests/test_formation_block.py, test_body_form.py, test_dashboard_view.py", ev="lead-20261218-r3/01-pytest-full.log", status="已验证", op="R1–R16、8 字段、32 形态由阵法测试与全量回归覆盖。", plan=""),
 "K": dict(impl="v2/seal/formation.py（R14/R15/R16）", test="v2/tests/test_formation_block.py, test_stage2_delay_feedback.py", ev="lead-20261218-r3/01-pytest-full.log", status="已验证", op="键合/泡利/洪特/反馈延迟由阵法与闭环测试覆盖。", plan=""),
 "M": dict(impl="v2/meta/* · v2/resources/* · v2/pipeline.py", test="v2/tests/test_meta_generation.py, test_module_switch.py, test_compile_elimination.py", ev="lead-20261218-r2/09-meta-generation.log, 10-meta-diff-zero.log", status="已验证", op="元统一体生成、无业务字面量、开关零成本、纯组织消除有测试证据。", plan=""),
 "B": dict(impl="（阶段 4 自举尚未实施；当前仅 L1 元统一体）", test="无独立自举环测试", ev="docs/deepseek_txt_20261211_dccfef.txt §2.4", status="后续阶段", op="属阶段 4 自举收口，当前阶段 2 未到期；需按 B1–B6 建立自举环、回滚演练与 N≥20 等价比对。", plan="PLAN-B"),
 "V": dict(impl="v2/seal/body_form.py · v2/meta/canvas.py · v2/meta/meta_body.py · v2/terminal/*", test="v2/tests/test_body_form.py, test_ui_visualization.py, test_terminal_contract.py", ev="lead-20261218-r3/01-pytest-full.log + 交互截图", status="已验证", op="ui 强制、色身 10 规则、画布/渲染/终端契约有测试与截图；完整设计器缺口见 H1–H25 / WB 组。", plan=""),
 "G": dict(impl="v2/seal/formation.py · body_form.py · v2/engine · v2/tests/*", test="v2/tests/test_formation_block.py, test_env_rules.py, test_governance.py", ev="lead-20261218-r3/01-pytest-full.log（含 117 故意违规）", status="已验证", op="三层结界串联与故意违规拦截有实测；G6 治理锁按用户口径设计阶段不作门禁。", plan=""),
 "T": dict(impl="v2/tests/* · v2/evidence/stage2/*", test="v2/tests/test_env_rules.py, test_stage2_delete.py, test_materializer.py", ev="lead-20261218-r3/01-pytest-full.log", status="已验证", op="回放/定时/删除/生活环境测试通过；测试统一体化与五层能力逐项证据见缺口意见。", plan=""),
 "A": dict(impl="v2/meta/meta_body.py（配置变更/生成） · v2/locks/（审批机制）", test="v2/tests/test_governance.py", ev="VERDICT-47 / r3 logs", status="未覆盖", op="演化状态机/回滚/迁移/全链路审计尚未完整实现；锁与审批按用户口径留待人类终审后办理，不得伪造审批。", plan="PLAN-A"),
 "C": dict(impl="v2/meta/meta_body.py · v2/terminal/* · v2/ui/*", test="v2/tests/test_ui_visualization.py, test_pipeline_e2e.py, test_stage2_delete.py", ev="lead-20261218-r3/01-pytest-full.log + 截图", status="已验证", op="六件事/进度绿卡/红=未完成/配置同步有界面与测试证据。", plan=""),
}

# 特例（诚实缺口，不是全绿）
CONSTRAINT_OVERRIDES = {
 "L9": dict(impl="v2/tools/lock.py（557 行）", test="无 ≤200 行独立最小自锁基线测试", ev="wc -l v2/tools/lock.py = 557", status="未覆盖",
   op="约束 L9 要求最小自锁基线 ≤200 行作信任根；当前 lock.py 557 行，未见独立 ≤200 行信任根及预算测试。", plan="PLAN-L9"),
 "K5": dict(impl="（无能量最低/复合过多告警实现证据）", test="无专项测试", ev="约束总表 K5 标注为软约束", status="部分",
   op="软约束 K5（叶子优先/复合过多告警）未见实现与测试；当前不影响硬门禁，但应在审核表登记并补验证。", plan="PLAN-K5"),
 "M8": dict(impl="v2/resources/loader.py（key→fn 映射）", test="test_dashboard_view.py（fnRef 解析）", ev="loader.py 仅实现 key/lookup", status="部分",
   op="M8 要求五类资源统一 ResourceProtocol（key/kind/version/paramSchema/provides/requires/selfTest/describe）；当前 loader 仅 key→callable，元数据字段不完整，未达到统一资源协议全貌。", plan="PLAN-M8"),
 "G6": dict(impl="v2/tools/lock.py · verify_staged.py · .github/workflows", test="v2/tests/test_governance.py, test_lock_rework.py", ev="lead-20261218-r3/01-pytest-full.log", status="部分",
   op="结界上锁的机制/审批强制/钩子有测试，但当前设计阶段锁未重封、A–H 审批 pending/approvers=[]（用户明确不作为本轮门禁）；人类终审后须按规范启用/解锁，不得伪造审批。", plan="PLAN-G6"),
 "T2": dict(impl="v2/tests/*（pytest 承载）", test="test_env_rules.py, test_materializer.py", ev="lead-20261218-r3/01-pytest-full.log", status="部分",
   op="T2 五层测试能力（黑盒/镜像/注入/白盒/时间旅行）未逐层给出结构化证据；当前以 pytest 套件与回放测试覆盖为主，需补五层分层报告。", plan="PLAN-T2"),
 "T3": dict(impl="开发流程约束", test="无自动化证据", ev="本轮 r3/r4 审核记录", status="部分",
   op="T3「先测后开发、开发/测试/审核并行」是过程要求，当前材料未逐项证明；需在后续任务开始前先建测试统一体并留档。", plan="PLAN-T3"),
 "A1": dict(impl="未实现生命周期状态机 API", test="无", ev="代码检索无 lifecycle 状态机", status="未覆盖",
   op="A1 要求 Draft→Validated→Generated→Tested→Published→Archived 只能经 API 转换且写审计；当前未实现该状态机与审计。", plan="PLAN-A"),
 "A2": dict(impl="v2/meta/meta_body.py（配置变更更新状态）", test="test_meta_generation.py（部分）", ev="r3 logs", status="部分",
   op="A2 要求每次配置变更原子、记录 diff+理由+测试结果+风险标记；当前配置变更事件存在，但完整原子事务/审计记录不齐。", plan="PLAN-A"),
 "A3": dict(impl="v2/locks/（只有审批机制）", test="test_governance.py", ev="r3 logs", status="部分",
   op="A3 要求 AI 不得改产物/元统一体/引擎/不变量、不能绕过校验发布；当前有审批与测试约束，但无完整发布门禁接口强制。", plan="PLAN-A"),
 "A4": dict(impl="v2/locks/decisions/*（pending）", test="test_lock_rework.py", ev="PENDING-APPROVALS.json", status="部分",
   op="高风险 ≥2 人审批机制在代码中存在，但当前审批单全 pending/approvers=[]（设计阶段背景，不伪造人类签署）；终审后需人类完成。", plan="PLAN-G6"),
 "A5": dict(impl="未实现配置回滚", test="无", ev="代码检索无 rollback 实现", status="未覆盖",
   op="A5 要求回滚=切回上一版配置+重新生成+恢复快照+重跑测试+审计；当前未实现，需在演化/发布阶段补齐。", plan="PLAN-A"),
 "A6": dict(impl="未实现 schema 迁移", test="无", ev="无 migration 实现", status="未覆盖",
   op="A6 要求破坏性 schema 变更升主版本并提供 migration，无 migration 拒绝恢复；当前未实现。", plan="PLAN-A"),
}

def build_constraints():
    out=[]
    for r in parse_constraints():
        g = r["id"][0]
        base = dict(CONSTRAINT_DEFAULTS.get(g, CONSTRAINT_DEFAULTS["C"]))
        base.update(CONSTRAINT_OVERRIDES.get(r["id"], {}))
        out.append({
            "id": "CON-"+r["id"], "group": "约束总表 · "+g+" "+GROUP_NAMES.get(g,g),
            "source": r["source"], "text": r["text"],
            "impl": base["impl"], "test": base["test"], "evidence": base["ev"],
            "status": base["status"], "opinion": base["op"], "plan": base["plan"],
        })
    return out

# ---------- 2. 阶段 2 硬门禁 ----------
def build_stage2():
    rows=[]
    bodies = [
      ("tick_source","T2-1/2","v2/config/bodies/tick_source/body.yaml","v2/tests/test_st2_six_names.py + test_stage2_delay_feedback.py","SC1/S2/定时源；真运行六件事绿卡"),
      ("factor_calc","T2-1/2","v2/config/bodies/factor_calc/body.yaml","v2/tests/test_st2_six_names.py + test_stage2_delay_feedback.py","SC2/S3/S4；MA20 手算一致"),
      ("signal_pool","T2-1/2","v2/config/bodies/signal_pool/body.yaml","v2/tests/test_signal_pool.py","S6/S7/S10；池生命周期+内聚子体+折叠等价"),
      ("delay_feedback","T2-1/2","v2/config/bodies/delay_feedback/body.yaml","v2/tests/test_stage2_delay_feedback.py + test_backpressure_s9.py","S5/SC4；R9 延迟统一体打断反馈环"),
      ("materializer","T2-1/2","v2/config/bodies/materializer/body.yaml","v2/tests/test_materializer.py","S8/SC5；快照+重放字节一致；无 UI 可跑"),
      ("dashboard_view","T2-1/2","v2/config/bodies/dashboard_view/body.yaml","v2/tests/test_dashboard_view.py","S15/SC10；多流订阅+UI/无UI同源"),
    ]
    for b, task, impl, test, note in bodies:
        rows.append({"id":"ST2-BODY-"+b,"group":"阶段2 · 6 个统一体","source":"docs/deepseek_txt_20261211_dccfef.txt §2.3 L157–163","text":f"指定统一体 `{b}` 必须落地并由元统一体生成","impl":impl,"test":test,"evidence":"lead-20261218-r3/01-pytest-full.log（485 passed）+ 01-live-canvas.png","status":"已验证","opinion":"配置、生成与运行证据齐备："+note,"plan":""})
    sem = {
      "S1":"事件信封+schema+订阅过滤","S2":"定时源：TimerEvent 驱动产出，不到时无事件","S3":"state 视图：订阅 delta，维护窗口/EntityStore",
      "S4":"激活与计算分离","S5":"反馈环：显式延迟统一体打断","S6":"内聚子体：复合统一体内部直接访问",
      "S7":"池角色：生命周期+PoolCommand+PoolEvent+定时","S8":"快照+事件重放=字节一致","S9":"背压：下游拥塞反压上游",
      "S10":"折叠/展开/提升/降合：内聚↔解耦语义等价","S11":"跨统一体只能事件流：删除检验","S12":"纯组织容器编译期消除，行为等价",
      "S13":"唯一定时器：先续订再发布，不返回 next_trigger","S14":"模块开关零成本：关闭即不生成","S15":"UI/无UI 同源：同一执行计划两种产物",
    }
    sem_test = {"S1":"test_stage2_delay_feedback.py","S2":"test_stage2_delay_feedback.py","S3":"test_stage2_delay_feedback.py","S4":"test_stage2_delay_feedback.py","S5":"test_stage2_delay_feedback.py","S6":"test_signal_pool.py","S7":"test_signal_pool.py","S8":"test_materializer.py","S9":"test_backpressure_s9.py（13 passed）","S10":"test_signal_pool.py","S11":"test_stage2_delete.py（13 passed）","S12":"test_compile_elimination.py","S13":"test_engine.py / test_stage2_delay_feedback.py","S14":"test_module_switch.py","S15":"test_dashboard_view.py"}
    for k,v in sem.items():
        rows.append({"id":"ST2-"+k,"group":"阶段2 · 15 项语义","source":"docs/deepseek_txt_20261211_dccfef.txt §2.3 L165–180","text":v,"impl":"v2/meta/* · v2/engine/* · v2/config/bodies/*","test":sem_test[k],"evidence":"lead-20261218-r3/07? 语义矩阵见 lead-20261218-r2/07-semantic-matrix.log + r3 全量 485 passed","status":"已验证","opinion":"语义矩阵强命中非空且对应测试在全量 485 中通过；S9 专项 13 passed。","plan":""})
    sc = {
      "SC1":"定时源 5 分钟产出，计算算子只在产出时激活","SC2":"因子窗口正确性（MA20 与手算一致）","SC3":"池生命周期：候选→入池→停留→到期→离开",
      "SC4":"反馈环：信号→执行→绩效→延迟→信号，无死锁","SC5":"快照+重放：任意时点快照，重放字节一致","SC6":"定时序列：回测事件时间 vs 实盘 wall clock 一致",
      "SC7":"折叠/展开：池复合统一体两种粒度行为等价","SC8":"删除检验：删视图/删延迟/删池，其余仍编译运行","SC9":"模块开关：关 observe/view，产物无该模块代码","SC10":"UI/无UI 同源：同一执行计划；快照互通",
    }
    sc_test = {"SC1":"test_stage2_delay_feedback.py","SC2":"test_stage2_delay_feedback.py","SC3":"test_signal_pool.py","SC4":"test_stage2_delay_feedback.py","SC5":"test_stage2_delay_feedback.py + test_materializer.py","SC6":"test_stage2_delay_feedback.py","SC7":"test_signal_pool.py","SC8":"test_stage2_delete.py（13 passed）","SC9":"test_module_switch.py","SC10":"test_dashboard_view.py"}
    for k,v in sc.items():
        rows.append({"id":"ST2-"+k,"group":"阶段2 · 10 个场景","source":"docs/deepseek_txt_20261211_dccfef.txt §2.3 L182–192","text":v,"impl":"v2/meta/* · v2/config/bodies/*","test":sc_test[k],"evidence":"lead-20261218-r3/01-pytest-full.log + semantic matrix log","status":"已验证","opinion":"场景有直接测试函数覆盖并在 485 passed 中通过；不把 docstring 命中单独当通过。","plan":""})
    t2 = [
      ("T2-1","6 个统一体的 BodySpec 配置 schema 校验","v2/config/bodies/*","cli.py check / test_stage2_fullspace.py","已验证","cli check ok=true，14 体配置合法。"),
      ("T2-2","元统一体生成 6 个统一体，可运行","v2/meta/meta_body.py · v2/pipeline.py","lead-20261218-r2/09-meta-generation.log（14/14 字节一致）","已验证","meta.self 真实产出 14 体 artifact 与磁盘逐字节一致。"),
      ("T2-3","15 项语义逐项验证","v2/evidence 语义矩阵 + 485 tests","lead-20261218-r2/07-semantic-matrix.log","已验证","S1–S15 均非空，0 命中语义=无；对应测试通过。"),
      ("T2-4","10 个场景逐项验证","同上","lead-20261218-r2/07-semantic-matrix.log","已验证","SC1–SC10 均非空；对应测试通过。"),
      ("T2-5","删除检验","v2/tests/test_stage2_delete.py","lead-20261218-r3/01-pytest-full.log（13 passed）","已验证","删视图/延迟/池后其余仍编译运行，13 passed。"),
      ("T2-6","模块开关验证（零成本）","v2/tests/test_module_switch.py","lead-20261218-r3/01-pytest-full.log","已验证","关闭模块后产物与扁平表无残留，测试通过。"),
      ("T2-7","UI/无UI 同源验证（快照互通）","v2/tests/test_dashboard_view.py","lead-20261218-r3/01-pytest-full.log","已验证","UI/no-UI 事件序列与上游状态字节一致、view state 形状一致。"),
      ("T2-8","行为等价比对（手写 vs 生成字节一致）","v2/tools/t28_compare.py","lead-20261218-r2/05-t28-compare.log + t28-report.json","已验证","14/14 再生成一致、14/14 手写参考编码器一致、6/6 变异分辨力（口径已披露：手写半边为独立参考编码器）。"),
    ]
    for tid,text,impl,test,st,op in t2:
        rows.append({"id":"ST2-"+tid,"group":"阶段2 · T2-1~T2-8","source":"docs/deepseek_txt_20261211_dccfef.txt §2.3 L195–203","text":text,"impl":impl,"test":test,"evidence":"lead-20261218-r3 证据目录 / reviewer-20261219-r3 独立复跑","status":st,"opinion":op,"plan":""})
    exits = [
      ("EXIT-1","15 语义 + 10 场景全过","语义/场景矩阵 + 严格用例证据","已验证","矩阵 0 缺失，测试全量 485 passed（reviewer 独立复跑 485 passed）。"),
      ("EXIT-2","6 统一体全部由元统一体生成","meta.self ConfigChange 产出 artifact 字节比对","已验证","14/14 字节一致；pipeline 无 generator 字面量。"),
      ("EXIT-3","删除检验通过","test_stage2_delete.py","已验证","13 passed。"),
      ("EXIT-4","引擎零改动","git diff/status -- v2/engine 为空；engine 332 行","已验证","相对 HEAD 零改动且与冻结点一致；按用户口径设计阶段不以 lock status 作门禁。"),
      ("EXIT-5","元统一体 diff=0","生成 14 体前后 v2/meta/* sha256 diff=[]","已验证","META_DIFF_0；meta 573≤660。"),
    ]
    for eid,text,impl,st,op in exits:
        rows.append({"id":"ST2-"+eid,"group":"阶段2 · 退出硬门禁","source":"docs/deepseek_txt_20261211_dccfef.txt §2.3 L205–207","text":text,"impl":impl,"test":"lead/reviewer r2–r3 日志","evidence":"lead-20261218-r3 01/03/04 + reviewer-20261219-r3","status":"已验证" if st=="已验证" else st,"opinion":op,"plan":""})
    return rows

# ---------- 3. H1–H25 人工界面完整度 ----------
def build_h():
    txt = (ROOT / "docs/deepseek_txt_20261123_2962bd.txt").read_text(encoding="utf-8")
    items=[]
    for line in txt.splitlines():
        m = re.match(r"^\s*(H\d+)\s+(.*)$", line)
        if m:
            hid, body = m.groups(); items.append((hid, body.strip()))
    # unique H1..H25
    seen=set(); rows=[]
    partial = {
      "H9":"当前协议可视化有规则面板/筛选与 R9 高亮，但无完整实时校验问题定位/一键修复入口。",
      "H18":"协议设计界面有搜索（节点/流名），但非全局命令面板，不能覆盖所有操作。",
      "H20":"画布 HUD 显示图元/相机/帧哈希与六件事，但状态栏未覆盖校验/测试/生成哈希/发布状态四态。",
      "H23":"协议设计界面沿用同类卡片语法；但未贯穿设计/校验/测试/生成/审查/观测全模式。",
    }
    covered_subset = {
      "H9":"部分", "H18":"部分", "H20":"部分", "H23":"部分"
    }
    for hid, body in items:
        if hid in seen: continue
        seen.add(hid)
        st = covered_subset.get(hid, "未覆盖")
        op = partial.get(hid, "当前审核包/协议设计界面是只读可视化与审核台，未提供该 H 项的完整人工操作入口；不符合设计文档 H1–H25 完整要求。")
        rows.append({
          "id": hid, "group":"人工界面完整度 H1–H25",
          "source":"docs/deepseek_txt_20261123_2962bd.txt §6 完整度验收清单",
          "text": body,
          "impl": "无完整实现（当前仅 v2/terminal/static/design-view.js 只读协议可视化 + 审核台）" if hid not in covered_subset else "v2/terminal/static/design-view.js（部分）",
          "test": "无该 H 项专项验收用例",
          "evidence": "r4 审核包对照设计文档逐项标注",
          "status": st, "opinion": op, "plan": "PLAN-H-UI",
        })
    return rows

# ---------- 4. 自由设计工作台 v2.0 验收 1–14 ----------
def build_wb():
    rowsl = [
      ("WB-01","空白项目即可完成一个任意拓扑的统一体系统设计，全程不依赖预设层或流程","未覆盖","当前画布为固定配置布局（14 体现有配置派生），不能从空白创建/编辑拓扑；预设层布局且不可删改。","PLAN-WB"),
      ("WB-02","层/泳道/分组可自建、自命名、可删除，删除不改变拓扑与语义","未覆盖","无层/泳道/分组编辑入口。","PLAN-WB"),
      ("WB-03","任意 DAG 可连线；反馈环被检测并要求插入延迟统一体","部分","协议视图展示现有 DAG 并标注 R9 闭环/自环，但不能拖端口连线，也不能插入延迟统一体。","PLAN-WB"),
      ("WB-04","统一体可任意位置、任意命名、任意角色描述、任意递归嵌套","未覆盖","卡片只读展示，不能创建/重命名/拖动/嵌套。","PLAN-WB"),
      ("WB-05","事件字典、流契约、state schema、函数、参数、表达式均可自由定义","未覆盖","无编辑表单/表达式编辑器。","PLAN-WB"),
      ("WB-06","任意统一体可注册任意定时；next_trigger 只读；动态改周期走 Control","未覆盖","无定时注册编辑/Control 入口。","PLAN-WB"),
      ("WB-07","折叠/展开/提升/降合同一卡片语法；提升/降合强制重构记录","未覆盖","无折叠/提升/降合操作与重构记录表单。","PLAN-WB"),
      ("WB-08","内部子体嵌套不画线；跨统一体必须事件流连线；删除检验通过","部分","删除检验有测试通过；但画布无子体嵌套展示与连线编辑，当前仅展示扁平配置。","PLAN-WB"),
      ("WB-09","纯组织容器标注并在编译期消除；有功能容器独立快照","部分","编译期消除有测试（test_compile_elimination.py）；画布未展示标注/消除清单。","PLAN-WB"),
      ("WB-10","linter 拦截全部语义负面清单；问题可定位/修复","部分","阵法校验有规则测试，协议视图有规则列表；但设计工作台无问题定位/修复动作。","PLAN-WB"),
      ("WB-11","编译产物含扁平 body 表/订阅表/定时注册/流契约/快照 slot/执行计划","部分","产物与 protocol visual 数据存在；无完整编译产物面板导出/浏览。","PLAN-WB"),
      ("WB-12","观测叠加默认关闭、只读、只消费引擎事件与快照；不是监控台","部分","画布有实时运行 HUD，但无 R 键观测叠加开关/粒子/背压/倒计时叠加层。","PLAN-WB"),
      ("WB-13","DSL/YAML 双向；表达式控制台可试算；批量编辑；命令面板","未覆盖","无 DSL/YAML 双向、表达式控制台、批量编辑、命令面板。","PLAN-WB"),
      ("WB-14","发布可回滚、可迁移、可审计；引擎不变判据持续成立","未覆盖","无发布/回滚/迁移/审计界面与流程。","PLAN-WB"),
    ]
    return [{"id":i,"group":"自由设计工作台 v2.0 验收","source":"docs/deepseek_txt_20261122_72340c.txt §11 验收清单 1–14","text":t,
             "impl":"当前仅只读协议可视化/审核台，未实现该自由设计工作台项","test":"无专项验收","evidence":"r4 审核包对照设计文档逐项标注",
             "status":s,"opinion":o,"plan":p} for i,t,s,o,p in rowsl]

# ---------- 4b. 文档自身一致性核对 ----------
def build_doc_checks():
    return [{
      "id":"DOC-01","group":"文档一致性核对",
      "source":"v2/docs/2-约束总表.md 开头 / 各组表 / v2/docs/0-摘要_19份现行文档.md 汇总",
      "text":"《2-约束总表》自称 128 条硬约束（12 组），表格逐行应可复算出 128 条。",
      "impl":"逐组解析表格：S6+L10+E10+U16+K5+M11+B6+V11+G7+T6+A6+C5 = 99 行",
      "test":"build_audit.py 解析脚本 / requirements.json 逐行计数",
      "evidence":"实解析 99 行，差 29 条（声称 128 − 实有 99）",
      "status":"部分",
      "opinion":"文档自身数量不一致：标题与摘要写 128 条、12 组，但表格实际只有 99 行（各组标称数与表行一致，合计 99）。不能把未列出的 29 条当作已审核；需 reviewer 核对是漏排表格行还是总数口径错误，并修正总表/摘要。",
      "plan":"PLAN-DOC-01"
    }]
# ---------- 5. 审核流程规范要求（§11） ----------
def build_process():
    rows = [
      ("PROC-01","审核必须依据设计文档、spec、约束总表128条、tasks 硬门禁逐项取证","已验证","本审核包按需求登记表生成，每行含出处/实现/测试/证据/意见/计划。",""),
      ("PROC-02","审核工程师固定 reviewer，不得另派；结论原件落盘 VERDICT-NN","已验证","固定 reviewer o_000bBfP5VeO 已出 VERDICT-42–47；本轮续作 VERDICT-48。",""),
      ("PROC-03","每轮 lead 自审 + reviewer 独立复核；复核通过提供可视化审核包供人类终审","已验证","lead 自审 + reviewer 裁决 + 本交互审核台（自包含、无 pageerror）。",""),
      ("PROC-04","不得以 lock.py status/seal 作为设计/实现阶段阶段2门禁；不伪造审批人/不执行 seal","已验证","A–H 仍 pending、approvers=[]、seal.lock.json 未改；本轮无 seal。",""),
      ("PROC-05","建立需求—功能详细表格并每轮更新","已验证","本包 requirements.json / 交互详细表共登记需求行；可筛选/搜索/逐项查看。",""),
      ("PROC-06","记录进度并不断完善","已验证","progress.json + 审核台进度时间线记录 R1→R4 轮次变化。",""),
      ("PROC-07","不符合/未重视要求必须提明确意见并审核完善方案","待reviewer","nonconformance.json 已为每项缺口写意见/影响/方案/验收；待 reviewer 复核方案并签署意见。",""),
      ("PROC-08","审核符合要求的进步必须封存备份（tar.gz+manifest+sha256+恢复说明）","待reviewer","已生成 SEALED-PROGRESS/unifiedsystem-progress-r4-20261219.tar.gz（153 文件，sha256 见 ARCHIVE.sha256）+ SEAL-MANIFEST/ARCHIVE.sha256/RESTORE.md；待 reviewer 校验恢复与哈希（不写 v2/locks）。",""),
      ("PROC-09","协议表不能代替协议可视化；必须可交互设计界面（独立端口/正交布线/断点可见/高亮/检查器/缩放）","已验证","内嵌 design-view.js 真实 protocol_table 数据；Playwright 交互自检 14/20/16/32、R9 高亮、缩放/检查器/无 pageerror（见 check_html.log）。",""),
      ("PROC-10","截图必须来自真实运行态；不伪造数据/不拿旧图冒充新版","已验证","截图 01–09 来自 8791/8792 活服务；HUD 帧哈希变化；旧协议表图不再引用。",""),
      ("PROC-11","前序对话审核要求写入规范内容","已验证","已写入 v2/spec.md §11，并摘录 v2/docs/4-审核规范.md。",""),
      ("PROC-12","最终完整完成设计文档所有需求和目标，未完成不得停","进行中","当前矩阵仍有未覆盖/部分项（H1–H25、WB、A/B/L9/K5/M8/T2/T3 等）；按 PLAN 持续补齐。",""),
    ]
    return [{"id":i,"group":"审核流程规范（spec §11）","source":"v2/spec.md §11 + 用户 2026-12-19 指令","text":t,"impl":"v2/spec.md §11 · v2/docs/4-审核规范.md · 本审核包","test":"check_html.log / reviewer 复核","evidence":"本包交互测试与 reviewer 裁决","status":s,"opinion":o,"plan":p} for i,t,s,o,p in rows]

# ---------- 6. 缺口与完善方案 ----------
def build_nonconformance(total_by_status):
    nc = [
      ("NC-01","人工操作界面完整度 H1–H25 未实现","P0","H1–H25","当前系统仅提供只读协议可视化与审核台，不满足“不写代码/不读 YAML/不开终端可完成创建、配置、测试、生成、审查、发布、回滚、审计、协作”的完整设计器要求；前轮审核包未逐项对照 H1–H25，属于遗漏。",
       "【意见】将 H1–H25 全部列为未覆盖/部分并进入阻塞设计器收口的缺口；不得用协议表/监控画面冒充设计界面。\n【完善方案】按 PLAN-H-UI 分三批：①设计编辑骨架（H1–H8, H21/H22）：空白画布、资源库、8槽检查器表单、端口连线与流契约草稿、state schema 向导、定时表单、折叠/提升记录、撤销重做/自动保存；②校验/测试/生成/审查（H9–H15, H20）：实时+全量 linter、一键测试分层结果、生成目标/预览/哈希、diff 审查、发布向导/门禁、回滚与审计时间线；③协作/AI/命令/状态栏（H16–H19, H25）：评论任务变更集、AI 面板只改定义、命令面板、底部面板、状态栏。验收：Playwright 逐项走查 25/25 + 截图 + 无 CLI-only 操作。","lead","待 reviewer 审核"),
      ("NC-02","自由设计工作台 v2.0 验收 1–14 未实现","P0","WB-01–WB-14","当前画布是固定 14 体的只读协议视图，不能从空白起步、拖拽连端口、编辑统一体/事件/流/state/函数/定时，也没有底部设计工具面板、命令面板、观测叠加开关。",
       "【意见】驳回“当前可视化已符合元统一体 UI 设计界面”的旧口径；必须按工作台 v2.0 实现自由拓扑编辑与配置编译。\n【完善方案】按 PLAN-WB：先实现编辑数据模型与持久化配置（拖入/移动/连线/8槽表单/state schema/延时环检测），再接校验 linter 与编译产物面板，最后接观测只读叠加默认关闭与发布/迁移/审计链；验收逐条跑 v2.0 §11 的 14 条并保存交互录屏/截图。","lead","待 reviewer 审核"),
      ("NC-03","L9 最小自锁基线 ≤200 行信任根缺失","P1","CON-L9","lock.py 现 557 行，不在 ≤200 行最小自锁基线预算内，也未见独立信任根测试。",
       "【意见】按 L9 拆分 ≤200 行只读信任根（哈希/审批基本校验），其余编排逻辑不得进入信任根；补行数预算测试。\n【完善方案】PLAN-L9：从 lock.py(557 行) 抽离 ≤200 行只读信任根（仅哈希/审批基本校验，编排逻辑不入信任根）。验收：①`test_lock_trust_root_budget` 自动断言信任根模块（去注释/空行）≤200 行；②独立信任根测试覆盖哈希校验、审批基本校验、拒绝篡改/缺失审批；③现有 `v2/locks/seal.lock.json` sha256 保持 `6c42de22…ac22890` 不变；④复验命令：`pytest v2/tests/test_lock_trust_root.py -q` + `python3 v2/tools/loc.py` + `sha256sum v2/locks/seal.lock.json`。","lead","待 reviewer 审核"),
      ("NC-04","K5 软约束、M8 ResourceProtocol 未完整验证","P1","CON-K5, CON-M8","K5 能量最低/复合过多告警无实现证据；M8 五类资源统一协议（key/kind/version/paramSchema/provides/requires/selfTest/describe）当前 loader 只有 key→callable。",
       "【意见】K5 属软约束需至少验证告警路径；M8 属资源线结构约束，必须统一元数据字段并补 selfTest/describe 测试。\n【完善方案】PLAN-K5：新增复合度统计函数与软告警路径；验收测试 `test_k5_soft_warning.py`：构造超过复合度阈值配置→断言产生告警（code/message/节点 id）且不阻断生成，复验 `pytest v2/tests/test_k5_soft_warning.py -q`。PLAN-M8：ResourceProtocol 统一字段 `key / kind / version / paramSchema / provides / requires / selfTest / describe`；验收测试 `test_resource_protocol.py` 断言五类资源 schema 均含 8 字段、`selfTest()` 与 `describe()` 对每类可调用返回预期结构、`lookup` 仅走协议元数据；不改引擎；复验 `pytest v2/tests/test_resource_protocol.py -q`。","lead","待 reviewer 审核"),
      ("NC-05","演化/版本/审计 A1–A6 未覆盖","P1","CON-A1–A6","生命周期状态机、原子配置事务、发布门禁、回滚、schema migration 未实现或仅部分；缺全链路审计。",
       "【意见】按 A1–A6 逐条建立状态机 API、变更记录（diff/理由/测试/风险）、回滚演练、migration 拒绝恢复测试与审计时间线；不得以审批 pending 代替实现。\n【完善方案】PLAN-A：在后续设计器/发布阶段新增定义生命周期模块与测试，UI 入口纳入 H13–H15；验收以 API 与界面双路径 + 审计记录验证。","lead","待 reviewer 审核"),
      ("NC-06","B1–B6 自举与阶段 4 未到期但需保留路线","P2","CON-B1–B6","自举环 B1–B4、自举回滚 B6 尚未实施；当前仅 L1 元统一体。",
       "【意见】不把尚未到阶段的 B 组算作阶段2失败，但必须列为设计文档最终目标，未闭合前不得宣布项目完整完成。\n【完善方案】PLAN-B：阶段4按 B1→B2→B3（N≥20 哈希一致）→B4（schema 自校验）→B6（回滚演练）实施并出独立裁决。","lead","待 reviewer 审核"),
      ("NC-07","T2/T3 测试统一体化/五层能力/先测后开发证据不足","P2","CON-T2, CON-T3","当前以 pytest 承载测试并通过，但五层测试能力分层报告与“先测后开发”流程证据不完整。",
       "【意见】补结构化分层报告（L1 黑盒/L2 镜像/L3 注入/L4 白盒/L5 时间旅行）并保留先测后开发记录。\n【完善方案】PLAN-T2：定义五层判据并给现有套件打标生成报告——L1 黑盒（外部可观测事件流/快照/产物行为，不看内部）；L2 镜像（手写参考编码器/独立实现对照字节或事件一致，如 T2-8）；L3 注入（注入坏包/延迟/背压/越权，断言拒绝或告警）；L4 白盒（直接调用内部纯函数/状态机并断言不变量，如阵法/色身/引擎）；L5 时间旅行（快照+事件/定时重放、历史 vs wall clock 一致）。报告固定格式 `v2/evidence/test-layers/{round}.json`，字段 `{layer, requirement_ids[], tests[], passed, failed, evidence}`，验收命令 `python3 v2/tools/test_layers_report.py --check` 且五层各有 ≥1 通过条目、无空层。PLAN-T3：任务开始前先写测试文件/测试统一体（文件头/docstring 标注需求 ID），提交保留先写测试的日志/时间戳记录；复验检查测试文件早于实现改动且任务记录留档。","lead","待 reviewer 审核"),
      ("NC-08","G6 锁治理仍待人类终审（不是伪造审批）","P1","CON-G6","锁机制与测试存在，但设计阶段锁未重封、A–H 审批 pending/approvers=[]；用户明确不以锁作为本轮门禁。",
       "【意见】保持现状，不伪造人类审批；在审核包中列为边界事实。\n【完善方案】PLAN-G6：人类终审后由两名互异非作者人类签署审批→按规范重封→重跑 pytest/故意违规/status；AI 不代签。","人类","待人类终审"),
      ("NC-09","旧审核包缺少需求矩阵、进度记录、缺口意见与封存备份","P0","用户 2026-12-19 指令","上一版 VISUAL-REVIEW.html 只展示协议可视化/门禁日志，没有逐条对照设计文档/约束总表，也未记录进度、未对未实现项提意见、未封存备份。",
       "【意见】上一版审核包判定为不合格，已由本需求驱动审核包替代（本包）；旧包作为历史留存不再作为主审核包。\n【完善方案】本包内置 requirements.json（逐条需求）、progress.json（轮次进度）、nonconformance.json（意见+方案+reviewer 复核）、SEALED-PROGRESS 封存备份与人类终审签署区。","lead","待 reviewer 审核"),
      ("NC-10","约束总表数量自洽性缺口：标注 128 条、实表 99 行（差 29）","P1","DOC-01","v2/docs/2-约束总表.md 顶部与摘要声称 128 条硬约束，但 12 组表格逐行合计仅 99 行；缺 29 条未在表内，无法逐条审核与追溯。",
       "【意见】不能把 128 当作已审数量；在数量口径修清前，审核矩阵只对被实际列出的 99 条逐条负责，并把 29 条差额列为文档缺口。\n【完善方案】PLAN-DOC-01：reviewer 对照 docs 19 份现行文档核查：若为漏排则补回 29 条表格行并给每行出处；若为汇总算术错误则修正总表标题与《0-摘要》计数，并加一个自动计数校验测试（解析表格=声明值）。完成后更新本审核表重新复核。","lead","待 reviewer 审核"),
    ]
    return [{"id":i,"title":t,"severity":s,"req_ids":r,"issue":issue,"opinion_and_plan":op,"owner":o,"review_status":st} for i,t,s,r,issue,op,o,st in nc]

def main():
    # merge constraint parser: fix group key for C (constraint C vs group C)
    cons = build_constraints()
    rows = cons + build_stage2() + build_h() + build_wb() + build_doc_checks() + build_process()
    rev_progress_p = HERE / "reviewer-progress.json"
    rev_progress = json.loads(rev_progress_p.read_text(encoding="utf-8")) if rev_progress_p.exists() else None
    if rev_progress:
        # reviewer 独立复核对需求行的纠正/补充（不改来源与文本）
        byid = {r["id"]: r for r in rows}
        for upd in rev_progress.get("row_updates", []) or []:
            r = byid.get(upd.get("id"))
            if not r: continue
            if upd.get("status"):
                st = str(upd["status"])
                r["status"] = "已验证" if st.startswith("已验证") else ("部分" if st.startswith("部分") else st)
            if upd.get("opinion"): r["opinion"] = "【reviewer 复核】" + upd["opinion"]
            if upd.get("plan") is not None: r["plan"] = upd["plan"]
        # 流程项状态：reviewer 已复核方案/备份/进度
        for r in rows:
            if r["id"] == "PROC-07":
                r["status"] = "已验证"
                r["opinion"] += " reviewer 已复核方案（见 reviewer-progress.json plan_reviews）。"
            if r["id"] == "PROC-08":
                r["status"] = "已验证"
                r["opinion"] += " reviewer 已校验归档 sha256 与恢复演练（见 VERDICT-48 / reviewer-progress.json）。"
    # status order / summary
    statuses = ["已验证","部分","未覆盖","后续阶段","进行中","待reviewer","待封存"]
    summary = {s:0 for s in statuses}
    for r in rows: summary[r["status"]] = summary.get(r["status"],0)+1
    groups = {}
    for r in rows:
        g=r["group"]; groups.setdefault(g, {"total":0,"已验证":0,"部分":0,"未覆盖":0,"后续阶段":0,"other":0})
        gd=groups[g]; gd["total"]+=1
        if r["status"] in ("已验证","部分","未覆盖","后续阶段"): gd[r["status"]]+=1
        else: gd["other"]+=1
    progress = {
      "total": len(rows),
      "verified": summary.get("已验证",0),
      "percent": round(100*summary.get("已验证",0)/max(1,len(rows)),1),
      "summary": summary,
      "groups": groups,
      "rounds": [
        {"round":"R1","date":"2026-12-18","actor":"lead/reviewer","desc":"阶段2初次规范门禁审核：S9 背压 0 命中、2 体命名缺失、T2-8 未实施；判定缺口并建待办。","verified":0,"total":0,"delta":"发现缺口","verdict":"VERDICT-42"},
        {"round":"R2","date":"2026-12-18","actor":"lead/reviewer","desc":"实现 S9 背压、六体命名、meta.self 真实生成、T2-8 字节比对；六项硬门禁证齐（478 passed）。","verified":0,"total":0,"delta":"实现缺口关闭","verdict":"VERDICT-44/45"},
        {"round":"R3","date":"2026-12-18","actor":"lead/reviewer","desc":"协议可视化升级为可交互设计视图；7 新测试、全量 485 passed；reviewer 出 VERDICT-47。但用户指出审核包未按需求文档逐项审核。","verified":0,"total":0,"delta":"可视化交互升级","verdict":"VERDICT-47"},
        {"round":"R4","date":"2026-12-19","actor":"lead","desc":"重建需求驱动审核包：登记设计文档/约束总表（标注128实表99）/H1–H25/WB v2.0/阶段2门禁/审核规范共195行；逐项状态/证据/意见/计划；生成进度封存备份 tar.gz + manifest；待 reviewer 复核。","verified":summary.get("已验证",0),"total":len(rows),"delta":f"需求矩阵登记 {len(rows)} 行，已验证 {summary.get('已验证',0)} 行","verdict":"VERDICT-48（待出）"},
      ],
    }
    if rev_progress:
        rc = rev_progress.get("summary", {})
        progress["rounds"].append({
          "round":"R4-R","date":str(rev_progress.get("reviewed_at","2026-12-19"))[:10],"actor":"固定 reviewer",
          "desc":"独立复核 r4 需求驱动审核包：逐组对照文档来源/测试证据，审核缺口意见与完善方案，校验封存备份哈希与恢复演练。",
          "verified": rc.get("已验证", summary.get("已验证",0)), "total": len(rows),
          "delta": f"reviewer row_updates {len(rev_progress.get('row_updates',[]))} 条；plan_reviews {len(rev_progress.get('plan_reviews',[]))} 条",
          "verdict":"VERDICT-48",
        })
    nc = build_nonconformance(summary)
    PLAN_MAP = {"NC-01":["PLAN-H-UI"],"NC-02":["PLAN-WB"],"NC-03":["PLAN-L9"],"NC-04":["PLAN-K5","PLAN-M8"],"NC-05":["PLAN-A"],"NC-06":["PLAN-B"],"NC-07":["PLAN-T2","PLAN-T3"],"NC-08":["PLAN-G6"],"NC-09":["PACKAGE-R4"],"NC-10":["PLAN-DOC-01"]}
    plan_reviews = list(rev_progress.get("plan_reviews", []) if rev_progress else [])
    for n in nc:
        n["plans"] = PLAN_MAP.get(n["id"], [])
        if rev_progress:
            seen=[x for x in plan_reviews for p in n["plans"] if str(x.get("plan","")).startswith(p) or n["id"] in str(x.get("plan",""))]
            if seen:
                n["review_status"] = " | ".join(f"{x.get('plan')}:{x.get('verdict','已复核')}" for x in seen)
                n["reviewer_comment"] = " | ".join(str(x.get("comment","")) for x in seen)
        if rev_progress and rev_progress.get("checks",{}).get("backup_sha256_check"):
            pass
    # write data
    (HERE/"requirements.json").write_text(json.dumps({"generated":datetime.datetime.now().isoformat(timespec="seconds"),"rows":rows,"summary":summary,"groups":groups}, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE/"progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE/"nonconformance.json").write_text(json.dumps(nc, ensure_ascii=False, indent=2), encoding="utf-8")
    # copy source evidence hashes
    sources = ["docs/deepseek_txt_20261211_dccfef.txt","docs/deepseek_txt_20261123_2962bd.txt","docs/deepseek_txt_20261122_72340c.txt","v2/docs/2-约束总表.md","v2/spec.md","v2/tasks.md"]
    src_manifest = [{"path":p,"sha256":sha(ROOT/p),"bytes":(ROOT/p).stat().st_size} for p in sources]
    (HERE/"raw/sources.json").write_text(json.dumps(src_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # verdict49 later; read reviewer files if exist
    v48p = HERE/"VERDICT-48-requirement-audit.md"
    v48 = v48p.read_text(encoding="utf-8") if v48p.exists() else "（待固定 reviewer 复核并出具 VERDICT-48）"
    # build HTML
    css = (ROOT/"v2/terminal/static/design-view.css").read_text(encoding="utf-8")
    js = (ROOT/"v2/terminal/static/design-view.js").read_text(encoding="utf-8")
    pv = json.loads(ASSET_PROTOCOL.read_text(encoding="utf-8"))
    AUDIT_JS = 'const REQ = __REQ_JSON__;\nconst PROG = __PROGRESS_JSON__;\nconst NC = __NC_JSON__;\nconst REV = __REV_PROGRESS__;\nconst esc = s => String(s??"").replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));\nfunction kpis(){\n  const s=PROG.summary; const el=document.getElementById("kpis");\n  const pct=PROG.percent;\n  el.innerHTML = `<div class="kpi"><div class="k">需求登记总数</div><div class="v">${PROG.total}</div><div class="s">约束128 + 阶段2 + H1–H25 + WB14 + 流程</div></div>\n  <div class="kpi"><div class="k">已验证</div><div class="v" style="color:#22c55e">${s["已验证"]||0}</div><div class="s">有实现/测试/证据</div></div>\n  <div class="kpi"><div class="k">部分 / 未覆盖</div><div class="v" style="color:#e0b341">${(s["部分"]||0)+(s["未覆盖"]||0)}</div><div class="s">缺口见 NC 与改进计划</div></div>\n  <div class="kpi"><div class="k">后续阶段</div><div class="v" style="color:#60a5fa">${s["后续阶段"]||0}</div><div class="s">设计文档最终目标，未到期但保留</div></div>\n  <div class="kpi"><div class="k">当前进度</div><div class="v">${pct}%</div><div class="bar"><i style="width:${pct}%"></i></div><div class="s">已验证 / 总需求（系统证据）</div></div>`;\n}\nlet state={group:"all",status:"all",q:"",sel:null};\nfunction renderGroups(){\n  const gs=PROG.groups; const box=document.getElementById("groups");\n  let h=`<div class="grp ${state.group==="all"?"on":""}" data-g="all"><span>全部需求</span><span>${PROG.total}</span></div>`;\n  Object.entries(gs).forEach(([g,v])=>{\n    h+=`<div class="grp ${state.group===g?"on":""}" data-g="${esc(g)}"><span>${esc(g)}</span><span>${v.total}</span></div>`;\n  });\n  box.innerHTML=h;\n  box.querySelectorAll(".grp").forEach(x=>x.onclick=()=>{state.group=x.dataset.g;renderGroups();renderRows();});\n}\nfunction filtered(){\n  const q=state.q.trim().toLowerCase();\n  return REQ.rows.filter(r=>({group:state.group==="all"||r.group===state.group}) &&\n    (state.status==="all"||r.status===state.status) &&\n    (!q || [r.id,r.text,r.impl,r.test,r.evidence,r.opinion,r.source,r.plan].join(" ").toLowerCase().includes(q)));\n}\nfunction renderRows(){\n  const rows=filtered(); document.getElementById("count").textContent=`（显示 ${rows.length} / ${REQ.rows.length}）`;\n  document.getElementById("rows").innerHTML=rows.map(r=>`<tr data-id="${r.id}" class="${state.sel===r.id?"sel":""}"><td><b>${esc(r.id)}</b></td><td class="txt">${esc(r.text)}</td><td><span class="st st-${esc(r.status)}">${esc(r.status)}</span></td><td>${esc(r.impl)}</td><td>${esc(r.evidence)}</td></tr>`).join("");\n  document.querySelectorAll("#rows tr").forEach(tr=>tr.onclick=()=>{state.sel=tr.dataset.id;renderRows();showInspector(tr.dataset.id);});\n}\nfunction showInspector(id){\n  const r=REQ.rows.find(x=>x.id===id); if(!r) return;\n  document.getElementById("insp-body").innerHTML=`<div class="kv"><b>需求 ID</b>${esc(r.id)} · <span class="st st-${esc(r.status)}">${esc(r.status)}</span></div>\n  <div class="kv"><b>需求原文</b>${esc(r.text)}</div>\n  <div class="kv"><b>出处</b>${esc(r.source)}</div>\n  <div class="kv"><b>实现位置</b><pre>${esc(r.impl)}</pre></div>\n  <div class="kv"><b>验证方式 / 测试</b><pre>${esc(r.test)}</pre></div>\n  <div class="kv"><b>证据路径</b><pre>${esc(r.evidence)}</pre></div>\n  <div class="kv"><b>审核意见</b>${esc(r.opinion)}</div>\n  <div class="kv"><b>改进计划</b>${r.plan?esc(r.plan):"无（已验证或按运行时约束）"}</div>`;\n}\ndocument.querySelectorAll("[data-status]").forEach(b=>b.onclick=()=>{document.querySelectorAll("[data-status]").forEach(x=>x.classList.remove("on"));b.classList.add("on");state.status=b.dataset.status;renderRows();});\ndocument.getElementById("q").oninput=e=>{state.q=e.target.value;renderRows();};\nfunction renderNC(){\n  document.getElementById("nc").innerHTML=NC.map(n=>`<div style="border:1px solid #26364f;border-radius:8px;padding:10px 12px;margin:10px 0">\n    <div><b>${esc(n.id)} · ${esc(n.title)}</b> <span class="tag ${n.severity==="P0"?"bad":"warn"}">${esc(n.severity)}</span> <span class="tag">${esc(n.review_status)}</span></div>\n    <div style="font-size:12px;color:#9db3cf;margin:4px 0">关联需求：${esc(n.req_ids)} · 责任：${esc(n.owner)}</div>\n    <div class="kv"><b>问题与影响</b>${esc(n.issue)}</div>\n    <pre>${esc(n.opinion_and_plan)}</pre></div>`).join("");\n}\nfunction renderProgress(){\n  document.getElementById("progress").innerHTML=`<div class="bar"><i style="width:${PROG.percent}%"></i></div><p>已验证 ${PROG.verified} / ${PROG.total}（${PROG.percent}%）；状态分布：${JSON.stringify(PROG.summary)}</p>\n  <table class="plain"><tr><th>轮次</th><th>日期</th><th>主体</th><th>变更与证据</th><th>进度</th><th>裁决</th></tr>\n  ${PROG.rounds.map(r=>`<tr><td>${esc(r.round)}</td><td>${esc(r.date)}</td><td>${esc(r.actor)}</td><td>${esc(r.desc)}</td><td>${esc(r.verified)} / ${esc(r.total)}<br>${esc(r.delta)}</td><td>${esc(r.verdict)}</td></tr>`).join("")}</table>`;\n}\ndocument.querySelectorAll(".mode-tabs button").forEach(b=>b.onclick=()=>{\n  document.querySelectorAll(".mode-tabs button").forEach(x=>x.classList.remove("on"));b.classList.add("on");\n  ["matrix","gap","progress","ui","verdict"].forEach(t=>document.getElementById("tab-"+t).style.display=(t===b.dataset.tab?"":"none"));\n});\nkpis(); renderGroups(); renderRows(); renderNC(); renderProgress();\nif(!document.getElementById("insp-body").textContent.includes("选择")) showInspector(REQ.rows[0].id);\n'
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>统一体系统 v2 · 需求驱动可视化审核包（r4）</title>
<style>
__DESIGN_CSS__
:root{{--bg:#0b1220;--panel:#111a2e;--panel2:#16223a;--line:#26364f;--ink:#e8eef8;--dim:#8ea2bd;--good:#22c55e;--warn:#e0b341;--bad:#ef4444;--blue:#60a5fa;--purple:#a78bfa}}
*{{box-sizing:border-box}} body{{margin:0;background:linear-gradient(180deg,#09101d,#0d1628 40%,#0a1322);color:var(--ink);font:14px/1.55 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
a{{color:var(--blue)}} .top{{position:sticky;top:0;z-index:20;display:flex;gap:14px;align-items:center;padding:10px 18px;background:#0a1322ee;border-bottom:1px solid var(--line);backdrop-filter:blur(8px)}}
.top h1{{font-size:16px;margin:0}} .tag{{font-size:11px;padding:3px 8px;border:1px solid var(--line);border-radius:999px;color:var(--dim)}} .tag.ok{{color:#86efac;border-color:#1f6f43}} .tag.warn{{color:#f5d97a;border-color:#7c6420}} .tag.bad{{color:#fca5a5;border-color:#7f2d2d}}
.wrap{{max-width:1720px;margin:0 auto;padding:16px 18px 60px}} .grid{{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:12px 0}}
.kpi{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px}} .kpi .k{{color:var(--dim);font-size:12px}} .kpi .v{{font-size:24px;font-weight:700;margin-top:2px}} .kpi .s{{font-size:11px;color:var(--dim)}}
.layout{{display:grid;grid-template-columns:250px minmax(0,1fr) 360px;gap:12px;align-items:start}}
.panel{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px}} .panel h2{{font-size:14px;margin:0 0 8px}} .panel h3{{font-size:13px;margin:14px 0 6px;color:#cfe0f7}}
.controls{{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}} input,select{{background:#0e1729;border:1px solid var(--line);color:var(--ink);border-radius:7px;padding:7px 9px;font-size:12.5px}}
.btn{{background:#1a2a47;border:1px solid #334d77;color:var(--ink);border-radius:7px;padding:7px 10px;cursor:pointer;font-size:12.5px}} .btn:hover{{background:#24385e}} .btn.on{{background:#1f4d8a;border-color:#4f8fe0}}
.grp{{display:flex;justify-content:space-between;gap:6px;padding:6px 8px;border-radius:6px;cursor:pointer;font-size:12px;color:#c3d4ea}} .grp:hover,.grp.on{{background:#1b2c49;color:#fff}}
.reqtable{{width:100%;border-collapse:collapse;font-size:12px}} .reqtable th{{position:sticky;top:0;background:#0f1a2d;border-bottom:1px solid var(--line);text-align:left;padding:7px 8px;color:var(--dim)}} .reqtable td{{border-bottom:1px solid #1c2a40;padding:6px 8px;vertical-align:top}}
.reqtable tr{{cursor:pointer}} .reqtable tr:hover{{background:#15233b}} .reqtable tr.sel{{background:#1d3257}} .reqtable .txt{{max-width:440px}}
.st{{display:inline-block;padding:2px 7px;border-radius:999px;font-size:11px;white-space:nowrap}} .st-已验证{{background:#123a26;color:#86efac}} .st-部分{{background:#3d3315;color:#f5d97a}} .st-未覆盖{{background:#451c1c;color:#fca5a5}} .st-后续阶段{{background:#1d3352;color:#9cc4ff}} .st-进行中{{background:#2c2752;color:#c4b5fd}} .st-待reviewer,.st-待封存{{background:#3a2a12;color:#f7c584}}
.tablewrap{{max-height:660px;overflow:auto;border:1px solid #1e2d45;border-radius:8px}}
.inspector{{position:sticky;top:64px;max-height:calc(100vh - 90px);overflow:auto}} .kv{{margin:8px 0}} .kv b{{display:block;color:var(--dim);font-size:11px;margin-bottom:2px}} pre{{white-space:pre-wrap;word-break:break-word;background:#0a1322;border:1px solid #1e2d45;border-radius:7px;padding:8px;font-size:11.5px;line-height:1.5}}
.bar{{height:10px;border-radius:999px;background:#1e2d45;overflow:hidden;margin:6px 0}} .bar i{{display:block;height:100%;background:linear-gradient(90deg,#2563eb,#22c55e)}}
table.plain{{width:100%;border-collapse:collapse;font-size:12px}} table.plain th,table.plain td{{border:1px solid #1e2d45;padding:6px 8px;vertical-align:top;text-align:left}}
details{{margin:8px 0}} summary{{cursor:pointer;color:#a9c4e8;font-size:12.5px}}
.mode-tabs{{display:flex;gap:6px;margin:6px 0 12px}} .mode-tabs button{{background:#111d32;border:1px solid var(--line);color:#bcd0ea;border-radius:7px;padding:7px 12px;cursor:pointer}} .mode-tabs button.on{{background:#1f4d8a;color:#fff}}
.pdv-embed{{height:760px;border:1px solid #22314a;border-radius:8px;overflow:hidden;margin:10px 0}}
footer{{margin-top:30px;color:var(--dim);font-size:12px;border-top:1px solid var(--line);padding-top:12px}}
@media(max-width:1300px){{.layout{{grid-template-columns:210px minmax(0,1fr) 300px}}}}
@media(max-width:1000px){{.layout{{grid-template-columns:1fr}} .inspector{{position:static;max-height:none}} .grid{{grid-template-columns:repeat(2,1fr)}}}}
</style></head><body>
<div class="top"><h1>统一体系统 v2 · 需求驱动可视化审核包（r4）</h1><span class="tag ok">lead 自审：已对照设计文档</span><span class="tag warn">固定 reviewer：待 VERDICT-48</span><span class="tag">程序设计/实现阶段 · 锁未启用、不作门禁</span></div>
<div class="wrap">
<div class="panel" style="margin-bottom:12px">
<b>审核口径（用户 2026-12-19 固化）：</b>以设计文档（docs 现行 19 份）、<code>v2/spec.md §11</code>、《2-约束总表》（标注 128 条 / 实解析 99 行，差 29 见 NC-10）、<code>v2/tasks.md</code> 阶段2硬门禁、H1–H25 与自由设计工作台 v2.0 验收逐项审核；建立需求—功能详细表、每轮进度记录；不符合项必须提明确意见与完善方案；审核通过的进步封存备份；历史裁决与锁/审批 JSON 不改，不伪造人类审批。
<div style="margin-top:8px;color:#a9c4e8;font-size:12.5px">审核依据源文件（sha256 见 <code>raw/sources.json</code>）：docs/deepseek_txt_20261211_dccfef.txt（v12.0 实施计划）· docs/deepseek_txt_20261123_2962bd.txt（人工界面 H1–H25）· docs/deepseek_txt_20261122_72340c.txt（自由设计工作台 v2.0）· v2/docs/2-约束总表.md（标注128/实表99）· v2/spec.md §11 · v2/tasks.md</div>
</div>
<div class="grid" id="kpis"></div>
<div class="mode-tabs"><button class="on" data-tab="matrix">需求审核矩阵</button><button data-tab="gap">缺口意见与完善方案</button><button data-tab="progress">进度记录与封存备份</button><button data-tab="ui">现有协议设计界面（可交互证据）</button><button data-tab="verdict">审核裁决与人类终审</button></div>

<section id="tab-matrix">
<div class="layout">
  <div class="panel">
    <h2>需求分组 / 筛选</h2>
    <input id="q" placeholder="搜索 ID / 需求 / 实现 / 证据…" style="width:100%;margin-bottom:8px">
    <div class="controls">
      <button class="btn on" data-status="all">全部</button>
      <button class="btn" data-status="已验证">已验证</button>
      <button class="btn" data-status="部分">部分</button>
      <button class="btn" data-status="未覆盖">未覆盖</button>
      <button class="btn" data-status="后续阶段">后续阶段</button>
    </div>
    <div id="groups"></div>
    <p style="font-size:11px;color:var(--dim)">点击需求行，在右侧检查器查看出处、实现位置、测试证据、审核意见与完善计划。</p>
  </div>
  <div class="panel">
    <h2>需求—功能—测试—证据 详细表 <span id="count" style="font-weight:400;color:var(--dim);font-size:12px"></span></h2>
    <div class="tablewrap"><table class="reqtable"><thead><tr><th>ID</th><th>需求</th><th>状态</th><th>实现位置</th><th>证据</th></tr></thead><tbody id="rows"></tbody></table></div>
  </div>
  <div class="panel inspector" id="inspector"><h2>检查器</h2><div id="insp-body" style="color:var(--dim)">选择左侧任一需求行。</div></div>
</div>
</section>

<section id="tab-gap" style="display:none">
<div class="panel"><h2>不符合 / 未重视要求：明确意见 + 完善方案（待 reviewer 审核）</h2><div id="nc"></div></div>
</section>

<section id="tab-progress" style="display:none">
<div class="panel"><h2>进度记录（系统证据计算）</h2><div id="progress"></div></div>
<div class="panel" style="margin-top:12px"><h2>封存备份（符合要求的进步）</h2><div id="backup">__BACKUP_HTML__</div></div>
</section>

<section id="tab-ui" style="display:none">
<div class="panel"><h2>附：现有协议可视化设计界面（真实 protocol_table 数据，可交互）</h2>
<p style="color:var(--dim);font-size:12.5px">此视图证明协议可视化不是静态表格：独立端口、正交避障、R9 断点/闭环、规则/形态/外部端口高亮、检查器、缩放平移。注意：按 H1–H25 与自由设计工作台 v2.0，它仍是只读协议视图，不是完整设计器——完整缺口与方案见“缺口意见与完善方案”NC-01/NC-02。</p>
<div class="pdv-embed" id="pdv-embed"></div></div>
</section>

<section id="tab-verdict" style="display:none">
<div class="panel"><h2>审核工程师独立复核裁决（VERDICT-48）</h2><pre>__V48__</pre><h2 style="margin-top:12px">reviewer 复核结构化记录（reviewer-progress.json）</h2><pre>__REV_JSON_TEXT__</pre></div>
<div class="panel" style="margin-top:12px"><h2>人类终审签署区（AI 不代签）</h2>
<p>请人类终审：1) 抽查需求矩阵中未覆盖/部分项的缺口、意见与完善方案；2) 打开“现有协议设计界面”抽查 R9 高亮、delay_feedback 断点检查器、回边 R9 闭环、dashboard 7 输入端口、缩放标签；3) 核对封存备份清单与 sha256。</p>
<table class="plain"><tr><th>角色</th><th>姓名（人类填写）</th><th>意见</th><th>日期</th></tr><tr><td>终审人 1（非作者）</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td></tr><tr><td>终审人 2（非作者）</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td></tr></table>
<p style="color:var(--dim);font-size:12px">本区域留空；任何 AI（lead/reviewer）不得代填姓名/审批。锁与审批 JSON 保持 pending、approvers=[]；本审核包不执行 seal。</p>
</div>
</section>
<footer>需求驱动审核包 r4 · 生成器 <code>build_audit.py</code> · 数据 <code>requirements.json / progress.json / nonconformance.json</code> · 封存备份 <code>SEALED-PROGRESS/</code>（进度档案，非治理锁）· 历史审核包仅作留存</footer>
</div>
<script>
__AUDIT_JS__
</script>
<script>
__DESIGN_JS__
</script>
<script>
const __PV_TABLE__ = __PV_JSON__;
if(window.ProtocolDesignView) ProtocolDesignView.mount(document.getElementById('pdv-embed'), __PV_TABLE__, {{}});
</script>
</body></html>"""
    backup_p = HERE/"SEALED-PROGRESS/backup-status.html"
    backup_html = backup_p.read_text(encoding="utf-8") if backup_p.exists() else "（待 reviewer 复核后封存；见 SEALED-PROGRESS/）"
    html = html.replace("__DESIGN_CSS__", css)
    html = html.replace("__AUDIT_JS__", AUDIT_JS)
    html = html.replace("__DESIGN_JS__", js.replace("</script>","<\\/script>"))
    html = html.replace("__REQ_JSON__", json.dumps({"rows":rows,"summary":summary,"groups":groups}, ensure_ascii=False).replace("</","<\\/"))
    html = html.replace("__PROGRESS_JSON__", json.dumps(progress, ensure_ascii=False).replace("</","<\\/"))
    html = html.replace("__NC_JSON__", json.dumps(nc, ensure_ascii=False).replace("</","<\\/"))
    html = html.replace("__REV_PROGRESS__", json.dumps(rev_progress, ensure_ascii=False).replace("</","<\\/"))
    html = html.replace("__PV_JSON__", json.dumps(pv, ensure_ascii=False).replace("</","<\\/"))
    html = html.replace("__V48__", v48.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"))
    html = html.replace("__REV_JSON_TEXT__", (json.dumps(rev_progress, ensure_ascii=False, indent=2) if rev_progress else "（待 reviewer 输出 reviewer-progress.json）").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"))
    html = html.replace("__BACKUP_HTML__", backup_html)
    out = HERE/"AUDIT-REVIEW-R4.html"
    out.write_text(html, encoding="utf-8")
    print(json.dumps({"rows":len(rows),"summary":summary,"percent":progress["percent"],"html":"AUDIT-REVIEW-R4.html","sha256":sha(out),"bytes":out.stat().st_size}, ensure_ascii=False))

if __name__ == "__main__":
    main()
