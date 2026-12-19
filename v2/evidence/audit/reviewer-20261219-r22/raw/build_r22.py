"""R22 严格终审台账生成：以 R18 台账为结构基线，按 R22 独立复跑证据逐条覆盖裁决。
不继承 R12–R18 宽松结论；每条通过均挂直接证据/日志，证据不足即不通过并写缺口+影响+复验条件。
"""
from __future__ import annotations
import json, pathlib, copy

ROOT = pathlib.Path(__file__).resolve().parents[5]
R18 = ROOT / "v2/evidence/audit/reviewer-20261220-r18"
R22 = ROOT / "v2/evidence/audit/reviewer-20261219-r22"

def load(p): return json.loads(p.read_text(encoding="utf-8"))

def gap(desc, impact, retest): return {"desc": desc, "impact": impact, "retest": retest}

# ---------------------------------------------------------------- 约束
# 裁决：pass=通过，fail=不通过。evidence.kind: probe/static/test/builtin/gap
# 以下为 R22 相对 R18 的裁决变更与新证据；其余条目沿用 R18 证据（R22 复跑基线见 verdict.measured）。

CON_PASS_NEW = {
    "S1": ("static", "R22 实测：test_r22_role_bodies.py 将 designer/canvas/board/log/compiler/validator/tester 7 角色经 assemble 装配为 8 字段定义（id/fn/state/subscribe/produce/timer/children/ui），BusinessInstance 注册进同一 BackpressureEngine；同一批 FactorEvent 投递后 7 体 state.seen 均=1；role-bodies.json all_ok=true，node_types=[BodyInstance,BusinessInstance]。test_r21_remaining_static.py 断言引擎内所有体均为 BodyInstance 子类、引擎源码无 isinstance/role/kind 分派。", "v2/evidence/s1/role-bodies.json", None),
    "S2": ("static", "R22 实测：引擎注册节点唯一类型为 BodyInstance（BusinessInstance 为其子类）；算子/池/视图/源/设计/编译/校验仅为 role 元数据；engine.py 不含 body.role/body.kind/isinstance(body) 分派（test_s1_s2_single_node_type_all_roles_are_metadata）。", "v2/tests/test_r21_remaining_static.py", None),
    "S3": ("static", "R22 实测：v2/engine 固定 6 文件（__init__/bus/engine/envelope/snapshot/timer），Engine 类唯一；折叠态与展开态配置经同一 spawn 入口进入同一 BackpressureEngine，无第二套节点类型或第二引擎（test_s3_folded_and_unfolded_use_same_engine_class_and_no_second_engine）。", "v2/tests/test_r21_remaining_static.py", None),
    "S6": ("static", "R22 实测：seal/escape_gate.py 实现手写逃生口默认关闭——advanced:true 无有效审批抛 ValueError；混入手写产物（无 GENERATED 头/# hash 行）被 audit_artifacts 拒绝；14 个真实生成物全过；config_loader 装配时强制调用 enforce_bodies。test_s6_handwritten_escape_gate_default_off_and_audit_artifacts 通过。", "v2/evidence/s6/escape-gate.json", None),
    "E5": ("static", "R22 实测：Engine 公开方法白名单恰为 add_body/deliver/publish/render_frames/restore/run/snapshot/stats/step/switch_graph_version/tick；bus 提供 declare 流实现替换；engine.py 无 register_plugin/register_hook/register_middleware/register_handler/register_type 扩展口（test_e5_extension_points_are_only_add_body_and_replace_stream_via_bus）。", "v2/tests/test_r21_remaining_static.py", None),
    "E10": ("static", "R22 实测：引擎 bodies 仅含顶层 14 体；signal_pool 的两个内聚子体（pool.command.feed/pool.drain）不注册进引擎；engine.py 源码不含 children/depth/recurs；引擎循环只调顶层 body.fn，递归在统一体 fn 内闭合（test_e10_recursion_inside_fn_engine_only_toplevel_and_unaware_of_children）。", "v2/tests/test_r21_remaining_static.py", None),
    "M2": ("static", "R22 实测：meta/codegen.py 为 13 行通用壳，仅按引用委托资源线模板 render_code，无 behavior kind 具名分支、无片段语义分类、无内容解析（源码逐行核对；test_m3_meta_codegen_has_no_concrete_behavior_template_names 断言 codegen 无具体名且 ≤25 行）。", "v2/meta/codegen.py", None),
    "M3": ("static", "R22 实测：代码线 meta/codegen.py 不含 rolling_indicator/tick_source/factor_sink/delta_source/recorder/signal_source/delay_feedback/materializer/dashboard_view/signal_pool/exec_order/factor_perf/factor.ma20/market.bars/entity.snapshot 任一具体名；这些名只出现在资源线 codegen_templates.py（test_m3 静态扫描 hits=[]）。", "v2/tests/test_constraint_static_r18.py", None),
    "M9": ("probe", "R22 实测：test_m9 把 loader.lookup/describe 与 ResourceLoader.describe 替换为必抛异常，随后 tick/deliver/publish 配置变更，渲染帧 ≥1、bodies=14；engine/*.py 源码不含 loader.lookup/parse_config/describe/expand_template；运行期无配置期能力残留。", "v2/tests/test_r21_remaining_static.py", None),
    "G2": ("static", "R22 实测：test_g2_boundary_layers_outer_to_inner_order_structure 经 boundary.build_model 生成边界原语，断言最外画布标题在背景层、协议汽泡 x/y 小于色身小于生活环境且外框宽度/高度逐层包含，三层标题分别为第一层/第二层/第三层，符合 v25 外→内层次。", "v2/tests/test_constraint_static_r18.py", None),
    "T2": ("static", "R22 实测：five-layer-capability.json all_ok=true，五层能力 L1 黑盒 18 函数/3 文件、L2 镜像 14/3、L3 注入 61/4、L4 白盒 27/4、L5 时间旅行 54/3，每层文件 exists 且 count>0（test_t2_five_layer_test_capability_report_has_real_cases_each_layer）。", "v2/evidence/test-layers/five-layer-capability.json", None),
    "A3": ("static", "R22 实测：test_a3 提案未采纳不改任何文件、零产物；拒绝不改配置；恶意采纳（缺 8 槽/非法形态/试图写 meta_body.py）被校验拒绝、配置不变、零产物；ai_decide 代码块不含 write_text/open(/v2/meta/v2/engine/artifacts_dir//factory(。", "v2/tests/test_constraint_static_r18.py", None),
    "A4": ("static", "R22 实测：lock.classify_risk 高风险(core/engine/seal/lock.py/.github) required=2、中风险(meta/terminal/stub) required=1、低风险(config/resources) required=0；高风险 1 人被拒、中风险 0 人被拒、作者自批被拒（test_a4_risk_tiered_approval_routing）。分级路由机制已实现并有负向用例。", "v2/tests/test_r20_governance_gates.py", None),
    "C2": ("probe", "R22 实测：tools/progress_board.py compute_progress 只取系统证据（引擎事件/校验器/产物）；写入 ai-claim.json 声称全绿不改变结果（13/14、红 1）；缺产物的体 reasons 含 generated artifact missing，红=未完成（test_progress_board_system_evidence_only_and_detects_red）。", "v2/tests/test_progress_board_r19.py", None),
    "C3": ("probe", "R22 实测：进度=绿色统一体数/总数由系统计算（compute_progress green/total）；AI 声明文件被忽略，不能篡改进度百分比；缺产物体计入红（test_progress_board_system_evidence_only_and_detects_red）。", "v2/tests/test_progress_board_r19.py", None),
}

# 保留不通过（R18 未关闭项，R22 复跑仍无直接证据）
CON_FAIL_RETAINED = {
    "L2": gap("手写核心白名单（仅引擎常数 + 元统一体常数）无源码清单枚举/测试证明；第三手写核心是否存在未取得直接核对。", "手写核心边界未被门禁守护。", "补手写核心白名单源码清单与测试，枚举核心外无第三个手写模块。"),
    "L10": gap("种子核心不含完整模块实现/完整管线/四入口/业务算子模板——无静态扫描核对该清单。", "种子超范围内容未被自动排查。", "补种子核心内容白名单扫描，超出部分必须由 L1 生成并断言。"),
    "M4": gap("‘只依赖 8 不变量白名单、白名单外 import 链接失败’无 import 白名单测试；meta 仍引入 yaml/pathlib/ui 设计模块等。", "依赖白名单未被门禁守护。", "补 import 白名单校验与越界 import 失败用例。"),
    "M5": gap("‘新增算子/模板/schema/形态/看板/视图→meta 行数 diff=0’无跨新增用例的行数 diff 测试；当前仅 codegen 壳 ≤25 行快照。", "元核心不随业务膨胀的承诺缺回归证据。", "补新增业务体后 meta 行数 diff=0 的对照测试。"),
    "M6": gap("代码线/资源线/配置线三线分离无白名单/扫描核对证据。", "三线归属边界未被守护。", "补三类归属源码清单与越界引用校验。"),
    "M7": gap("三条配置铁律中 R3‘只含数据不含逻辑’无静态扫描核对；配置内联实现/过程描述/逻辑语句未被自动排查。", "配置含逻辑的风险未被自动排查。", "补配置纯数据扫描，内联实现/过程描述/逻辑语句均被拒。"),
    "G6": gap("结界上锁当前未闭环：lock exit 1 / LOCK_MISMATCH 12，三单 pending、approvers=[]、无 signer、未 seal；test_g6 仅证明 CI 引用 lock.py、lock.py 含 classify_risk/required_approvers、pre-commit 钩子调用 lock status，不代表已批准上锁。", "结界代码未处于已上锁/已批准保护状态，G6‘已上锁’当前不成立。", "人类书面审批（≥2 人、互异、非作者）闭环后 lock.py seal 重封并重跑故意违规测试。"),
    "T1": gap("测试未证明为 8 字段统一体跑在同一引擎、消费同一批事件并产出 TestResultEvent：pytest 主体为外部脚本；v2/config 14 体中无测试统一体；role.tester 仅为测试内 dashboard_view 克隆，无 TestResultEvent 生产体在引擎内产出。", "‘测试是统一体而非外挂脚本’的核心口径未被证据覆盖。", "在配置中注册 8 字段测试统一体，于同引擎消费事件并产出 TestResultEvent，补端到端用例。"),
    "C4": gap("5 秒判单卡 / 5 分钟判全系统的判定窗口无时延探针或日志；异常规则阈值为 3s，5s/5min 判时未实测；progress_board 仅判定红/绿，未测判时 SLA。", "看板判时 SLA 未取得直接证据。", "补单卡 5s / 全系统 5min 判定时延探针与样例日志。"),
}

# 本轮由通过降级为不通过（当前复跑证据反证）
CON_FAIL_NEW = {
    "C1": gap("R22 独立复跑 stage3：六件事第 ⑥ 项‘删掉它别的还能跑’ six_6_delete_keeps_others_run=0/100；删除模板并 hot_sync 后，被删体仍留在 engine.bodies（removed_from_engine=false ×100）；live-deploy-evidence all_done=false；4 个证据一致性测试失败。", "完成判据第⑥项删除检验当前不成立；阶段3 不能宣布六件事闭环。", "修复 hot_sync 对直接注册进引擎的模板体的删除传播（移除订阅/计数/定时/引擎条目），重跑 stage3 使 six_6=100、all_done=true。"),
    "T6": gap("R22 独立复跑：删除任一顶层/展开态池统一体后，其余仍编译运行的删除检验在模板层 six_6=0/100——被删体未从运行引擎移除；test_stage3_live_evidence_all_100_templates_six_done 等失败。", "删除检验门禁当前不成立。", "同 C1：补齐运行期删除传播并复跑删除用例。"),
}

def build_constraints():
    base = load(R18 / "constraints-ledger.json")
    rows = []
    for c in base["constraints"]:
        c = copy.deepcopy(c); cid = c["id"]
        if cid in CON_PASS_NEW:
            kind, excerpt, evfile, _ = CON_PASS_NEW[cid]
            c["verdict"] = "pass"
            c["evidence"] = {"kind": kind, "ref": evfile, "excerpt": excerpt, "evidence_file": evfile, "gap": None}
        elif cid in CON_FAIL_RETAINED:
            c["verdict"] = "fail"
            g = CON_FAIL_RETAINED[cid]
            c["evidence"] = {"kind": "gap", "ref": None, "excerpt": None, "evidence_file": None, "gap": g}
        elif cid in CON_FAIL_NEW:
            c["verdict"] = "fail"
            g = CON_FAIL_NEW[cid]
            c["evidence"] = {"kind": "gap", "ref": None, "excerpt": None, "evidence_file": None, "gap": g}
        rows.append(c)
    return {"total": len(rows), "constraints": rows}

# ---------------------------------------------------------------- 需求
REQ_PASS = {"REQ-02","REQ-05","REQ-06","REQ-07","REQ-08","REQ-10","REQ-12","REQ-14","REQ-16","REQ-17","REQ-03"}
REQ_FAIL = {
    "REQ-01": "最终验收未在治理闭环下达成：审批 pending、seal 未封（NC-08）；托管 v2-seal 最新运行仍针对 48e38b1、第 6 步锁失败、后续 skipped，HEAD 82642c2 与生产提交 38009ed 未重跑托管（P2-c）；T2-8 独立性保留（P2-e）。",
    "REQ-04": "P0-6 结界上锁闭环失败：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（lock-status.log）。",
    "REQ-09": "测试统一体协议同构未证明（T1 仍未通过）；先测后开发留档 27 对；最小桩 27 行达标；五层测试能力报告已达成（T2 通过）但测试体作为统一体在引擎内消费事件并产出 TestResultEvent 未证明。",
    "REQ-11": "四入口同配置同哈希为仓库内部证据，无外部独立对照实现或黄金向量；入口一致性未经第三方独立来源复核（同 P2-e）。",
    "REQ-13": "阶段 0 上锁未闭环；阶段2/3 删除检验未通过（six_6=0/100）；各阶段门禁未全部关闭；四件汇报封存受治理 pending 阻塞。",
    "REQ-15": "模板在合成/临时引擎运行；量化业务语义未全量闭环；signal_pool 子体 timed_delay/drain 在父体生成代码内联、未单独注册进引擎；无外部第三方独立对照/黄金向量。",
}

def build_requirements():
    base = load(R18 / "requirements-ledger.json")
    rows = []
    for r in base["requirements"]:
        r = copy.deepcopy(r); rid = r["id"]
        if rid in REQ_PASS:
            r["verdict"] = "pass"; r["gaps"] = []
            if rid == "REQ-03":
                r["evidence"] = [{"kind": "test", "ref": "raw/static-r22.log", "excerpt": "14 个常驻体经生成产物加载；legacy operators.factory 替换为必抛异常后 lookup 全 callable；codegen 源无 factory import；stage3 legacy_factory_calls=0。残差：loader 源对未注册 ref 仍保留 fallback 分支；signal_pool 子体内联。", "evidence_file": "v2/tests/test_r16_strict_gaps.py"}]
                r["note"] = "常驻体纯配置链在 R22 复跑成立；内联子体与外部参照为残余缺口，不单独阻断本需求。"
        else:
            r["verdict"] = "fail"; r["gaps"] = [REQ_FAIL[rid]]
        rows.append(r)
    return {"total": len(rows), "requirements": rows}

# ---------------------------------------------------------------- H/WB
# 保留 R18 通过集；WB13 因 R22 E2E 步骤 12/13/14（表达式控制台/DSL 导出/命令面板+全局搜索）与后端用例直接对应而通过。
H_PASS = {"H13", "H24"}
WB_PASS = {"WB9", "WB10", "WB11", "WB12", "WB13"}
WB13_GAP_CLOSED = "R22 实测：E2E 12_expr_eval（表达式白名单求值 value=16）、13_dsl_export（DSL 导出 16616 字符）、14_command_palette_search/15_locate（命中 1、定位 probe.ui_r18）；后端 test_dsl_expr_artifact_views、test_command_palette_and_global_search_backend 通过。"

def build_hwb():
    base = load(R18 / "hwb-ledger.json")
    H, WB = [], []
    for x in base["H"]:
        x = copy.deepcopy(x)
        x["verdict"] = "pass" if x["id"] in H_PASS else "fail"
        H.append(x)
    for x in base["WB"]:
        x = copy.deepcopy(x)
        if x["id"] in WB_PASS:
            x["verdict"] = "pass"
            if x["id"] == "WB13":
                x["evidence"] = {"kind": "probe", "ref": "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json", "excerpt": WB13_GAP_CLOSED, "evidence_file": "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json", "gap": None}
        else:
            x["verdict"] = "fail"
        WB.append(x)
    return {"H_total": 25, "WB_total": 14, "H": H, "WB": WB,
            "summary": {"H_total": 25, "WB_total": 14, "H_pass": len(H_PASS), "WB_pass": len(WB_PASS)}}

# ---------------------------------------------------------------- NC
NC_CLOSED = {"NC-03","NC-04","NC-05","NC-06","NC-09","NC-10","NC-11","NC-12","NC-13"}
NC_OPEN_NOTES = {
    "NC-01": "H1–H25 人工界面完整度多数条目后端路由/测试存在，但专项交互未在浏览器 E2E 逐项复核；非阶段2 门禁规格，继续保留。",
    "NC-02": "WB1–14 自由设计工作台验收多数条目后端存在，WB13 本轮通过；其余专项交互未逐项复核，继续保留。",
    "NC-07": "T2 五层测试能力报告已达成；T1 测试统一体在引擎内消费事件并产出 TestResultEvent 未证明；先测后开发留档 27 对。保留。",
    "NC-08": "阶段0 G6 锁治理仍待人类终审：lock exit1/12、三单 pending、approvers=[]、无 signer、未 seal；不伪造审批。",
}

def build_nc():
    base = load(R18 / "nc-ledger.json")
    rows = []
    for x in base["ncs"]:
        x = copy.deepcopy(x); nid = x["id"]
        if nid in NC_CLOSED:
            x["verdict"] = "pass"; x["state"] = "closed"; x["closed"] = True
            if nid == "NC-12":
                x["note"] = "R22 闭环：14 生成产物可执行并被加载、loader 偏好生成、codegen 不回落手写注册表、浏览器 E2E 生成应用新体、stage3 legacy_factory_calls=0；残差——signal_pool 子体 timed_delay/drain 在父体生成代码内联未单独注册进引擎；无外部第三方独立参照/黄金向量（记 P2-e/REQ-11）。"
            elif nid == "NC-05":
                x["note"] = "R22 闭环：A1 生命周期仅经 API 且写审计、A2 变更记 diff/理由/测试/风险并原子回滚、A3 AI 越权侧门被拒、A4 风险分级路由、A5 回滚记录并恢复、A6 破坏性 schema 需主版本+migration；审计链篡改可检出。"
            elif nid == "NC-06":
                x["note"] = "R22 闭环：B1 种子生成 L1 且样例通过、B2 L1 可加载运行、B3 N≥20 配置字节一致、B4 schema 自描述、B5 引擎不参与自举、B6 回滚可演练且树一致；外部独立参照保留于 P2-e。"
        else:
            x["verdict"] = "fail"; x["state"] = "open"; x["closed"] = False; x["note"] = NC_OPEN_NOTES[nid]
        rows.append(x)
    return {"total": len(rows), "ncs": rows}

# ---------------------------------------------------------------- 阶段
STAGES = [
    {"stage": "STAGE-0", "verdict": "fail", "gates": ["P0-1 手写核心行数","P0-2 违规被拦","P0-3 色身","P0-4 环境","P0-5 32 形态","P0-6 结界上锁","P0-7 真实运行两卡片","P0-8 无伪造"],
     "sub": ["P0-1 通过（loc：engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标）",
             "P0-2/P0-3/P0-4/P0-5 由 586 passed 用例支撑（4 项失败均为 stage3 证据一致性）",
             "P0-8 代码审计未见伪造",
             "P0-6 不通过：lock exit1/12、三单 pending、approvers=[]、无 signer、seal 未执行",
             "P0-7：真实 Chromium E2E 打开画布、引擎消费新体 probe.ui_r18、sink 收帧 3"],
     "gaps": ["上锁治理未闭环，需人类书面审批后 seal（AI 不代签/不伪造）。"]},
    {"stage": "STAGE-1", "verdict": "pass", "gates": ["纵向打通 3 体","六件事证据","删除检验"],
     "sub": ["source→calc→sink 纵向打通；纵向/删除用例在本轮全绿；bootstrap_probe runtime_load 14/14 all_ok、l1_regen_equal=true。"],
     "gaps": []},
    {"stage": "STAGE-2", "verdict": "fail", "gates": ["15 语义/10 场景","6 体由元生成","删除检验","纯配置延伸门禁","T2-8 字节一致"],
     "sub": ["协议覆盖/生成/模块开关/同源用例在本轮全绿；字节一致 14/14；行为等价 12/12；loader 偏好生成、codegen 不回落手写注册表；E2E 生成应用新体。"],
     "gaps": ["删除检验未通过（stage3 six_6=0/100，被删体未从运行引擎移除）；signal_pool 子体 delay/drain 内联；外部独立实现/黄金向量未取得（P2-e）。"]},
    {"stage": "STAGE-3", "verdict": "fail", "gates": ["100 模板编译","linter≥30","R1–R7","活部署 100/100","删除检验"],
     "sub": ["活部署 live_effect_observed 100/100（85 event+15 sink，zero_unexpected=[]）；linter≥30 用例通过；R1–R7 true；100 模板从生成模块加载。"],
     "gaps": ["six_6_delete_keeps_others_run=0/100、all_done=false；模板在合成/临时引擎运行；4 个证据一致性测试失败。"]},
    {"stage": "STAGE-4", "verdict": "fail", "gates": ["B1–B4","N≥20 等价","回滚 B6","引擎不参与"],
     "sub": ["bootstrap_probe 证据达成；stage4 20 子进程独立自举+真回滚、哈希全等、rollback_ok=true、rollback_tree_identical=true、engine_participates=false。"],
     "gaps": ["T2-8 外部独立参照/黄金向量未取得（P2-e 保留）；内部等价不等同于外部独立语义复核。"]},
]

def build_stages(): return {"stages": STAGES}

if __name__ == "__main__":
    R22.mkdir(parents=True, exist_ok=True)
    for name, obj in [("constraints-ledger", build_constraints()), ("requirements-ledger", build_requirements()),
                      ("hwb-ledger", build_hwb()), ("nc-ledger", build_nc()), ("stage-ledger", build_stages())]:
        (R22 / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 计数
    cl = build_constraints(); rl = build_requirements(); hw = build_hwb(); nc = build_nc()
    print("CON", sum(c["verdict"]=="pass" for c in cl["constraints"]), sum(c["verdict"]=="fail" for c in cl["constraints"]))
    print("REQ", sum(r["verdict"]=="pass" for r in rl["requirements"]), sum(r["verdict"]=="fail" for r in rl["requirements"]))
    print("H", sum(x["verdict"]=="pass" for x in hw["H"]), "WB", sum(x["verdict"]=="pass" for x in hw["WB"]))
    print("NC closed", sum(x["closed"] for x in nc["ncs"]), "open", sum(not x["closed"] for x in nc["ncs"]))
