"""统一体量化交易系统 · 工作台启动入口（仅 Python 标准库）。"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import inspect
import json
import os
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from backtest.runner import (
    REAL_DAY_INTERVAL,
    register_system_timers,
    run_backtest,
)
from bodies.ai_gateway import AiGatewayBody, UnknownAiToolError
from bodies.audit import AuditBody
from bodies.business import load_bar_file
from bodies.collab import CollaborationBody
from bodies.definition_browser import DefinitionBrowserBody
from bodies.designer import (
    CompilerBody,
    ConsoleViewBody,
    DesignerBody,
    InputSourceBody,
    ProblemViewBody,
    RefactorLogViewBody,
    RendererBody,
    SnapshotDiffViewBody,
    TimerViewBody,
    ValidatorBody,
)
from bodies.gate import GateBody
from bodies.generator import (
    ARTIFACT_ERROR_KIND,
    ARTIFACT_KIND,
    GENERATOR_STREAM,
    GeneratorBody,
)
from bodies.monitor import MonitorBody
from bodies.registry import RegistryBody
from bodies.replay import ReplayBody
from bodies.tester import TesterBody
from config.real_graph import (
    DEFAULT_END,
    DEFAULT_START,
    DEFAULT_SYMBOLS,
    build_real_dsl,
    default_tdx_dir,
)
from config.business_graph import BUSINESS_DSL
from config.catalog import CARDS, COLUMNS
from config.demo_graph import DEMO_DSL
from config.definition_store import (
    DefinitionConflict,
    DefinitionError,
    DefinitionNotFound,
    DefinitionStore,
    DefinitionValidationError,
    TransitionError,
    definition_digest,
)
from config.designer import (
    TYPE_META,
    catalog_view as designer_catalog_view,
    compile_view as designer_compile_view,
    eval_expression as designer_eval_expression,
    list_refactors as designer_list_refactors,
    record_refactor as designer_record_refactor,
    template_dsl as designer_template_dsl,
    validate_design as designer_validate_design,
)
from config.graph import (
    COLLAB_KINDS,
    COLLAB_STREAM,
    CONTROL_ACTIONS,
    CONTROL_KIND,
    CONTROL_STREAM,
    DESIGNER_BUS_STREAM,
    DESIGNER_KINDS,
    DESIGNER_UI_KINDS,
    INTERNAL_STREAMS,
    LIFECYCLE_KINDS,
    LIFECYCLE_STREAM,
    METRICS_STREAM,
    TIMER_TICKS_STREAM,
    compile_graph,
    container_to_dict,
    dsl_to_dict,
)
from config.linter import lint_graph
from config.safefixes import (  # v3-7 任务 4（P4-H32）：安全修复注册表（白名单五码）
    SAFE_FIXES,
    apply_safefixes,
    scan_safefixes,
)
from config.migration import migration_trial  # 任务 9（P1-9）：迁移回放试算（纯函数零落盘）
from config.patterns import pattern_summary
from config.ports import formula_registry_view, graph_port_view
from config.slots import six_slot_view
from config.testing import (
    TEST_SUITES,        # 任务 10（P1-10 测试面板）：可执行七套件词汇表（唯一源）
    test_layer_view,    # 任务 10：八层测试分类表（删除检验＝任务 20 并集注明）
)
from config.accel import accel_summary
from config.field import field_view
from config.generate import generate_artifact as designer_generate, verify_artifact
from config.xvalidate import run_xvalidate
from config.yaml_codec import dsl_to_yaml, yaml_to_dsl
from engine.bus import (
    BUFFER_BOUNDED,
    BUFFER_LATEST,
    SEM_COMMAND,
    SEM_SNAPSHOT,
    EventBus,
    StreamSpec,
)
from engine.core import Engine
from engine.envelope import event_from_dict, event_to_dict, new_event
from engine.store import StateStore
from engine.time_source import BacktestClock, LiveClock
from engine.trace import TraceRecorder
from runtime.fault import HealthLedger, guard_body
from runtime.partition import (
    PARTITION_OF,
    PARTITION_TABLE,
    XPROC_ROUTES,
    DualProcessSystem,
    validate_partition_table,
)
from sdk.composite import CompositeBody
from sdk.refactor import migrate_switch, write_record
from sdk.timer_client import TimerClient, TimerControlBody
# 任务 12（P12/H30/D-12，doc A:297）：引擎基线活算——共享单一语义源
# tools/engine_baseline.py（status_view 引擎不变指示与 verify_artifacts
# 链 C 同 import，零旁路；仅 stdlib）。
from tools.engine_baseline import check_integrity as _check_engine_integrity

ROOT = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(ROOT, "ui")
# 任务 12（P12/H30/D-12，doc D:74 前三指示）：引擎基线对照面——engine/
# 活算 sha256 vs tools/engine_baseline.json 九文件清单（基线锚 c65e4d6；
# 维护＝spec 修订制，见基线文件注记）。
ENGINE_ROOT = os.path.join(ROOT, "engine")
ENGINE_BASELINE_PATH = os.path.join(ROOT, "tools", "engine_baseline.json")
SUBJECTS = ["600000.SH", "000001.SZ", "300750.SZ"]
CLOCK_BODY = "clock.heartbeat"
CLOCK_KIND = "clock.tick"
CLOCK_INTERVAL = 1.2
CLOCK_SPAN = 120.0
REPLAY_MAX_DAYS = 400
# 任务 6 复核修复（2026-11-24）：replay 为数据管线体（spec.md:120），数据域体
# 不带 sys. 平台前缀——/api/graph.bodies 须含 id=='replay'（checklist 6.3 探针）。
# 甲板卡片排除随之弃 sys. 前缀过滤、改显式装配基础设施名单：卡片集合＝编译期
# 体∪守卫包装体（spec §1.4 row 8），sys.monitor/replay/sys.timer.control 不产
# 生卡片，甲板集合不变。
DECK_INFRA_IDS = frozenset(
    {
        "sys.timer.control",
        "sys.monitor",
        "replay",
        "registry",
        "gate",
        "audit",
        # 任务 5（P0-1）：设计器六体——平台基础设施，不产生甲板卡片
        # （designer 体卡 timer 字段仍见 /api/graph bodies，非甲板卡）。
        "input_source",
        "designer",
        "validator",
        "compiler",
        "renderer",
        "problem_view",
        # 任务 9（P9/H25 doc A §4:172-175）：设计面四视图体——平台基础设施
        # （§4 树六枚视图类统一体凑齐；手工装配面体，参照六体先例），
        # 不产生甲板卡片。
        "timer_view",
        "snapshot_diff_view",
        "refactor_log_view",
        "console_view",
        # 任务 10（P1-10 测试面板）：测试器体——平台基础设施（doc C §5.3；
        # registry→tester→gate→audit 生命周期链），不产生甲板卡片。
        "tester",
        # 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体——平台基础设施
        # （doc C §9:347 视图角色；audit 后位视图链尾），不产生甲板卡片。
        "definition_browser",
        # 任务 12（P1-12 AI 面板＋12.7 平台九体）：生成器体＋AI 工具网关体——
        # 平台基础设施（doc C §9:343/348；spec §3 九体表 generator/ai_gateway），
        # 不产生甲板卡片。
        "generator",
        "ai_gateway",
        # 任务 3（v3-7 P3/H33 协作）：协作体——平台基础设施（网关面体，参照
        # bodies/designer.py 手工装配口径；doc D:206-211 任务/变更集/锁定），
        # 不产生甲板卡片（体态经 /api/collab/* 与协作页签视图）。
        "collab",
    }
)
SNAPSHOT_DIR = os.path.join(ROOT, "artifacts", "snapshots")
# 任务 4（P0-6 生命周期）：定义库生命周期请求 kind 清单（sys.lifecycle 流）。
# registry/gate/audit 三装配体承接（bodies/），经 System.lifecycle_action 持锁
# 同步排空（HTTP 线程调用即查即答，pump 期间不交叉——两路同持 self.lock）。
LIFECYCLE_ACTIONS = (
    "create_definition",
    "patch_definition",
    "archive_definition",
    "restore_definition",
    "validate",
    "run_tests",
    "generate",
    "publish",
    "migrate_designs",
    "publish_design",
    "rollback_design",
    # 任务 9（P1-9 迁移向导）：迁移脚本写入（registry 体派发 →
    # DefinitionStore.write_migration；回放试算走 /api/designer/migration-trial
    # 纯试算不落盘，fn_expr_trial 先例）
    "write_migration",
    # 任务 11（P1-11 审查 11.2）：审查动作四决策（doc D §3.10:185——批准/
    # 拒绝/要求修改/指派；registry 体派发 → review_definition 落记录留痕）
    "review",
    # 任务 20（P2-21 删除检验，doc C §5.1:201/§7.4:320）：删 X→其余仍
    # 生成/测试→恢复（registry 体派发 → run_deletion_check 真删真恢复
    # 无回归门；报告承载 passed，镜像 /test 状态约定）
    "deletion_check",
    # 任务 5（v3-7 P5/H13 发布向导）：定义回滚＋自动重新生成（doc D:196-197
    # 选目标版本→回滚→自动重新生成→审计；registry 体派发 →
    # DefinitionStore.rollback_definition/generate_artifacts——REST
    # POST /{id}/rollback 成功即自动接续 regenerate，审计恰两条留痕）
    "rollback",
    "regenerate",
)
LIFECYCLE_MAX_ROUNDS = 64  # 单次排空上限（防御级联失控；正常一轮即完）
# 任务 3（v3-7 P3/H33 协作）：协作请求 kind 清单（sys.collab 流）——与
# config.graph.COLLAB_KINDS 同集（HTTP /api/collab/* REST → collab_action
# 持锁同步排空，lifecycle_action 同口径；未知 kind ValueError → 400）。
COLLAB_ACTIONS = (
    "lock",
    "unlock",
    "comment_add",
    "task_create",
    "task_assign",
    "task_transition",
    "changeset_register",
    "changeset_review",
    "changeset_merge",
)
COLLAB_MAX_ROUNDS = 64  # 单次排空上限（防御级联失控；协作每请求恰产一事件）
# 任务 5（P0-1 平台即统一体）：设计器六体排空上限（事件链 user.input→designer
# →validator/compiler→renderer/problem_view 五轮内静止；32 为防御冗余）。
# 任务 9（P9/H25 §4:172-175）：四视图体连排 problem_view 后——model.changed
# 同轮消费产 view.*（无人消费、同轮排空静止），链静止轮数不变（五轮）。
DESIGNER_MAX_ROUNDS = 32
# 任务 13（P1-13 草稿持久化 MF-7）：设计器草稿信封 schema 版本号——autosave
# 拍落盘（_autosave_draft_tick）与启动恢复（designer_draft_bootstrap）共用；
# 恢复端不识别即跳过（向后兼容锚点）。
DESIGNER_DRAFT_SCHEMA = 1
# 任务 13（MF-7 断开兜底）：客户端断开判定宽限——最近 /api 请求 4s 内视为
# 在线（浏览器遥测轮询 0.6s/2s 档）；超过即「已断开」，暂停中且草稿未收口
# 时复泵补 autosave 拍（auto_resume_for_pending_draft，worker 既有唤醒内
# 检查——不新增定时机制/线程/堆）。
DRAFT_RESUME_GRACE = 4.0
# 任务 19（P2-20 面板布局，doc D H22:311）：设计器面板布局持久化常量——
# 键集（三尺寸＋三折叠＋两停靠）、数值夹紧界（审核项 20「数值夹紧合理界」；
# 界内原样落盘、越界夹紧到界）、停靠枚举（审核项 20「dock 枚举校验」——
# POST 侧非法即 400 拒绝；GET 侧宽松回落缺省键）。未知键宽松跳过（T16 口径）。
PANEL_LAYOUT_BOUNDS = {
    "libW": (180, 520),     # 资源库栏宽（缺省 280＝.ds-main 既有列宽）
    "inspW": (200, 560),    # 检查器栏宽（缺省 320＝.ds-main 既有列宽）
    "bottomH": (100, 520),  # 底栏内容高（缺省 240＝#ds-bottom-body 既有高）
}
PANEL_LAYOUT_BOOLEANS = ("libCollapsed", "inspCollapsed", "bottomCollapsed")
PANEL_LAYOUT_DOCKS = ("left", "right")
# 任务 5（P0-1）：设计器六体角色字面值（doc A §3:95-146 逐字；装配体与
# TYPE_FACTORIES 工厂同源——/api/graph bodies 的 role 字段即此）。
# 任务 9（P9/H25 doc A §4:172-175）增补设计面四视图体（视图角色——与
# problem_view 同字面，doc A:236 卡片同构：只是角色描述和 state 摘要不同）。
DESIGNER_ROLES = {
    "input_source": "源角色",
    "designer": "设计角色",
    "validator": "校验角色",
    "compiler": "编译角色",
    "renderer": "视图角色(物化)",
    "problem_view": "视图角色",
    "timer_view": "视图角色",
    "snapshot_diff_view": "视图角色",
    "refactor_log_view": "视图角色",
    "console_view": "视图角色",
}
# 任务 9（P9/H25 doc A §4:172-175）：设计面四视图体 id——GET /api/designer/view/
# <id> 只读路由白名单（页签数据源；四体外 404——与业务面 view 体端点分域）。
DESIGNER_VIEW_IDS = frozenset({
    "timer_view",
    "snapshot_diff_view",
    "refactor_log_view",
    "console_view",
})
# 装配基础设施体 id（用户图体撞名让位清单；任务 12.7 前的保守防御）。
# 任务 5 增补设计器六体：DSL 编译同名体（TYPE_FACTORIES 单例契约）让位装配六体。
LIFECYCLE_INFRA_IDS = frozenset({
    "registry",
    "gate",
    "audit",
    "input_source",
    "designer",
    "validator",
    "compiler",
    "renderer",
    "problem_view",
    # 任务 9（P9/H25 doc A §4:172-175）：设计面四视图体（DSL 编译同名体让位
    # 装配体，bodies/designer.py 四视图体段）。
    "timer_view",
    "snapshot_diff_view",
    "refactor_log_view",
    "console_view",
    # 任务 10（P1-10 测试面板）：测试器体（DSL 编译同名体让位装配体，
    # bodies/tester.py；spec 九体表）。
    "tester",
    # 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体（DSL 编译同名体让位
    # 装配体，bodies/definition_browser.py；doc C §9:347 视图角色）。
    "definition_browser",
    # 任务 12（P1-12＋12.7 平台九体统一验收）：生成器体＋AI 工具网关体
    # （DSL 编译同名体让位装配体，bodies/generator.py / bodies/ai_gateway.py；
    # doc C §9:343/348；spec §3 九体表 generator/ai_gateway 行）。
    "generator",
    "ai_gateway",
})
# 任务 5（P0-1）：设计器六体 id 集——快照统一体集合口径过滤用（对称于
# _lifecycle_body_ids 的 Task 4 先例：headless 生成模板不装配设计器六体且
# restore 严格校验体集合相等；六体状态分片仍随 parts 惰性透传，模板对
# parts 无体集校验）。
DESIGNER_BODY_IDS = frozenset(DESIGNER_ROLES)
# 任务 12（P1-12＋12.7 平台九体）：装配挂载的平台引擎体 id 集——快照统一体
# 集合口径过滤用（generator：引擎驱动批处理体，订阅 ctl 非 sys.lifecycle
# 排空链——/api/graph 九体在册，doc C §9:343）。排除口径对称于任务 4/5 先例：
# headless 生成模板（任务 3 冻结）不装配该体且模板 restore 严格校验体集合
# 相等；状态分片仍随 parts 惰性透传（模板与 System.restore_snapshots 对
# parts 无体集校验，store digest 口径含分片——System↔headless 双向 digest
# 一致，tests/test_interop_two_targets.py）。
# 任务 3（v3-7 P3/H33 协作）增补 collab：协作体同为装配挂载的引擎驱动体
# （订阅 sys.collab 非 sys.lifecycle 排空链，HTTP 线程经 collab_action 持锁
# 同步排空），同口径排除——headless 模板体集不含；分片仍随 parts 透传
# （digest 含分片）。
PLATFORM_MOUNT_BODY_IDS = frozenset({"generator", "collab"})
# 任务 7（P1-7 顶栏/状态栏）：顶栏模式条七段（doc D :58 逐字——「模式：设计
# 校验 测试 生成 审查 发布 观测」；顺序不得偏）。顶部模式切换即「工作阶段」
# （doc D :78）——每段是阶段名而非工具按钮；ui/index.html .ds-phase 按钮标签
# 与此逐字对应（GET /api/status modes 字段为唯一下发口径）。
WORKBENCH_MODES = ("设计", "校验", "测试", "生成", "审查", "发布", "观测")
# 任务 7：状态栏三不变量段（doc D :74 前三段）——引擎不变/定时器唯一/无第二
# 通道为架构不变量，事实常真输出（非绑定项；绑定四项＝H20:309，见 status_view）。
WORKBENCH_INVARIANTS = {
    "engine_unchanged": True,  # 引擎不变
    "single_timer": True,      # 定时器唯一
    "no_second_channel": True, # 无第二通道
}
# 任务 7：测试状态→状态栏渲染文本（state 机器口径透传 start_tests 的 status
# 字段；未知状态原样透传不粉饰）。
TESTS_STATE_TEXT = {
    "idle": "未运行",
    "running": "运行中",
    "ok": "通过",
    "failed": "失败",
    "error": "出错",
}
# 任务 8（P1-8 函数页）：fixtures 演示库模块名（root/fixtures.py；函数页
# fn.ref 下拉数据源，GET /api/designer/fixtures → System.designer_fixtures）。
FIXTURES_MODULE = "fixtures"
# 任务 8（P1-8）：fn.expr 表单试跑上限（与表达式控制台 _EXPRESSION_MAX_CHARS
# 同量级；试跑域只做单次预演，不承接超长声明）。
FN_EXPR_MAX_CHARS = 2000


def fn_expr_trial(expr, state, events):
    """fn.expr 表单试跑（任务 8 P1-8）：语法即检（compile）＋单次求值预演。

    与表达式控制台（/api/designer/expression，AST 白名单安全域、只绑 sample）
    分域：fn.expr 是运行体声明，编译与求值口径与挂载执行完全同源
    （config/graph.py resolve_body_fn——compile(..., "eval")＋eval 绑
    state/events/e，e＝events[-1]，空 events 为 None）；试跑只是把「应用后
    才会发生的求值」提前到表单里做一次预演，非沙箱化降级。

    返回 {ok: True, value}（二元组结果展开为 [state, out_events] 两元列表
    并注明；不可 JSON 序列化转 repr 字符串并注明）或
    {ok: False, stage, error}（stage="syntax" 编译失败 / "runtime" 求值抛异常）。
    """
    if not isinstance(expr, str):
        return {"ok": False, "stage": "syntax",
                "error": "fn.expr 必须是字符串（got %s）" % type(expr).__name__}
    if not expr.strip():
        return {"ok": False, "stage": "syntax", "error": "fn.expr 不能为空"}
    if len(expr) > FN_EXPR_MAX_CHARS:
        return {"ok": False, "stage": "syntax",
                "error": "fn.expr 过长（%d 字符，上限 %d）"
                         % (len(expr), FN_EXPR_MAX_CHARS)}
    try:
        code = compile(expr, "<fn.expr:trial>", "eval")
    except SyntaxError as exc:
        return {"ok": False, "stage": "syntax",
                "error": "fn.expr 语法错误: %s" % (exc.msg or exc)}
    except (ValueError, MemoryError, RecursionError) as exc:
        # ValueError：源含 NUL 等；MemoryError/RecursionError：超深括号
        return {"ok": False, "stage": "syntax", "error": "fn.expr 解析失败: %s" % exc}
    events_list = events if isinstance(events, list) else []
    e = events_list[-1] if events_list else None
    try:
        value = eval(code, {}, {"state": state, "events": events_list, "e": e})  # noqa: S307
    except RecursionError:
        return {"ok": False, "stage": "runtime", "error": "fn.expr 嵌套过深"}
    except Exception as exc:  # noqa: BLE001 —— 试跑域任何求值异常结构化回报
        return {"ok": False, "stage": "runtime",
                "error": "%s: %s" % (type(exc).__name__, exc)}
    notes = []
    if isinstance(value, tuple) and len(value) == 2:
        value = [value[0], value[1]]
        notes.append("二元组结果：(state, out_events)")
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        value = repr(value)
        notes.append("结果不可 JSON 序列化，已转为 repr 字符串")
    result = {"ok": True, "value": value}
    if notes:
        result["note"] = "；".join(notes)
    return result


# 域错 → HTTP 状态映射（409 乐观锁冲突/非法跳转/发布门禁，404 不存在，
# 400 校验失败；任务 4.3/4.5）。
_LIFECYCLE_STATUS = {
    "conflict": 409,
    "transition": 409,
    "gate": 409,
    "not_found": 404,
    "validation": 400,
    "error": 400,
}


def _audit_ts(value):
    """v3-7 任务 6（P6/H15）审计时间过滤参数归一（doc D:202 按时间筛选）。

    口径（docstring 契约）：unix 秒（int/float/数字字符串）或 ISO 8601
    （datetime.fromisoformat，Z 后缀兼容；naive 视为 UTC——审计行 recordedAt
    为 time.time() unix 秒，比较在 unix 秒域）。None/空串 → None（不过滤）；
    非法值 ValueError（REST 层 400 validation）。
    """
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    iso = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(iso)
    except ValueError as exc:
        raise ValueError(
            "时间参数须是 unix 秒或 ISO 8601：%r" % (value,)
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
}

# 任务 17 缺口 3（③ F1-F3/② VU-14/15/16）：fn 调用窗口 formulas.* 采样器常量
FN_TRACE_RECENT = 5       # 每函数保留最近 N 次调用快照
FN_TRACE_MAX_VARS = 8     # f_locals 快照最多变量数
FN_TRACE_VAR_CHARS = 48   # 每变量 repr 截断
FN_TRACE_RET_CHARS = 64   # 返回值 repr 截断
FN_TRACE_MAX_FUNCS = 200  # 采样函数记录上限（防无界增长）
FN_TRACE_MAX_BACK = 12    # 任务 17 缺口 5：调用栈回溯上限帧数（formulas.* 帧→统一体 fn 帧）


class _FnSampler:
    """任务 17 缺口 3：sys.setprofile 采样器——fn 调用窗口内 formulas.* 调用全字段。

    设计停点裁决 (a)（2026-11-19 18:59）：记函数名/族别/形态/计数/最近 N 次
    参数 f_locals 有界快照/返回值/耗时；由缺口 13 debug-views 开关门控
    （System.fn_trace_enabled），生产关态零开销（pump 只查一个布尔，回调不装）。
    CPython 专属性循缺口 12 getallocatedblocks 先例；formulas 包零改动：
    只读 frame/code 反射，不命中 formulas.* 模块的调用直接返回（最快路径）。
    """

    def __init__(self):
        # 任务 17 缺口 5：body_codes＝mount 期绑定（bind_bodies 登记），不随采样 reset 清零
        # （set_fn_trace(False) 关采样清 body_family 数据后，重开仍可归因——绑定属装配面）。
        self.body_codes: dict[int, str] = {}
        self.reset()

    def reset(self) -> None:
        """重置采样（随 _mount 重挂清零，与 trace/hot_allocs 同生命周期）。"""
        self.funcs: dict[str, dict] = {}
        self._starts: dict[int, int] = {}
        self._keys: dict[int, str] = {}
        # 任务 18 单元 4（②VU-17/①F8，13.11.7）：每调用分配计数——call 时记
        # getallocatedblocks 起点，return 时差值入 recent[].alloc（热点路径零分配观测）。
        self._allocs: dict[int, int] = {}
        # 任务 17 缺口 5（⑤ 17 代表行/② VU-13）：本卡调用集族形态——
        # body_family＝body id → {族字母: 调用数}（profile 回调按调用栈归因累计；
        # 采样数据面，随 reset 清零；body_codes 绑定面在 __init__/bind_bodies）。
        self.body_family: dict[str, dict[str, int]] = {}

    def bind_bodies(self, bodies) -> None:
        """任务 17 缺口 5：登记统一体 fn 帧 code → body id（复合体递归子体）。

        只读反射 fn.__code__，引擎/SDK 零改动；守卫包裹体（faults 开启时）登记
        的是守卫包装 code——与实际执行帧一致。覆盖式重绑（switch_dsl 重挂后
        _mount 以新体集重建采样器，旧绑定随旧实例丢弃）。
        """
        self.body_codes = {}
        stack = list(bodies)
        while stack:
            body = stack.pop()
            fn = getattr(body, "fn", None)
            code = getattr(fn, "__code__", None)
            if code is not None:
                self.body_codes[id(code)] = body.id
            for child in getattr(body, "children", ()) or ():
                stack.append(child)

    @staticmethod
    def _family_of(module: str) -> str:
        """族别＝形态＝family_a/b/c/d 模块尾字母；非 family_* 模块诚实记 —。"""
        for letter in "ABCD":
            if module == "formulas.family_%s" % letter.lower():
                return letter
        return "—"

    def profile(self, frame, event, arg):
        """sys.setprofile 回调：只处理 formulas.* 的 Python 函数 call/return。"""
        if event == "call":
            module = frame.f_globals.get("__name__", "")
            if not module.startswith("formulas."):
                return
            name = frame.f_code.co_name
            key = "%s.%s" % (module, name)
            record = self.funcs.get(key)
            if record is None:
                if len(self.funcs) >= FN_TRACE_MAX_FUNCS:
                    return
                record = {
                    "key": key,
                    "module": module,
                    "name": name,
                    "family": self._family_of(module),
                    "form": self._family_of(module),
                    "count": 0,
                    "total_ns": 0,
                    "last_ns": 0,
                    "recent": [],
                    "last_ret": "—",
                    # 任务 18 单元 4（②VU-16/①F6）：形态 D 结构化返回（dret：iterations/converged/status）
                    "dret": None,
                    # 任务 17 缺口 5：本函数被哪些统一体调用（body id → 次数，调用栈归因）
                    "bodies": {},
                }
                self.funcs[key] = record
            record["count"] += 1
            frame_id = id(frame)
            self._starts[frame_id] = time.perf_counter_ns()
            self._keys[frame_id] = key
            # 任务 17 缺口 5（⑤ 17 代表行/② VU-13）：沿调用栈回溯最近统一体 fn 帧，
            # 把本次 formulas.* 调用归因到本卡（body id），按体×族累计调用数。
            owner = self._attribute_body(frame)
            if owner is not None:
                fams = self.body_family.setdefault(owner, {})
                fams[record["family"]] = fams.get(record["family"], 0) + 1
                record["bodies"][owner] = record["bodies"].get(owner, 0) + 1
            record["recent"].append(
                {
                    "locals": {
                        var: repr(value)[:FN_TRACE_VAR_CHARS]
                        for var, value in list(frame.f_locals.items())[:FN_TRACE_MAX_VARS]
                    },
                    "ns": 0,
                    "ret": None,
                    "alloc": None,
                    "body": owner,
                }
            )
            if len(record["recent"]) > FN_TRACE_RECENT:
                del record["recent"][: len(record["recent"]) - FN_TRACE_RECENT]
            # 任务 18 单元 4（13.11.7）：本调用分配计数起点
            self._allocs[frame_id] = sys.getallocatedblocks()
        elif event == "return":
            frame_id = id(frame)
            key = self._keys.pop(frame_id, None)
            t0 = self._starts.pop(frame_id, None)
            if key is None or t0 is None:
                return
            record = self.funcs.get(key)
            if record is None:
                return
            ns = time.perf_counter_ns() - t0
            record["last_ns"] = ns
            record["total_ns"] += ns
            record["last_ret"] = repr(arg)[:FN_TRACE_RET_CHARS]
            # 任务 18 单元 4（13.11.7）：本调用分配计数终点（差值＝本次调用净分配块数）
            start_blocks = self._allocs.pop(frame_id, None)
            if start_blocks is not None and record["recent"]:
                record["recent"][-1]["alloc"] = max(
                    0, sys.getallocatedblocks() - start_blocks
                )
            # 任务 18 单元 4（②VU-16/①F6）：形态 D 迭代求解函数（risk_parity 等）返回
            # {"weights","iterations","converged","status"}——结构化捕获 dret（降级/迭代次数观测）。
            if (
                record["family"] == "D"
                and isinstance(arg, dict)
                and "status" in arg
            ):
                record["dret"] = {
                    "iterations": arg.get("iterations"),
                    "converged": bool(arg.get("converged", False)),
                    "status": str(arg.get("status"))[:40],
                }
            if record["recent"]:
                record["recent"][-1]["ns"] = ns
                record["recent"][-1]["ret"] = record["last_ret"]

    def _attribute_body(self, frame) -> str | None:
        """任务 17 缺口 5：从 formulas.* 帧向上回溯 FN_TRACE_MAX_BACK 帧找统一体 fn 帧。

        命中 body_codes（含复合子体/守卫包装 code）即返回 body id；
        超界/未命中诚实返回 None（无本卡归因）。
        """
        back = frame.f_back
        for _ in range(FN_TRACE_MAX_BACK):
            if back is None:
                return None
            owner = self.body_codes.get(id(back.f_code))
            if owner is not None:
                return owner
            back = back.f_back
        return None

    def view(self) -> list[dict]:
        """函数记录列表（总耗时降序）；recent 为快照深拷贝（调用方可改）。"""
        rows = []
        for record in self.funcs.values():
            row = dict(record)
            row["recent"] = [dict(item) for item in record["recent"]]
            rows.append(row)
        rows.sort(key=lambda item: (-item["total_ns"], item["key"]))
        return rows


def _snapshot_digest(part_hashes) -> str:
    """任务 16（P2-17 快照哈希）：快照总 digest——十六进制小写 sha256。

    公式：digest = sha256("\\n".join(["<body_id>:<sha256>" 按 body_id 升序]))——
    覆盖全部分片（body_id＋该分片原字节的 sha256），确定性、与写入顺序无关；
    空分片集即 sha256("")（e3b0c442…b855）。只覆盖分片，不含 inflight/meta
    其余字段（inflight 未纳入哈希——审核项 17 只要求分片与总 digest）。
    persist_snapshots 落盘与 restore_snapshots 复核共用同一公式。
    """
    lines = [
        "%s:%s" % (str(body_id), str(part_hash))
        for body_id, part_hash in sorted(part_hashes)
    ]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


class System:
    """引擎装配与工作台状态（暂停、速度、注入游标、定时器）。"""

    def __init__(self, interval: float = 0.15, clock=None, advance_step=None,
                 dsl=None, seed: int = 7, bus_class=None,
                 faults: dict | None = None,
                 definitions_root: str | None = None,
                 audit_path: str | None = None,
                 artifacts_dir: str | None = None):
        self.lock = threading.RLock()
        self.trace = TraceRecorder()
        self.clock = clock if clock is not None else LiveClock()
        self.advance_step = advance_step
        self.seed = int(seed)
        # S23：流实现可替换（默认内存总线）与失败隔离（E1/E3）
        self.bus_class = bus_class if bus_class is not None else EventBus
        self.faults = dict(faults) if faults else {}

        # 图 DSL 深拷贝：默认演示图（既有测试依赖），可显式切到业务图
        self.dsl = copy.deepcopy(dsl if dsl is not None else DEMO_DSL)
        for node in self.dsl.get("bodies") or []:
            if node.get("id") == "data.market_source":
                node.setdefault("params", {})["seed"] = self.seed

        self.dsl_name = "demo"
        # 任务 4（P0-6 生命周期）：定义库/审计层锚点（七层路径表 4.6）。可注入
        # 临时目录（测试隔离——generate 产物树/审计层不落仓库）；缺省仓库根
        # 锚定（不随 CWD 漂移）。装配零 I/O——目录文件由首次生命周期请求 /
        # 服务器启动迁移惰性落地。
        self.artifacts_dir = (
            artifacts_dir if artifacts_dir is not None
            else os.path.join(ROOT, "artifacts")
        )
        self.definitions_root = (
            definitions_root if definitions_root is not None
            else os.path.join(ROOT, "definitions")
        )
        self.audit_path = (
            audit_path if audit_path is not None
            else os.path.join(self.artifacts_dir, "audit.jsonl")
        )
        # 任务 13（P1-13 草稿持久化 MF-7）：设计器草稿落盘路径——autosave 拍
        # 驱动（TimerEvent，doc A §9.12:306 唯一定时器例外不新增机制）、变更即
        # 写、原子 temp+rename。随 artifacts_dir 注入隔离（测试落临时目录不染
        # 仓库）；运行时副产物不入版本库（artifacts/audit.jsonl 同口径）。
        self.draft_path = os.path.join(self.artifacts_dir, "drafts", "designer.json")
        # 任务 19（P2-20 面板布局，doc D H22:311）：设计器面板布局持久化路径——
        # POST /api/layout 落盘（原子 temp+rename，_autosave_draft_tick 先例）；
        # GET /api/layout 读取（UI 载入链第一环：服务端 → localStorage → 缺省）。
        # 随 artifacts_dir 注入隔离（测试落临时目录不染仓库）；运行时副产物
        # 不入版本库（drafts/audit.jsonl 同口径，git clean -fd 清理）。
        self.layout_path = os.path.join(self.artifacts_dir, "layout.json")
        # 任务 17 缺口 3（③ F1-F3/② VU-14/15/16）：formulas.* 采样门控——缺口 13 debug-views 开关（默认关态零开销）
        self.fn_trace_enabled = False
        self._mount(self.dsl, self.clock, self.advance_step)

        self.paused = False
        self.interval = max(0.02, float(interval))
        self._cursor = 0
        self._counter = 0
        self._switch_seq = 0
        self.refactors: list[dict] = []
        self.latest_error = ""
        self.last_backtest: dict = {}
        self.last_tests: dict = {}
        self.last_persist: dict = {}
        # 任务 7（P1-7）：最近一次 /api/designer/generate 产物摘要（status_view
        # 生成哈希项唯一数据源；record_generate 为唯一写点——只存摘要不存全文）。
        self.last_generate: dict = {}
        # 任务 13（P1-13 草稿持久化 MF-7）：autosave 拍观察基线——pump 泵帧后
        # 比对 beats.autosave 增量（_autosave_draft_tick）；_draft_last_payload＝
        # 上次落盘本质载荷，「仅变更时写」的比对基准；draft_error＝最近一次
        # 草稿写盘失败原因（保险层不阻塞泵帧，可观察不抛出）。
        self._draft_last_beat = 0
        self._draft_last_payload: dict | None = None
        self.draft_error = ""
        # 任务 13（MF-7 断开兜底）：客户端活跃戳——/api 入口刷新
        # （WorkbenchHandler._api→note_client_seen）；worker 暂停分支比对
        # DRAFT_RESUME_GRACE 判「已断开」。
        self._client_seen_at = time.time()
        self._jobs: dict[str, threading.Thread] = {}
        self._procs: dict[str, subprocess.Popen] = {}
        # S23：双进程物理分区（E2，未启动时为 None）
        self.xproc: DualProcessSystem | None = None

    def _mount(self, dsl, clock, advance_step) -> None:
        """按给定图 DSL 重新装配总线/存储/追踪/引擎/定时（切换与设计应用共用）。"""
        self.dsl = copy.deepcopy(dsl)
        self.clock = clock if clock is not None else LiveClock()
        self.advance_step = advance_step
        self.trace = TraceRecorder()
        # 任务 17 缺口 12（③ N4）：热点路径分配计数环形缓冲——随重挂清零，与 trace 同生命周期
        self.hot_allocs: deque = deque(maxlen=200)
        # 任务 17 缺口 3（③ F1-F3/② VU-14/15/16）：formulas.* 调用采样器——随重挂清零（门控标志 fn_trace_enabled 不随重挂变）
        self.fn_sampler = _FnSampler()
        # 任务 18 单元 1（③ U2/U3/U4、① S2/S21）：槽变更追踪通道——每体每槽最近 10 次变更
        # 环形记录（旧/新摘要＋来源 fn＋事件 kind＋原语归因）；_slot_prev 为上一帧六槽视图基线
        self.slotlog: dict[str, dict[str, deque]] = {}
        self._slot_prev: dict[str, dict] = {}
        # 事件记录为原位更新（delivered→processed 同 id 改写，trace.events 水位不增）——
        # 归因只能按「首见 id」集合，不按位置切片；上限防泄漏，超限清空（保守退化一次）
        self._slot_ev_seen: set[str] = set()
        self.expand_pref = False
        self.compiled = compile_graph(
            self.dsl, expand=self.expand_pref, eliminate_pure=True
        )
        self.lint_cache = None
        # S23：健康台账按装配重建（重挂即状态重置，R8）；守卫只包叶子统一体
        self.ledger = HealthLedger()
        bodies = list(self.compiled.bodies)
        # 任务 4（P0-6 生命周期，4.5/12.7 前置）：用户图体与装配基础设施体
        # id 撞名防御——编译体携带 registry/gate/audit id 时让位装配体
        # （引擎 body_table 唯一性；正式规范化属任务 12.7，此处保守让位）。
        bodies = [body for body in bodies if body.id not in LIFECYCLE_INFRA_IDS]
        if self.faults:
            bodies = [guard_body(body, self.faults, self.ledger) for body in bodies]
        self.bus = self.bus_class()
        for spec in self.compiled.streams:
            self.bus.add_stream(spec)

        self.store = StateStore()
        self.timer_client = TimerClient()
        control = TimerControlBody(self.timer_client)
        self.control_body = control
        # 任务 6（R1 单一数据通道，6.9②）：装配侧基础设施体——遥测聚合（sys.monitor）
        # 与回放归档（replay），均订阅内部指标流 sys.metrics，不参与守卫包装。
        # control_events 计数跨重挂累计：新聚合体承接旧体计数槽（原 System 侧
        # 过渡字段的既有行为，Task 2 2.6 迁移核销后由 sys.monitor 独立持有）。
        _prev_monitor = getattr(self, "monitor_body", None)
        self.monitor_body = MonitorBody(
            METRICS_STREAM,
            internal_streams=INTERNAL_STREAMS,
        )
        if _prev_monitor is not None:
            self.monitor_body.state["control_events"] = int(
                _prev_monitor.state.get("control_events", 0) or 0
            )
        self.replay_body = ReplayBody(
            METRICS_STREAM,
            max_days=REPLAY_MAX_DAYS,
            internal_streams=INTERNAL_STREAMS,
        )
        # 任务 4（P0-6 生命周期）：内部生命周期流 sys.lifecycle——仅注册总线，
        # 不进 compile_graph 产物（编译口径/设计器视图/linter 零感知）。请求/
        # 结果 kind 全集 config.graph.LIFECYCLE_KINDS；HTTP 线程经
        # lifecycle_action 持锁同步排空（与 pump 同持 self.lock，正常泵帧期间
        # 队列恒空——pump 安全，engine.iterate 不见生命周期事件）。
        self.bus.add_stream(StreamSpec(
            LIFECYCLE_STREAM,
            schema=set(LIFECYCLE_KINDS),
            key="id",
            buffer=BUFFER_BOUNDED,
            semantics=SEM_SNAPSHOT,
            capacity=512,
        ))
        # 任务 12（P1-12＋12.7 平台九体）：平台生成流 sys.artifacts——仅注册
        # 总线，不进 compile_graph 产物（sys.lifecycle 同口径）；生成器体
        # （装配实例 id=generator）产出 artifact.generated/artifact.error。
        # 生成控制流 ctl 由 TimerControlBody 订阅契约保障必已注册（demo/
        # business/real 图均声明；TimerControlBody 先例），不在此重复注册。
        self.bus.add_stream(StreamSpec(
            GENERATOR_STREAM,
            schema={ARTIFACT_KIND, ARTIFACT_ERROR_KIND},
            key="target",
            buffer=BUFFER_BOUNDED,
            semantics=SEM_SNAPSHOT,
            capacity=256,
        ))
        # 任务 3（v3-7 P3/H33 协作）：内部协作流 sys.collab——任务/变更集/
        # 锁定/批注唯一请求通道（kind 全集 COLLAB_KINDS）。仅注册总线，不进
        # compile_graph 产物（sys.lifecycle 同口径）；协作体产出 collab.changed
        # 由 _drain_collab 直投 sys.lifecycle（审计留痕），不回投本流。
        self.bus.add_stream(StreamSpec(
            COLLAB_STREAM,
            schema=set(COLLAB_KINDS),
            key="id",
            buffer=BUFFER_BOUNDED,
            semantics=SEM_SNAPSHOT,
            capacity=256,
        ))
        # 任务 4（4.4）：定义库三装配体——registry（definitions/ 唯一写者体）、
        # gate（发布四门禁体）、audit（audit.jsonl 唯一写者体）。构造零 I/O、
        # 初始状态恒零（快照确定性，tests/test_m6.py 恢复逐字节一致）。
        self.definition_store = DefinitionStore(
            root=self.definitions_root,
            artifacts_dir=self.artifacts_dir,
        )
        self.registry_body = RegistryBody(self.definition_store)
        self.gate_body = GateBody(self.definition_store)
        self.audit_body = AuditBody(self.audit_path)
        # 任务 10（P1-10 测试面板）：测试器体（doc C §5.3:211-216；bodies/
        # tester.py）。装配实例绑定定义库（只读跑八层套件：run_test_suites），
        # 产出 test.result 由 registry 体承接写回（10.2 两段式）；构造零 I/O、
        # 初始状态恒零（快照确定性同三装配体先例）。
        self.tester_body = TesterBody(self.definition_store)
        # 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体（doc C §9:347
        # 视图角色，订阅注册表事件）——纯事件镜像零 I/O 构造（bodies/
        # definition_browser.py）；初始状态恒零（快照确定性同先例）。
        self.definition_browser_body = DefinitionBrowserBody()
        # 任务 12（P1-12 AI 面板＋12.7 平台九体）：生成器体（doc C §9:343；
        # id=generator——spec §3 九体表；bodies/generator.py）。装配实例订阅
        # ctl 产出 sys.artifacts（流契约上方注册）；kind 过滤仅响应
        # generate.request/definition.changed（ctl 上 ctrl.* 定时命令不触发）。
        # 定义驱动的生成另有 lifecycle generate 动作（DefinitionStore.
        # generate_artifacts）——两路并存不冲突；构造零 I/O、状态恒零起步。
        self.generator_body = GeneratorBody(body_id="generator")
        # 任务 12（P1-12 AI 面板）：AI 工具网关体（doc C §9:348 十一工具
        # 白名单；bodies/ai_gateway.py）。装配实例绑定定义库（白名单工具只读
        # 侧），订阅 sys.lifecycle 仅计数（排空链第六体，_drain_lifecycle）；
        # 写路径唯一——采纳走既有 PATCH /api/definitions/{id}
        # （operator=ai_gateway），网关自身零写（五禁 ②③）。
        self.ai_gateway_body = AiGatewayBody(self.definition_store)
        # 任务 3（v3-7 P3/H33 协作）：协作体（bodies/collab.py 网关面）——
        # 任务/变更集/锁定/批注唯一状态源，订阅 sys.collab 产出
        # collab.changed（_drain_collab 直投 sys.lifecycle，审计每操作一行）。
        # 构造零 I/O、初始体态恒零（快照确定性同先例）；不入
        # _lifecycle_body_ids（快照体集合走 PLATFORM_MOUNT_BODY_IDS 排除口径
        # ——engine 驱动非 lifecycle 排空链，generator 先例）。
        self.collab_body = CollaborationBody()
        # 任务 4（4.4）：生命周期装配体 id 集——快照统一体集合口径过滤用
        # （persist/restore 对账，见 persist_snapshots/restore_snapshots）。
        # 任务 10 增补测试器体（registry→tester→gate→audit 生命周期链）；
        # 任务 11 增补定义浏览器体（audit 后位视图链尾——11.1 /api/graph 含
        # definition_browser，checklist 11.1）；任务 12 增补 AI 工具网关体
        # （lifecycle 排空链第六体——状态含墙钟 last_at，快照分片空投递
        # ＋集合口径双保险同 MonitorBody 先例）。
        self._lifecycle_body_ids = frozenset(
            body.id
            for body in (
                self.registry_body, self.tester_body,
                self.gate_body, self.audit_body,
                self.definition_browser_body,
                self.ai_gateway_body,
            )
        )
        # 任务 5（P0-1 平台即统一体）：设计器六体驻留装配——设计器自身也长在
        # 统一体树上（bodies/designer.py：input_source/designer/validator/
        # compiler/renderer/problem_view，doc A §3 六体契约逐字）。单一内部流
        # sys.designer.bus（Cmd 请求与 Evt 产物共流，sys.lifecycle 先例；kind
        # 全集 config.graph.DESIGNER_KINDS）；timer.ticks 为引擎标准定时流
        # （designer 双定时节拍 autosave 30s/autovalidate 2s 经唯一堆注册——
        # register_timers 读 body_table，六体在 mounted 内），DSL 未声明时兜底
        # 注册（engine._compile 校验订阅流必须注册）。UI 编辑经 designer_event
        # 持锁 _designer_drain 同步排空（与 _drain_lifecycle 同机制）：正常泵帧
        # 期间队列恒空，engine.iterate 不见设计器事件（pump 安全）。草稿随重挂
        # 承接（_designer_states 深拷贝回填——切图/应用设计不丢设计器草稿）。
        self.bus.add_stream(StreamSpec(
            DESIGNER_BUS_STREAM,
            schema=set(DESIGNER_KINDS),
            key="id",
            buffer=BUFFER_BOUNDED,
            semantics=SEM_SNAPSHOT,
            capacity=512,
        ))
        try:
            self.bus.add_stream(StreamSpec(
                TIMER_TICKS_STREAM,
                schema={"timer.tick"},
                key="subject",
                buffer=BUFFER_BOUNDED,
                semantics=SEM_SNAPSHOT,
                capacity=64,
            ))
        except ValueError:
            pass  # DSL 已声明 timer.ticks（demo/business 图）——不重复注册
        # 草稿随重挂承接：上一装配六体的活状态深拷贝回填（切图/应用设计
        # 不丢设计器草稿；drain 重绑 body.state，故承接读体表而非缓存快照）。
        # 注意先存旧列表再重建——self._designer_bodies 随重挂整表重建。
        prev_designer_bodies = getattr(self, "_designer_bodies", None)
        self._designer_bodies = [
            InputSourceBody(),
            DesignerBody(),
            ValidatorBody(),
            CompilerBody(),
            RendererBody(),
            ProblemViewBody(),
            # 任务 9（P9/H25 doc A §4:172-175）：设计面四视图体——problem_view
            # 后连排（drain 定序表扩展仅追加行；§4 树六枚视图类统一体凑齐）。
            TimerViewBody(),
            SnapshotDiffViewBody(),
            RefactorLogViewBody(),
            ConsoleViewBody(),
        ]
        for body in self._designer_bodies:
            body.dsl_type = body.id
            body.dsl_role = DESIGNER_ROLES[body.id]
        if prev_designer_bodies:
            prev_states = {body.id: body.state for body in prev_designer_bodies}
            for body in self._designer_bodies:
                prev = prev_states.get(body.id)
                if isinstance(prev, dict):
                    body.state = copy.deepcopy(prev)
        self._designer_body_ids = frozenset(body.id for body in self._designer_bodies)
        # 任务 4（4.4）：MonitorBody/ReplayBody 构造时已注入 INTERNAL_STREAMS——
        # 引擎级指标载荷/回放帧剔除内部平台流水位行/流增量（sys.lifecycle 同
        # sys.metrics 口径；golden 基线 watermarks 行数/流名单与
        # backtest.events 名单不漂移，tests/test_telemetry_golden.py）。
        mounted = bodies + [
            control,
            self.monitor_body,
            self.replay_body,
            self.registry_body,
            self.tester_body,  # 任务 10（P1-10 测试面板）：registry 后位（链序）
            self.gate_body,
            self.audit_body,
            # 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体——audit 后位
            # （视图链尾：definition.changed 镜像→index.updated；checklist 11.1
            # /api/graph bodies 含 definition_browser；不进甲板卡片）。
            self.definition_browser_body,
            # 任务 12（P1-12＋12.7 平台九体）：生成器体＋AI 工具网关体——
            # definition_browser 后位（九体齐装：/api/graph 含 generator/
            # ai_gateway，12.7 ②；不进甲板卡片）。
            self.generator_body,
            self.ai_gateway_body,
            # 任务 3（v3-7 P3/H33 协作）：协作体——engine 驱动（sys.collab
            # 提交由 HTTP 线程经 collab_action 持锁排空），九体表不动、不进
            # 甲板卡片；快照体集合走 PLATFORM_MOUNT_BODY_IDS 排除口径。
            self.collab_body,
        ] + self._designer_bodies
        # 6.9②：metrics_stream 按「装配体是否订阅 sys.metrics」计算——MonitorBody/
        # ReplayBody 恒订阅，System 装配恒得 "sys.metrics"；裸引擎装配（未挂聚合体）
        # 为 None，引擎发布被唯一抑制点拦下（tests/test_metrics_stream_absent.py A/B）。
        metrics_stream = (
            METRICS_STREAM
            if any(METRICS_STREAM in body.subscribe for body in mounted)
            else None
        )
        self.engine = Engine(
            mounted,
            self.bus,
            self.store,
            trace_sink=self.trace,
            clock=self.clock,
            metrics_stream=metrics_stream,
        )
        # 任务 6（6.3#8）：装配体表 = 编译期体 ∪ 守卫包装体 ∪ 基础设施体——
        # 端点/视图统一数据源（等价引擎运行体表，读取不经引擎内部）。
        self._assembly_bodies = mounted
        # 任务 6（6.3#3/#6/#7）：业务体指标旁路装配（fn 包装直推，体零改动）。
        self._wire_business_metrics()
        self.timer = self.engine.timer
        self.timer_client.bind(self.timer)
        # 任务 17 缺口 5：登记统一体 fn 帧（engine.body_table 含守卫包装体；复合子体递归）
        self.fn_sampler.bind_bodies(self.engine.body_table.values())
        span = float(CLOCK_SPAN)
        if isinstance(self.clock, BacktestClock):
            span = max(span, 12.0 * 400.0)
        self._clock_span = span
        self.register_timers()

    # ---- 任务 6（R1 单一数据通道）：通道化读取 ----
    @property
    def replay_days(self) -> list[dict]:
        """回放日归档：由 replay 体持有（原 System.replay_days 迁至通道）。"""
        body = getattr(self, "replay_body", None)
        if body is None:
            return []
        days = body.state.get("days") or []
        return list(days)

    def _engine_metrics(self) -> dict:
        """最近一次引擎级 MetricEvent 载荷（MonitorBody 聚合槽；未发布为空）。"""
        body = getattr(self, "monitor_body", None)
        if body is None:
            return {}
        return body.state.get("engine") or {}

    def _wire_business_metrics(self) -> None:
        """任务 6（6.3#3/#6/#7）：业务体指标旁路装配——fn 包装直推内部指标流。

        路由法（_route_output）要求体 out-kind 命中 produce 流，工厂级 produce
        扩展又被 M7 门测冻结（test_m7 钉死 data.market_source.produce）且 DSL 声明
        受 test_m8 out_kinds 钉死；故装配侧包 fn：行情源每轮发 SourceProgressEvent
        （index/date/exhausted 进度）与 SourceSummaryEvent（stats+meta 四字段摘要），
        绩效体每轮发绩效摘要 MetricEvent。kind=Mtr 与引擎级指标同流，source/metric
        字段区分；bus.push 直推不经路由、不入 trace。包装在守卫之外层：守卫抑制帧
        仍发进度（与原 _archive_replay 读 state 的帧语义一致）。
        """
        for body in self._assembly_bodies:
            if body.id == "data.market_source":
                _wire_source_metrics(self.bus, body, METRICS_STREAM)
            elif body.id == "metrics.performance":
                _wire_perf_metrics(self.bus, body, METRICS_STREAM)

    def switch_dsl(self, name: str, params: dict | None = None) -> dict:
        """运行时切换工作图：business / demo / real / csv，并重建引擎（只换装配）。"""
        params = dict(params or {})
        name = str(name or "").lower()
        if name == "demo":
            dsl = copy.deepcopy(DEMO_DSL)
            clock, advance = LiveClock(), None
        elif name == "business":
            dsl = copy.deepcopy(BUSINESS_DSL)
            clock, advance = LiveClock(), None
        elif name in ("real", "tdx", "csv"):
            csv_path = params.get("csv_path") or None
            if name == "csv" and not csv_path:
                raise ValueError("csv 模式需要 csv_path")
            dsl = build_real_dsl(
                tdx_dir=params.get("tdx_dir"),
                symbols=params.get("symbols"),
                start=params.get("start"),
                end=params.get("end"),
                fast=int(params.get("fast", 5)),
                slow=int(params.get("slow", 20)),
                min_spread=float(params.get("min_spread", 0.0)),
                notional=float(params.get("notional", 1000000.0)),
                cash=float(params.get("cash", 1000000.0)),
                csv_path=csv_path,
                day_interval=float(params.get("day_interval", REAL_DAY_INTERVAL)),
            )
            clock, advance = BacktestClock(0.0), 1.2
        else:
            raise ValueError("未知工作图: %r" % (name,))
        with self.lock:
            self.seed = int(params.get("seed", self.seed))
            self._mount(dsl, clock, advance)
            self.dsl_name = name
            self.paused = False
        return {"ok": True, "name": name, "bodies": len(self.compiled.bodies)}

    def apply_design(self, dsl: dict) -> dict:
        """设计视图应用：先编译校验，再整体重建引擎；失败不破坏当前运行。"""
        if not isinstance(dsl, dict) or not dsl.get("bodies"):
            raise ValueError("DSL 必须是包含 bodies 的 JSON 对象")
        try:
            compile_graph(copy.deepcopy(dsl), expand=False, eliminate_pure=True)
        except Exception as exc:
            raise ValueError("图编译失败: %s" % exc) from None
        with self.lock:
            self._mount(dsl, LiveClock(), None)
            self.dsl_name = "custom"
            self.paused = False
        return {"ok": True, "name": "custom", "bodies": len(self.compiled.bodies)}

    def start_backtest(self, params: dict | None = None) -> dict:
        """后台运行真实数据回测（独立子进程，避免回测计算阻塞工作台响应）。"""
        params = dict(params or {})
        proc = self._procs.get("backtest")
        if proc is not None and proc.poll() is None:
            return {"ok": True, "running": True, "status": self.last_backtest}
        save_path = params.get("save_path") or os.path.join(
            ROOT, "artifacts", "real_backtest.json"
        )
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        cmd = [
            sys.executable,
            "-m",
            "backtest.cli",
            "--start", str(params.get("start") or DEFAULT_START),
            "--end", str(params.get("end") or DEFAULT_END),
            "--fast", str(int(params.get("fast", 5))),
            "--slow", str(int(params.get("slow", 20))),
            "--notional", str(float(params.get("notional", 1000000.0))),
            "--cash", str(float(params.get("cash", 1000000.0))),
            "--save", save_path,
        ]
        if params.get("tdx_dir"):
            cmd += ["--tdx-dir", str(params["tdx_dir"])]
        if params.get("symbols"):
            cmd += ["--symbols", ",".join(str(item) for item in params["symbols"])]
        self.last_backtest = {"status": "running", "started": time.time(), "params": params}

        def target():
            try:
                out, err = proc.communicate(timeout=900)
                if proc.returncode != 0:
                    tail = (err or out or "").strip().splitlines()[-8:]
                    self.last_backtest = {
                        "status": "error",
                        "finished": time.time(),
                        "error": " / ".join(tail) or ("returncode=%s" % proc.returncode),
                    }
                    return
                with open(save_path, "r", encoding="utf-8") as handle:
                    result = json.load(handle)
                self.last_backtest = {
                    "status": "ok",
                    "finished": time.time(),
                    "summary": {
                        "data_source": result.get("data_source"),
                        "strategy": result.get("strategy"),
                        "metrics": result.get("metrics"),
                        "positions": result.get("positions"),
                        "fills": result.get("fills"),
                        "bars": result.get("bars"),
                        "iterations": result.get("iterations"),
                        "frames_per_day": result.get("frames_per_day"),
                        "trading_days": result.get("trading_days"),
                        "digest": result.get("digest"),
                        "equity_curve": result.get("equity_curve"),
                        "equity_dates": result.get("equity_dates"),
                        "path": save_path,
                    },
                }
            except Exception as exc:  # 数据缺失/子进程异常直接回传原因
                self.last_backtest = {
                    "status": "error",
                    "finished": time.time(),
                    "error": "%s: %s" % (type(exc).__name__, exc),
                }

        proc = subprocess.Popen(
            cmd,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self._procs["backtest"] = proc
        thread = threading.Thread(target=target, name="real-backtest-watch", daemon=True)
        self._jobs["backtest"] = thread
        thread.start()
        return {"ok": True, "running": True}

    def start_tests(self, params: dict | None = None) -> dict:
        """后台运行 unittest 套件并把结果回传给界面。"""
        params = dict(params or {})
        job = self._jobs.get("tests")
        if job is not None and job.is_alive():
            return {"ok": True, "running": True, "status": self.last_tests}
        module = params.get("module")
        cmd = [sys.executable, "-m", "unittest"]
        if module:
            cmd.append(str(module))
        else:
            cmd += ["discover", "-s", "tests", "-p", "test_*.py"]
        self.last_tests = {"status": "running", "started": time.time(), "cmd": cmd}

        def target():
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=900,
                )
                tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-24:]
                ok = proc.returncode == 0
                summary = ""
                for line in reversed(tail):
                    if line.startswith("Ran ") or line.startswith("OK") or line.startswith("FAILED"):
                        summary = line.strip()
                        break
                self.last_tests = {
                    "status": "ok" if ok else "failed",
                    "finished": time.time(),
                    "returncode": proc.returncode,
                    "summary": summary,
                    "tail": tail,
                }
            except Exception as exc:
                self.last_tests = {
                    "status": "error",
                    "finished": time.time(),
                    "summary": "%s: %s" % (type(exc).__name__, exc),
                    "tail": [],
                }

        thread = threading.Thread(target=target, name="unittest-run", daemon=True)
        self._jobs["tests"] = thread
        thread.start()
        return {"ok": True, "running": True}

    def probe_data(self) -> dict:
        """探测本地行情来源可用性（通达信目录 / 文件 / pyarrow）。"""
        info: dict = {
            "tdx_dir": default_tdx_dir(),
            "tdx_ok": False,
            "symbols": list(DEFAULT_SYMBOLS),
            "start": DEFAULT_START,
            "end": DEFAULT_END,
            "parquet": False,
            "csv_path": "",
            "error": "",
        }
        try:
            import pyarrow  # noqa: F401

            info["parquet"] = True
        except Exception:
            info["parquet"] = False
        try:
            from market.tdx import load_tdx_bars

            probe = load_tdx_bars(
                info["tdx_dir"], info["symbols"][:2], info["start"], info["end"]
            )
            info["tdx_ok"] = not probe["meta"]["missing"]
            info["probe"] = {
                "start": probe["meta"]["start"],
                "end": probe["meta"]["end"],
                "days": probe["meta"]["days"],
                "bars": probe["meta"]["bars"],
            }
        except Exception as exc:
            info["error"] = "%s: %s" % (type(exc).__name__, exc)
        return info

    def register_timers(self) -> int:
        """把统一体声明的定时与心跳节拍注册到唯一堆（与回测共用同一实现）。"""
        return register_system_timers(
            self.timer_client,
            self.engine.body_table.values(),
            self.clock,
            clock_span=float(getattr(self, "_clock_span", CLOCK_SPAN)),
        )

    @property
    def time_source(self) -> str:
        """时间源标签：回测=事件时间，实盘=墙钟。"""
        return "背测(事件时间)" if isinstance(self.clock, BacktestClock) else "实盘(墙钟)"

    def set_interval(self, value) -> float:
        """更新推进间隔，最小 20 毫秒。"""
        self.interval = max(0.02, float(value))
        return self.interval

    def inject(self, subject=None, n=None) -> bool:
        """向 demo.in 注入一条行情事件；业务图没有该流时静默跳过。"""
        with self.lock:
            if "demo.in" not in self.bus.streams():
                return False
            if subject is None:
                subject = SUBJECTS[self._cursor % len(SUBJECTS)]
                self._cursor += 1
            if n is None:
                n = self._counter
            self._counter += 1
            event = new_event(
                "Evt",
                "demo.in",
                subject,
                {"n": int(n), "subject": subject},
                {"source": "workbench"},
                ts=time.time(),
            )
            return self.engine.submit("demo.in", event)

    def submit_event(self, stream, kind, subject="", payload=None, meta=None,
                     cat="Evt") -> dict:
        """通用事件注入：向已声明流提交一条事件（界面/脚本驱动统一体的统一通道）。

        界面统一体（view）的 view.layout/view.deck/view.reset 命令即由此入总线；
        未声明流报错（禁止隐式开流）。
        """
        with self.lock:
            if stream not in self.bus.streams():
                raise KeyError("流未注册: %s" % stream)
            event = new_event(
                str(cat),
                str(kind),
                str(subject),
                dict(payload or {}),
                dict(meta or {}),
                ts=time.time(),
            )
            accepted = self.engine.submit(str(stream), event)
            return {
                "ok": bool(accepted),
                "stream": str(stream),
                "kind": str(kind),
                "event_id": event.id,
                "seq": int(event.seq),
            }

    def post_control_event(self, target, action, payload=None,
                           expected_version=None) -> dict:
        """M11（v3-6 P0-3）：构造 ControlEvent 投给 sys.control 流。

        事件信封（v3-6 §1.4）：cat=Ctrl、kind=sys.control、subject=<target>、
        payload={target, action, payload, expectedVersion}、meta={module:
        control, source: workbench}。动作合法集 enable/disable/hot_update；
        非法动作 ValueError（调用方按 400 惯例降级）。sys.control 未声明时
        懒注册（Latest 缓冲 + Command 语义 + 容量 64）——默认 DSL 未声明该流
        也能投递：引擎 _deliver 用 subscription_table.get(stream, []) 取订阅
        者，无订阅者时事件被排空，不报错。计数（Task 2 2.6 延期项核销）：经
        MonitorBody.record_control 持锁同步记入 sys.monitor 状态槽——控制
        事件在引擎外产生，不经 sys.metrics 通道，故不随 _apply 记账。
        """
        action = str(action or "")
        if action not in CONTROL_ACTIONS:
            raise ValueError(
                "未知 Control 动作 %r（可用: %s）"
                % (action, ", ".join(CONTROL_ACTIONS))
            )
        with self.lock:
            # 任务 6（偏差#5）：懒注册改容错式——bus.streams() 属引擎内部读取，
            # try/except ValueError（流已存在）等价且免读；首投注册、后续幂等。
            try:
                self.bus.add_stream(
                    StreamSpec(
                        CONTROL_STREAM,
                        schema=frozenset({CONTROL_KIND}),
                        buffer=BUFFER_LATEST,
                        semantics=SEM_COMMAND,
                        capacity=64,
                    )
                )
            except ValueError:
                pass
            event = new_event(
                "Ctrl",
                CONTROL_KIND,
                str(target or ""),
                {
                    "target": str(target or ""),
                    "action": action,
                    "payload": dict(payload or {}),
                    "expectedVersion": expected_version,
                },
                {"module": "control", "source": "workbench"},
                ts=time.time(),
            )
            self.engine.submit(CONTROL_STREAM, event)
            control_events = self.monitor_body.record_control()
            return {
                "ok": True,
                "control_events": int(control_events),
                "stream": CONTROL_STREAM,
                "kind": CONTROL_KIND,
                "event_id": event.id,
                "seq": int(event.seq),
                "target": str(target or ""),
                "action": action,
            }

    # ---- 任务 4（P0-6 生命周期）：定义库生命周期（sys.lifecycle 通道） ----

    def lifecycle_action(self, kind, payload, operator="workbench") -> dict:
        """生命周期请求唯一入口（任务 4.5）：kind＋payload → Cmd 事件 → 同步排空 → 应答。

        与 post_control_event 同构：持 self.lock 构造 Cmd 事件投 sys.lifecycle
        （写路径唯一通道，禁旁路——HTTP 层不直通 DefinitionStore 写方法，
        definitions/ 唯一写者为 RegistryBody/GateBody），随后
        _drain_lifecycle 同步排空（registry/gate/audit 三装配体批处理＋
        结果事件回投），应答从结果事件提取（_lifecycle_response）。
        与 pump 同持 self.lock：正常泵帧期间队列恒空，engine.iterate 永不
        见生命周期事件（pump 安全，tests/test_m6.py 恢复逐字节一致）。
        未知 kind ValueError（HTTP 层 400）。
        """
        kind = str(kind or "")
        if kind not in LIFECYCLE_ACTIONS:
            raise ValueError(
                "未知生命周期动作 %r（可用: %s）"
                % (kind, ", ".join(LIFECYCLE_ACTIONS))
            )
        payload = dict(payload or {})
        with self.lock:
            request = new_event(
                "Cmd",
                kind,
                str(payload.get("id") or ""),
                payload,
                {"source": "workbench", "operator": str(operator or "workbench")},
                ts=time.time(),
            )
            self.engine.submit(LIFECYCLE_STREAM, request)
            results = self._drain_lifecycle()
            return self._lifecycle_response(request, results)

    def ai_tool(self, name, payload=None, operator="ai_gateway") -> dict:
        """AI 工具唯一入口（任务 12.1：白名单十一工具，doc C §7.1:267-278）。

        与 lifecycle_action 同构持 self.lock——网关体调用计数（tool_calls/
        proposals/last_tool/last_at）与泵帧互斥；工具实现全部只读或提案
        （五禁②③④：不写生成物、不写定义库、不绕校验发布），写路径唯一：
        提案采纳由人经 PATCH /api/definitions/{id}（RegistryBody.
        update_definition，operator=ai_gateway 审计留痕）。白名单外工具名
        UnknownAiToolError（HTTP 层 404，五禁①——无第 12 工具）；payload
        非 None/JSON 对象 ValueError（HTTP 层 400）。
        """
        body = getattr(self, "ai_gateway_body", None)
        if body is None:
            raise RuntimeError("AI 工具网关未装配（ai_gateway_body 缺失）")
        name = str(name or "")
        if payload is not None and not isinstance(payload, dict):
            raise ValueError("AI 工具 payload 必须是 JSON 对象或 null")
        with self.lock:
            return body.call_tool(name, dict(payload or {}), operator=operator)

    def _drain_lifecycle(self) -> list:
        """同步排空 sys.lifecycle：registry→tester→gate→audit→浏览器批处理＋结果事件回投。

        每轮 queue.drain() 取批，按装配顺序调体 fn（engine._deliver 同契约：
        fn(state, events) → (new_state, out_events)；out.kind 必须命中流
        schema——_route_output 同口径检查），产出事件回投队列进入下一轮；
        轮空即收，超过 LIFECYCLE_MAX_ROUNDS 轮抛 RuntimeError（防御级联失控）。
        返回本次排空产出的结果事件（definition.changed/gate.result，供
        _lifecycle_response 提取应答）。任务 11 增补定义浏览器体于链尾：
        definition.changed → 镜像 → index.updated（audit 后位；12.7⑤ 链）。
        任务 12（P1-12）增补 AI 工具网关体于链尾（第六体：仅计数承接
        sys.lifecycle 事件——received 槽；零产出，不影响请求-结果关联）。
        """
        queue = self.bus.stream(LIFECYCLE_STREAM)
        schema = queue.spec.schema
        results = []
        for _ in range(LIFECYCLE_MAX_ROUNDS):
            batch = queue.drain()
            if not batch:
                return results
            for body in (
                self.registry_body, self.tester_body,
                self.gate_body, self.audit_body,
                self.definition_browser_body,
                self.ai_gateway_body,
            ):
                new_state, out_events = body.fn(body.state, batch)
                body.state = new_state
                for out in out_events:
                    if out.kind not in schema:
                        raise ValueError(
                            "生命周期产出事件 kind %r 不在 %s schema（路由契约）"
                            % (out.kind, LIFECYCLE_STREAM)
                        )
                    self.engine.submit(LIFECYCLE_STREAM, out)
                    if out.kind in ("definition.changed", "gate.result"):
                        results.append(out)
        if queue.drain():
            raise RuntimeError(
                "生命周期排空超过 %d 轮（级联失控防护）" % LIFECYCLE_MAX_ROUNDS
            )
        return results

    def _lifecycle_response(self, request, results) -> dict:
        """结果事件 → 应答体：请求-结果经 meta.request 关联（任务 4.5）。"""
        event = None
        for out in results:
            if str((out.meta or {}).get("request") or "") == request.id:
                event = out
                break
        if event is None:
            raise RuntimeError(
                "生命周期请求 %r 无结果事件（排空异常）" % (request.kind,)
            )
        payload = dict(event.payload or {})
        payload["ok"] = bool(payload.get("ok"))
        payload["kind"] = event.kind      # definition.changed / gate.result
        payload["request"] = request.kind  # 原请求 kind
        payload["event_id"] = event.id
        return payload

    def safefix_http(self, def_id, payload, operator="workbench") -> tuple:
        """v3-7 任务 4（P4/H32）一键安全修复唯一写入口（判据 2/3）。

        POST /api/definitions/{id}/safefix {codes[], preview, expectedVersion}：

        - preview＝True：纯算修复 diff（before/after 定义摘要＋改动顶层键），
          **零落盘零审计、rev 不动、expectedVersion 不消耗**（判据 2）；
        - preview＝False（apply）：经 definition_http("patch_definition")
          PATCH 管线——schema 校验＋编辑锁守卫＋expectedVersion 乐观锁＋
          definition.changed 审计＋索引刷新，**无直写 store**；成功后即时
          重扫 remaining（判据 1 闭合证据面）；
        - 白名单外（语义类 L*/E-PORT*/DS-COMPILE-01 及未知码）一律 400
          「无安全修复」（判据 3——语义类问题一律不出修复按钮）。
        """
        payload = dict(payload or {})
        codes = payload.get("codes")
        if (
            not isinstance(codes, list)
            or not codes
            or not all(isinstance(code, str) and code for code in codes)
        ):
            return (
                400,
                {"ok": False, "error_kind": "validation",
                 "error": "codes 必须是非空字符串列表"},
            )
        unknown = [code for code in codes if code not in SAFE_FIXES]
        if unknown:
            return (
                400,
                {
                    "ok": False,
                    "error_kind": "no_safe_fix",
                    "error": "无安全修复：%s（白名单仅纯机械修复：%s；"
                    "语义类问题一律不出修复按钮）"
                    % (", ".join(unknown), ", ".join(sorted(SAFE_FIXES))),
                },
            )
        try:
            record = self.definition_get(def_id)
        except DefinitionNotFound as exc:
            return (
                404,
                {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc),
                 "error_kind": "not_found"},
            )
        definition = record.get("definition") or {}
        hits = scan_safefixes(definition)
        hit_codes = {hit.get("code") for hit in hits}
        applicable = [code for code in codes if code in hit_codes]
        before_digest = definition_digest(definition)
        patch: dict = {}
        applied: list = []
        if applicable:
            result = apply_safefixes(definition, applicable)
            after_definition = result["definition"]
            after_digest = definition_digest(after_definition)
            patch = result["patch"]
            applied = result["applied"]
        else:
            after_digest = before_digest  # 请求码全非命中态：幂等空应答
        diff = {
            "before": before_digest,
            "after": after_digest,
            "changed": sorted(patch.keys()),
        }
        if payload.get("preview"):
            return (
                200,
                {
                    "ok": True,
                    "kind": "safefix",
                    "preview": True,
                    "id": def_id,
                    "diff": diff,
                    "applied": applied,
                    "patch": patch,
                    "hits": hits,
                    "rev": int(record.get("rev") or 0),
                },
            )
        if not applicable:
            return (
                200,
                {
                    "ok": True,
                    "kind": "safefix",
                    "preview": False,
                    "id": def_id,
                    "diff": diff,
                    "applied": [],
                    "remaining": scan_safefixes(definition),
                },
            )
        if payload.get("expectedVersion") is None:
            return (
                400,
                {"ok": False, "error_kind": "validation",
                 "error": "apply 需要 expectedVersion（乐观锁）"},
            )
        status, body = self.definition_http(
            "patch_definition",
            {
                "id": def_id,
                "patch": patch,
                "expectedVersion": payload.get("expectedVersion"),
            },
            operator=operator,
        )
        if status != 200:
            return (status, body)
        fresh = self.definition_get(def_id)
        remaining = scan_safefixes(fresh.get("definition") or {})
        body = dict(body)
        body["safefix"] = {"applied": applied, "remaining": remaining}
        body["diff"] = diff
        return (status, body)

    def definition_http(self, kind, payload, operator="workbench") -> tuple:
        """HTTP 层生命周期应答（状态码映射，任务 4.3/4.5）。

        拒绝按 error_kind 映射（_LIFECYCLE_STATUS：乐观锁冲突/非法跳转/门禁
        409、不存在 404、校验失败 400）；未知 kind 400。
        任务 3（v3-7 P3/H33 协作判据 1）：patch/publish 前置编辑锁检查——
        他人持锁即 409（lock_conflict 审计一行），同持锁人/无锁放行（编辑锁
        与乐观锁两层正交，判据 5 兜底不变）。
        """
        kind = str(kind or "")
        payload = dict(payload or {})
        if kind in ("patch_definition", "publish"):
            lock_status, lock_body = self._collab_edit_guard(
                kind, str(payload.get("id") or ""), str(operator or "workbench")
            )
            if lock_status is not None:
                return (lock_status, lock_body)
        try:
            response = self.lifecycle_action(kind, payload, operator=operator)
        except ValueError as exc:
            return (
                400,
                {
                    "ok": False,
                    "kind": str(kind),
                    "error": str(exc),
                    "error_kind": "validation",
                },
            )
        if response.get("ok"):
            return (200, response)
        status = _LIFECYCLE_STATUS.get(
            str(response.get("error_kind") or "error"), 400
        )
        return (status, response)

    def gate_check(self, def_id) -> dict:
        """v3-7 任务 5（P5/H13）发布门禁 dry-run：四门逐项 pass/block＋原因＋定位。

        doc D:192-194 四门（校验/测试/生成一致性/删除检验）逐门评估现有
        状态（:194「门禁未过：红色阻断，逐项定位」——location＝可操作
        路径，如缺测试 → testResults.passed）：
        ① 校验：schema 全字段＋图 linter 纯函数重校验（validate 管线同源
           ValidatorBody.validate_definition_payload——只读零写，绝不抛出）；
        ② 测试：status==Tested 且 testResults.passed（未 Tested → block＋
           定位 testResults.passed，判据 1 主场景）；
        ③ 生成一致性：锁定产物逐目标重生成 sha256 比对（GateBody 门③只读
           同口径；artifacts 空 → block 定位 artifacts）；
        ④ 删除检验：其余未归档定义只读基线健康（DefinitionStore.
           deletion_baseline——零回归门就绪性；真删真恢复的
           run_deletion_check 是独立运维动作，不在 dry-run 执行）。
        只读零写零审计（dry-run 语义）：publish 既有 GateBody 门禁独立
        成立（双保险——本预检不是放行条件，判据 1）；定义缺失沿 GET
        /{id} 同口径 DefinitionNotFound（HTTP 层 404）。
        """
        record = self.definition_store.get(def_id)  # DefinitionNotFound → 404
        definition = record.get("definition") or {}
        gates = []
        # ---- 门① 校验（schema 全字段＋图 linter——纯函数只读零写） ----
        from bodies.designer import ValidatorBody  # lazy：规避装配环（validate_definition 同口径）
        verdict = ValidatorBody.validate_definition_payload(definition)
        schema_errors = [str(err) for err in (verdict.get("errors") or [])]
        lint = verdict.get("lint") or {}
        lint_errors = [
            issue for issue in (lint.get("issues") or [])
            if str((issue or {}).get("level") or "") == "error"
        ]
        if schema_errors:
            gates.append({
                "gate": "validation", "label": "校验", "passed": False,
                "reason": "schema 全字段校验未过：%s" % schema_errors[0],
                "location": "definition",
            })
        elif lint_errors:
            first = lint_errors[0] or {}
            gates.append({
                "gate": "validation", "label": "校验", "passed": False,
                "reason": "图 linter error %d 项（首项）：%s"
                % (len(lint_errors), str(first.get("message") or first.get("rule") or "")),
                "location": str(first.get("path") or "definition.graph"),
            })
        else:
            gates.append({
                "gate": "validation", "label": "校验", "passed": True,
                "reason": "schema 全字段校验与图 linter 零 error（doc D:192 门①）",
                "location": "",
            })
        # ---- 门② 测试（未 Tested → block＋定位 testResults.passed） ----
        test_results = record.get("testResults") or {}
        if record.get("status") == "Tested" and test_results.get("passed"):
            gates.append({
                "gate": "test", "label": "测试", "passed": True,
                "reason": "测试通过（status=Tested，testResults.passed=true）",
                "location": "testResults.passed",
            })
        else:
            gates.append({
                "gate": "test", "label": "测试", "passed": False,
                "reason": "测试门未过：status=%s（须 Tested 且套件全过）"
                % (record.get("status") or ""),
                "location": "testResults.passed",
            })
        # ---- 门③ 生成一致性（锁定产物重生成 sha256 比对——GateBody 门③只读同口径） ----
        targets = ((record.get("artifacts") or {}).get("targets") or {})
        if not targets:
            gates.append({
                "gate": "generation", "label": "生成一致性", "passed": False,
                "reason": "未生成产物（artifacts 空——须先 generate 锁定产物哈希）",
                "location": "artifacts",
            })
        else:
            from config.generate import generate_artifact  # lazy：生成器纯函数
            graph = definition.get("graph") or {}
            gen_passed = True
            gen_reason = "锁定产物逐目标重生成 sha256 一致（%d 目标）" % len(targets)
            gen_location = ""
            for target, locked in sorted(targets.items()):
                try:
                    artifact = generate_artifact(graph, str(target))
                except (ValueError, KeyError) as exc:
                    gen_passed = False
                    gen_reason = "目标 %s 重生成失败（定义漂移或缺目标）：%s" % (target, exc)
                    gen_location = "artifacts.targets.%s" % target
                    break
                if str(artifact.get("sha256") or "") != str((locked or {}).get("sha256") or ""):
                    gen_passed = False
                    gen_reason = "目标 %s 摘要不一致（锁定 ≠ 重生成——定义已漂移，须重新 generate）" % target
                    gen_location = "artifacts.targets.%s.sha256" % target
                    break
            gates.append({
                "gate": "generation", "label": "生成一致性", "passed": gen_passed,
                "reason": gen_reason, "location": gen_location,
            })
        # ---- 门④ 删除检验（其余未归档定义只读基线健康——零回归门就绪性） ----
        baseline = self.definition_store.deletion_baseline(def_id)
        counts = baseline.get("counts") or {}
        if baseline.get("passed"):
            gates.append({
                "gate": "deletion", "label": "删除检验", "passed": True,
                "reason": "其余定义基线健康（%d 定义零失败——删除检验可判）"
                % int(counts.get("checked") or 0),
                "location": "",
            })
        else:
            failed = [str(item) for item in (baseline.get("failed") or [])]
            gates.append({
                "gate": "deletion", "label": "删除检验", "passed": False,
                "reason": "其余定义基线失败 %d 项（删除检验回归判定不可信，须先修复）：%s"
                % (len(failed), "、".join(failed[:3])),
                "location": "definitions/%s" % (failed[0] if failed else ""),
            })
        return {
            "ok": True,
            "id": str(def_id),
            "version": str(record.get("version") or ""),
            "status": str(record.get("status") or ""),
            "passed": all(gate["passed"] for gate in gates),
            "gates": gates,
        }

    # ---- 任务 3（v3-7 P3/H33 协作）：任务/变更集/锁定（sys.collab 通道） ----

    def collab_action(self, kind, payload, operator="workbench") -> dict:
        """协作请求唯一入口（H33）：kind＋payload → Cmd 事件 → 同步排空 → 应答。

        与 lifecycle_action 同构：持 self.lock 构造 Cmd 事件投 sys.collab
        （协作唯一请求通道——HTTP 层不直访协作体状态写），随后 _drain_collab
        同步排空（协作体每请求恰产一事件 collab.changed，直投 sys.lifecycle
        供审计体留痕）＋ _drain_lifecycle 排空审计，应答从结果事件提取
        （_collab_response）。未知 kind ValueError（HTTP 层 400）。
        """
        kind = str(kind or "")
        if kind not in COLLAB_ACTIONS:
            raise ValueError(
                "未知协作动作 %r（可用: %s）"
                % (kind, ", ".join(COLLAB_ACTIONS))
            )
        payload = dict(payload or {})
        with self.lock:
            request = new_event(
                "Cmd",
                kind,
                str(payload.get("id") or payload.get("def_id") or ""),
                payload,
                {"source": "workbench", "operator": str(operator or "workbench")},
                ts=time.time(),
            )
            self.engine.submit(COLLAB_STREAM, request)
            results = self._drain_collab()
            self._drain_lifecycle()
            return self._collab_response(request, results)

    def _drain_collab(self) -> list:
        """同步排空 sys.collab：协作体批处理，产出 collab.changed 直投 sys.lifecycle。

        与 _drain_lifecycle 同构排空环：每轮 queue.drain() 取批调体 fn
        （engine._deliver 同契约），产出事件不回投本流——直投 sys.lifecycle
        （审计留痕；collab.changed 已入 LIFECYCLE_KINDS，schema 检查前置），
        排空即收，超过 COLLAB_MAX_ROUNDS 轮抛 RuntimeError（防御级联失控）。
        """
        queue = self.bus.stream(COLLAB_STREAM)
        lifecycle_schema = self.bus.stream(LIFECYCLE_STREAM).spec.schema
        results = []
        for _ in range(COLLAB_MAX_ROUNDS):
            batch = queue.drain()
            if not batch:
                return results
            body = self.collab_body
            new_state, out_events = body.fn(body.state, batch)
            body.state = new_state
            for out in out_events:
                if out.kind not in lifecycle_schema:
                    raise ValueError(
                        "协作产出事件 kind %r 不在 %s schema（路由契约）"
                        % (out.kind, LIFECYCLE_STREAM)
                    )
                self.engine.submit(LIFECYCLE_STREAM, out)
                results.append(out)
        if queue.drain():
            raise RuntimeError(
                "协作排空超过 %d 轮（级联失控防护）" % COLLAB_MAX_ROUNDS
            )
        return results

    def _collab_response(self, request, results) -> dict:
        """结果事件 → 应答体：请求-结果经 meta.request 关联（lifecycle 4.5 同构）。"""
        event = None
        for out in results:
            if str((out.meta or {}).get("request") or "") == request.id:
                event = out
                break
        if event is None:
            raise RuntimeError(
                "协作请求 %r 无结果事件（排空异常）" % (request.kind,)
            )
        payload = dict(event.payload or {})
        payload["ok"] = bool(payload.get("ok"))
        payload["kind"] = event.kind      # collab.changed
        payload["request"] = request.kind  # 原请求 kind
        payload["event_id"] = event.id
        return payload

    def _collab_edit_guard(self, kind, def_id, operator):
        """编辑锁前置检查（H33 判据 1）：patch/publish 他人持锁即 409。

        协作体 locks 只读快照 → 持锁人非本操作者即构造 lock_conflict Cmd 投
        sys.lifecycle（审计一行留痕——attempt/operator/locked_by 全入
        payload），返回 (409, 应答体)；无锁或同持锁人放行 (None, None)
        （幂等续锁走 /api/collab/locks 显式操作，本守卫不动锁状态；乐观锁
        判据 5 兜底不变——两层正交）。
        """
        body = getattr(self, "collab_body", None)
        if body is None or not def_id:
            return (None, None)
        locks = body.state.get("locks") or {}
        holder = str((locks.get(def_id) or {}).get("holder") or "").strip()
        if not holder or holder == operator:
            return (None, None)
        with self.lock:
            request = new_event(
                "Cmd",
                "lock_conflict",
                def_id,
                {
                    "id": def_id,
                    "attempt": kind,
                    "operator": operator,
                    "locked_by": holder,
                },
                {"source": "workbench", "operator": operator},
                ts=time.time(),
            )
            self.engine.submit(LIFECYCLE_STREAM, request)
            self._drain_lifecycle()
        return (
            409,
            {
                "ok": False,
                "kind": kind,
                "request": kind,
                "error": "定义 %s 已被 %s 锁定（编辑锁，H33）"
                % (def_id, holder),
                "error_kind": "conflict",
                "locked_by": holder,
                "event_id": request.id,
            },
        )

    def collab_view(self) -> dict:
        """协作面板只读投影（GET /api/collab/state；doc D 协作页签）。

        协作体态镜像（seq/comments/tasks/changesets/locks/history 六键浅拷贝
        出口）——读路径不经引擎（读出口口径，audit_view 先例）。
        """
        body = getattr(self, "collab_body", None)
        if body is None:
            raise RuntimeError("协作体未装配（collab_body 缺失）")
        state = body.state
        return {
            "seq": int(state.get("seq") or 0),
            "comments": {k: list(v) for k, v in (state.get("comments") or {}).items()},
            "tasks": {k: dict(v) for k, v in (state.get("tasks") or {}).items()},
            "changesets": {
                k: dict(v) for k, v in (state.get("changesets") or {}).items()
            },
            "locks": {k: dict(v) for k, v in (state.get("locks") or {}).items()},
            "history": list(state.get("history") or []),
        }

    def collab_http(self, kind, payload, operator="workbench") -> tuple:
        """协作 HTTP 层应答（状态码映射，definition_http 同口径）。

        拒绝按 error_kind 映射（协作体错误词汇与生命周期同集：
        conflict/transition 409、not_found 404、validation 400）；未知 kind 400。
        """
        try:
            response = self.collab_action(kind, payload, operator=operator)
        except ValueError as exc:
            return (
                400,
                {
                    "ok": False,
                    "kind": str(kind),
                    "error": str(exc),
                    "error_kind": "validation",
                },
            )
        if response.get("ok"):
            return (200, response)
        status = _LIFECYCLE_STATUS.get(
            str(response.get("error_kind") or "error"), 400
        )
        return (status, response)

    def collab_merge(self, changeset_id, operator="workbench") -> tuple:
        """变更集合并编排（H33 判据 3）：逐项经 Definition API 管道落盘。

        逐项 {def_id, to_rev}：版本层快照（_load_version 只读——store 文件零
        改）取目标全量定义 → 现行 rev 读取 → definition_http(
        "patch_definition", {id, patch, expectedVersion})——每项走生命周期
        单一写路径（registry 体审计一行，update_definition 顶层键合并/回
        Draft/rev+1），不直通 store 写方法；全部成功 → 协作体
        changeset_merge 终迁（collab.changed 审计一行）。任一项失败 → 带已
        应用 applied 前缀原样返回（变更集保持 approved 可重试，失败状态码
        透传）。
        """
        body = getattr(self, "collab_body", None)
        if body is None:
            raise RuntimeError("协作体未装配（collab_body 缺失）")
        cs_id = str(changeset_id or "").strip()
        with self.lock:
            changeset = dict((body.state.get("changesets") or {}).get(cs_id) or {})
        if not changeset:
            return (
                404,
                {
                    "ok": False,
                    "kind": "changeset_merge",
                    "changeset_id": cs_id,
                    "error": "变更集 %s 不存在" % cs_id,
                    "error_kind": "not_found",
                },
            )
        if str(changeset.get("status")) != "approved":
            return (
                409,
                {
                    "ok": False,
                    "kind": "changeset_merge",
                    "changeset_id": cs_id,
                    "error": "变更集 %s 状态 %s 不可合并（须 approved）"
                    % (cs_id, changeset.get("status")),
                    "error_kind": "transition",
                },
            )
        applied = []
        for item in changeset.get("items") or []:
            def_id = str((item or {}).get("def_id") or "")
            to_rev = int((item or {}).get("to_rev") or 0)
            try:
                record = self.definition_store._load_version(def_id, to_rev)
            except DefinitionNotFound:
                record = None
            if not record:
                return (
                    404,
                    {
                        "ok": False,
                        "kind": "changeset_merge",
                        "changeset_id": cs_id,
                        "def_id": def_id,
                        "to_rev": to_rev,
                        "error": "变更集条目版本快照缺失：%s rev=%s"
                        % (def_id, to_rev),
                        "error_kind": "not_found",
                        "applied": applied,
                    },
                )
            try:
                current = self.definition_get(def_id)
                current_rev = int(current.get("rev") or 0)
            except DefinitionNotFound as exc:
                return (
                    404,
                    {
                        "ok": False,
                        "kind": "changeset_merge",
                        "changeset_id": cs_id,
                        "def_id": def_id,
                        "error": str(exc),
                        "error_kind": "not_found",
                        "applied": applied,
                    },
                )
            status, response = self.definition_http(
                "patch_definition",
                {
                    "id": def_id,
                    "patch": record.get("definition") or {},
                    "expectedVersion": current_rev,
                },
                operator=operator,
            )
            if status != 200:
                merged = dict(response or {})
                merged["changeset_id"] = cs_id
                merged["applied"] = applied
                return (status, merged)
            applied.append(
                {"def_id": def_id, "rev": int((response or {}).get("rev") or 0)}
            )
        status, response = self.collab_http(
            "changeset_merge", {"id": cs_id, "applied": applied}, operator=operator
        )
        if status == 200:
            merged = dict(response or {})
            merged["changeset_id"] = cs_id
            merged["applied"] = applied
            return (status, merged)
        return (status, response)

    # ---- 任务 12（P1-12 AI 面板）：AI 工具面只读出口与 HTTP 映射（12.1/12.2） ----

    def ai_gateway_view(self) -> dict:
        """AI 面板白名单视图（GET /api/ai/tools；doc C §7.1:267-278 / doc D §3.14）。

        网关体只读投影：tools_view（count 恒 11——白名单枚举序/角色字面值）
        ＋调用计数（tool_calls/proposals/last_tool——体状态镜像，只读）。
        """
        body = getattr(self, "ai_gateway_body", None)
        if body is None:
            raise RuntimeError("AI 工具网关未装配（ai_gateway_body 缺失）")
        view = body.tools_view()
        view["calls"] = {
            "tool_calls": int(body.state.get("tool_calls") or 0),
            "proposals": int(body.state.get("proposals") or 0),
            "last_tool": str(body.state.get("last_tool") or ""),
        }
        return view

    def ai_tool_http(self, name, payload=None, operator="ai_gateway") -> tuple:
        """AI 工具 HTTP 层应答（状态码映射，任务 12.1）。

        白名单外工具名 404（UnknownAiToolError，五禁①——无第 12 工具）；
        域错沿用生命周期映射口径（任务 4.3）：DefinitionNotFound 404、
        DefinitionConflict/TransitionError 409（乐观锁/状态守卫）、
        DefinitionValidationError 400、其余 ValueError（payload 非法）400。
        """
        try:
            response = self.ai_tool(name, payload, operator=operator)
        except UnknownAiToolError as exc:
            return (
                404,
                {"ok": False, "tool": str(name), "error": str(exc),
                 "error_kind": "not_found"},
            )
        except DefinitionNotFound as exc:
            return (
                404,
                {"ok": False, "tool": str(name), "error": str(exc),
                 "error_kind": "not_found"},
            )
        except (DefinitionConflict, TransitionError) as exc:
            return (
                409,
                {"ok": False, "tool": str(name), "error": str(exc),
                 "error_kind": "conflict"},
            )
        except DefinitionValidationError as exc:
            return (
                400,
                {"ok": False, "tool": str(name), "error": str(exc),
                 "error_kind": "validation"},
            )
        except ValueError as exc:
            return (
                400,
                {"ok": False, "tool": str(name), "error": str(exc),
                 "error_kind": "validation"},
            )
        return (200, response)

    def bootstrap_lifecycle(self, legacy_dir=None, operator="system") -> dict:
        """服务器启动生命周期引导（任务 4.6）：旧 artifacts/designs/*.json 迁入定义库。

        经 migrate_designs 请求通道（唯一写者＋审计留痕）；幂等（已迁入版本
        跳过）；legacy_dir 缺省 ROOT/artifacts/designs。服务器启动即调用
        （main() serve 路径；--once 模式不引导）。
        """
        if legacy_dir is None:
            legacy_dir = os.path.join(self.artifacts_dir, "designs")
        return self.lifecycle_action(
            "migrate_designs", {"legacyDir": legacy_dir}, operator=operator
        )

    # ---- 任务 4（4.5/4.6）：只读与设计收口读取（读不经总线——唯一写者约束限写路径） ----

    def definition_index(self) -> dict:
        """定义库索引（GET /api/definitions）——registry 状态镜像的落盘口径。"""
        return self.definition_store.read_index()

    def definition_get(self, def_id) -> dict:
        """单定义记录（GET /api/definitions/{id}）——不存在抛 DefinitionNotFound（HTTP 404）。"""
        return self.definition_store.get(str(def_id or ""))

    # ---- 任务 11（P1-11 审查+diff+审计+协作）：审查只读聚合（11.2 三栏＋H19 数据面） ----

    def definition_diff(self, def_id, base_rev=None, head_rev=None) -> dict:
        """审查 diff 聚合（GET /api/definitions/{id}/diff；任务 11 11.2）。

        版本层双快照比对（DefinitionStore.definition_diff 唯一实现，只读）：
        定义 diff（字段级）/生成 diff（产物哈希）/风险标记四类/测试结果/
        审查态——doc D §3.10:179-185 审查三栏＋H12:301 测试结果同屏的数据面。
        """
        return self.definition_store.definition_diff(
            str(def_id or ""), base_rev=base_rev, head_rev=head_rev)

    def audit_view(self, limit=50) -> dict:
        """审计时间线只读视图（GET /api/audit；任务 11 11.2/11.3 H19 审计类目）。

        count＝audit.jsonl 行数（AuditBody.line_count）；records＝最近 limit
        条审计信封（AuditBody.recent——recordedAt/operator/event 三段）。audit.jsonl
        唯一写者仍为 AuditBody（bodies/audit.py）；本出口零写零读盘（体尾缓存）。
        """
        limit = max(1, min(int(limit or 50), 500))
        return {
            "count": int(self.audit_body.line_count() or 0),
            "limit": limit,
            "records": self.audit_body.recent(limit=limit),
        }

    # ---- v3-7 任务 6（P6/H15）审计时间线六参流式过滤（doc D:199-204） ----

    _AUDIT_AI_PREFIX = "ai_"  # AI 来源口径：operator 以 ai_ 开头（既有唯一 AI 写路径 operator=ai_gateway，tests/test_ai_gateway.py:422 断言同口径）

    @staticmethod
    def _audit_row_definition(row) -> str:
        """行关联定义 id（多源提取：event.subject → payload.id → payload.record.id）。"""
        event = row.get("event") or {}
        payload = event.get("payload") or {}
        record = payload.get("record") or {}
        return str(
            event.get("subject") or payload.get("id") or record.get("id") or ""
        )

    @classmethod
    def _audit_row_project(cls, row) -> dict:
        """审计行 → 时间线条目投影（doc D:203 六要素＋D:204 三类跳转目标）。

        六要素键恒在（who/when/what/why/test/publish——缺失显式空标记 null，
        不省略行，判据 3）；jump 三类目标存在时非空、无关联载荷如实 null
        （判据 4）。只摘不改行、零写。
        """
        event = row.get("event") or {}
        payload = event.get("payload") or {}
        record = payload.get("record") or {}
        operator = str(row.get("operator") or "")
        try:
            when = float(row.get("recordedAt") or 0.0)
        except (TypeError, ValueError):
            when = 0.0
        test_results = record.get("testResults")
        publish = record.get("publish")
        release_meta = payload.get("releaseMeta") or {}
        why = str(
            release_meta.get("note") or payload.get("note")
            or payload.get("reason") or ""
        ) or None
        if not why:  # 发布镜像行（gate.result）「为什么」＝发布说明（record.publish.releaseMeta）
            pub_meta = (publish or {}).get("releaseMeta") or {}
            why = str(pub_meta.get("note") or "") or None
        artifacts = record.get("artifacts") or None
        snapshot_id = str(
            payload.get("snapshot") or payload.get("snapshotId") or ""
        ) or None
        rev = payload.get("rev")
        if rev is None:
            rev = record.get("rev")
        def_id = cls._audit_row_definition(row)
        targets = {}
        if isinstance(artifacts, dict):
            for name, entry in (artifacts.get("targets") or {}).items():
                targets[str(name)] = str((entry or {}).get("path") or "")
        return {
            # 六要素（doc D:203：谁/何时/改了什么/为什么/测试结果/发布状态）
            "who": operator,
            "when": when,
            "what": str(event.get("kind") or ""),
            "why": why,
            "test": (
                {"passed": bool(test_results.get("passed"))}
                if isinstance(test_results, dict) else None
            ),
            "publish": (
                {"version": str(publish.get("version") or "")}
                if isinstance(publish, dict) else None
            ),
            # 原始定位字段（行序/对象/版本关联；渲染与跳转数据源）
            "subject": str(event.get("subject") or ""),
            "rev": rev,
            "ts": float(event.get("ts") or 0.0),
            "operator_is_ai": operator.startswith(cls._AUDIT_AI_PREFIX),
            # 三类跳转目标（doc D:204；存在时非空，判据 4）
            "jump": {
                "definition": ({"id": def_id, "rev": rev} if def_id else None),
                "artifact": (
                    {"baseDir": str(artifacts.get("baseDir") or ""),
                     "targets": targets}
                    if isinstance(artifacts, dict) else None
                ),
                "snapshot": snapshot_id,
            },
        }

    @classmethod
    def _audit_row_matches(cls, row, filters) -> bool:
        """行 vs 已归一过滤条件（六维交集；未设维度恒过）。"""
        operator = str(row.get("operator") or "")
        try:
            when = float(row.get("recordedAt") or 0.0)
        except (TypeError, ValueError):
            when = 0.0
        event = row.get("event") or {}
        if filters["since"] is not None and when < filters["since"]:
            return False
        if filters["until"] is not None and when > filters["until"]:
            return False
        if filters["actor"] is not None and operator != filters["actor"]:
            return False
        if filters["ai"] is not None and (
            operator.startswith(cls._AUDIT_AI_PREFIX) != filters["ai"]
        ):
            return False
        if filters["definition_id"] is not None and (
            cls._audit_row_definition(row) != filters["definition_id"]
        ):
            return False
        if filters["op"] is not None and (
            str(event.get("kind") or "") != filters["op"]
        ):
            return False
        return True

    def audit_timeline(self, since=None, until=None, actor=None, ai=None,
                       definition_id=None, op=None, limit=100) -> dict:
        """v3-7 任务 6（P6/H15）审计时间线六参流式过滤（doc D:202-204）。

        GET /api/audit?since=&until=&actor=&ai=&definition_id=&op=——六参全可
        选，多维组合为交集（判据 1）；流式逐行读 artifacts/audit.jsonl
        （self.audit_path，不整载内存；损坏/空行跳过），命中按文件序保序
        收集（deque(maxlen=limit)——返回最近 limit 条命中，序仍为写入序，
        判据 1「子集保序」）。

        参数口径（REST 层透传字符串，本方法归一）：
        - since/until：行时间窗（recordedAt；闭区间）。unix 秒或 ISO 8601
          （_audit_ts 归一；非法 ValueError → REST 400）；
        - actor：人/AI 操作者名——行 operator 精确匹配；
        - ai：True 仅 AI 来源（operator 以 ai_ 开头——既有唯一 AI 写路径
          operator=ai_gateway，tests/test_ai_gateway.py:422 同口径）；False
          仅人工来源；None 不过滤（判据 2）；
        - definition_id：统一体——行关联定义（subject → payload.id →
          payload.record.id 多源）精确匹配；
        - op：操作类型——行 event.kind 精确匹配。

        应答 {count（命中总数）, total（文件总行数）, limit, filters（归一
        后回显）, records（条目投影——_audit_row_project：六要素＋jump 三类
        跳转目标）}。只读零写（audit.jsonl 唯一写者仍为 AuditBody）。
        """
        limit = max(1, min(int(limit or 100), 500))
        filters = {
            "since": _audit_ts(since),
            "until": _audit_ts(until),
            "actor": (str(actor).strip() or None) if actor is not None else None,
            "ai": (bool(ai) if ai is not None else None),
            "definition_id": (
                str(definition_id).strip() or None
                if definition_id is not None else None
            ),
            "op": (str(op).strip() or None) if op is not None else None,
        }
        total = 0
        count = 0
        hits = deque(maxlen=limit)
        with open(self.audit_path, encoding="utf-8") as fh:
            for line in fh:  # 流式逐行：大文件不整载内存
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue  # 损坏行跳过（只读容错，不中断时间线）
                if not isinstance(row, dict):
                    continue
                total += 1
                if not self._audit_row_matches(row, filters):
                    continue
                count += 1
                hits.append(self._audit_row_project(row))
        return {
            "count": count,
            "total": total,
            "limit": limit,
            "filters": dict(filters),
            "records": list(hits),
        }

    # ---- v3-7 任务 7（P7/H18）全局搜索五类聚合（doc D:307） ----

    _SEARCH_GROUPS = ("definitions", "streams", "events", "issues", "artifacts")

    def search_all(self, q, limit=20) -> dict:
        """全局搜索五类聚合（GET /api/search?q=；v3-7 任务 7 P7/H18 doc D:307）。

        五类（组键恒在，空查询/无命中返空列表不报错——判据 3）：
        - definitions：统一体（定义）——id/命名空间/名/角色匹配；
        - streams：流（契约）——definition.graph.streams[].name/schema/semantics；
        - events：事件（字典）——graph.streams[].schema[] 事件 kind（跨流去重）；
        - issues：问题（当前校验）——record.validation.errors[]＋
          validation.lint.issues[]（message/code 匹配）；
        - artifacts：产物（生成索引）——record.artifacts.targets 名＋所属定义 id。

        每条命中带 label/sub/id 与 jump 跳转目标（口径同任务 6：definition=
        {id, rev}；artifact 另带 baseDir/targets——判据 2「跳转目标可解析」）。
        只读零写零审计：经 definition_store 索引与记录直读，不动任何文件。
        """
        q_raw = str(q or "")
        word = q_raw.strip().lower()
        limit = max(1, min(int(limit or 20), 50))
        groups = {name: [] for name in self._SEARCH_GROUPS}
        if not word:
            return {
                "query": q_raw,
                "limit": limit,
                "groups": groups,
                "counts": {name: 0 for name in self._SEARCH_GROUPS},
            }
        for row in self.definition_store.read_index().get("records") or []:
            def_id = str(row.get("id") or "")
            if not def_id:
                continue
            try:
                record = self.definition_store.get(def_id)
            except Exception:
                continue  # 索引与记录不一致（并发删档）容错跳过：搜索只读不阻塞
            rev = int(record.get("rev") or 0)
            definition = record.get("definition") or {}
            graph = definition.get("graph") or {}
            jump_def = {"definition": {"id": def_id, "rev": rev}}
            sub_head = "%s · %s · rev %d" % (
                str(record.get("status") or ""), str(record.get("version") or ""), rev)
            # 1) 统一体（定义）：id/命名空间/名/角色
            hay_def = " ".join([
                def_id, str(record.get("namespace") or ""),
                str(record.get("name") or ""), str(record.get("role") or ""),
                str(definition.get("name") or ""),
            ]).lower()
            if word in hay_def:
                groups["definitions"].append({
                    "label": def_id,
                    "sub": "%s · %s" % (str(record.get("role") or ""), sub_head),
                    "id": def_id,
                    "jump": jump_def,
                })
            # 2) 流（契约）：流名/事件 schema/语义匹配
            for stream in graph.get("streams") or []:
                if not isinstance(stream, dict):
                    continue
                sname = str(stream.get("name") or "")
                hay_stream = " ".join(
                    [sname, str(stream.get("semantics") or "")]
                    + [str(item) for item in (stream.get("schema") or [])]
                ).lower()
                if word in hay_stream:
                    groups["streams"].append({
                        "label": sname,
                        "sub": "%s · %s" % (
                            str(stream.get("semantics") or "—"), sub_head),
                        "id": def_id,
                        "jump": jump_def,
                    })
            # 3) 事件（字典）：流 schema 事件 kind（跨流去重，保序）
            seen_kinds = set()
            for stream in graph.get("streams") or []:
                if not isinstance(stream, dict):
                    continue
                for kind in stream.get("schema") or []:
                    kind = str(kind)
                    if kind in seen_kinds:
                        continue
                    seen_kinds.add(kind)
                    if word in kind.lower():
                        groups["events"].append({
                            "label": kind,
                            "sub": sub_head,
                            "id": def_id,
                            "jump": jump_def,
                        })
            # 4) 问题（当前校验）：schema errors＋linter issues（message/code）＋
            #    lint.error（编译失败降级消息——ValidatorBody 口径 issues 空但
            #    error 载 ConfigError 全文，bodies/designer.py validate_definition_payload）
            validation = record.get("validation") or None
            if isinstance(validation, dict):
                for err in validation.get("errors") or []:
                    text = str(err or "")
                    if text and word in text.lower():
                        groups["issues"].append({
                            "label": text,
                            "sub": "schema error · " + sub_head,
                            "id": def_id,
                            "jump": jump_def,
                        })
                lint = validation.get("lint") or {}
                if isinstance(lint, dict):
                    lint_error = str(lint.get("error") or "")
                    if lint_error and word in lint_error.lower():
                        groups["issues"].append({
                            "label": lint_error,
                            "sub": "lint error · " + sub_head,
                            "id": def_id,
                            "jump": jump_def,
                        })
                    for issue in lint.get("issues") or []:
                        if not isinstance(issue, dict):
                            continue
                        text = str(issue.get("message") or issue.get("code") or "")
                        if text and word in text.lower():
                            groups["issues"].append({
                                "label": text,
                                "sub": "lint · " + sub_head,
                                "id": def_id,
                                "jump": jump_def,
                            })
            # 5) 产物（生成索引）：生成目标名＋所属定义 id
            artifacts = record.get("artifacts") or None
            if isinstance(artifacts, dict):
                for tname, entry in (artifacts.get("targets") or {}).items():
                    tname = str(tname)
                    if word not in (tname + " " + def_id).lower():
                        continue
                    groups["artifacts"].append({
                        "label": "%s · %s" % (def_id, tname),
                        "sub": "target · " + sub_head,
                        "id": def_id,
                        "jump": {
                            "definition": {"id": def_id, "rev": rev},
                            "artifact": {
                                "baseDir": str(artifacts.get("baseDir") or ""),
                                "targets": {
                                    str(name): str((item or {}).get("path") or "")
                                    for name, item
                                    in (artifacts.get("targets") or {}).items()
                                },
                            },
                        },
                    })
        return {
            "query": q_raw,
            "limit": limit,
            "groups": {name: rows[:limit] for name, rows in groups.items()},
            "counts": {name: len(rows) for name, rows in groups.items()},
        }

    # ---- 任务 10（P1-10 测试面板）：GET /api/test/panel 聚合（10.1 八层表） ----

    def test_panel(self, def_id=None) -> dict:
        """测试面板聚合视图（GET /api/test/panel；任务 10 P1-10 / 10.1）。

        layers＝八层测试分类表（config.testing.test_layer_view 唯一源：契约/
        快照/属性/模块/集成/回放/生成一致性/删除检验；删除检验已由任务 20
        交付执行面——runnable=True（union_task=20 交付出处保留机器可读），
        执行走 POST /api/definitions/{id}/deletion-check）；suites＝可执行
        七套件词汇表（TEST_SUITES）。带 def_id 时附带该定义测试态投影（status/
        version/rev/testResults——10.2 写回口径直读）；定义不存在不阻塞面板
        （表照常返回，results 缺省——面板选择器与层表解耦）。
        """
        panel = {
            "layers": test_layer_view(),
            "suites": list(TEST_SUITES),
        }
        if def_id:
            panel["id"] = str(def_id)
            try:
                record = self.definition_store.get(str(def_id))
            except DefinitionNotFound:
                record = None
            if record is not None:
                panel["results"] = {
                    "status": record.get("status"),
                    "version": record.get("version"),
                    "rev": record.get("rev"),
                    "testResults": record.get("testResults"),
                }
        return panel

    def list_designs_library(self) -> list:
        """设计稿版本清单（GET /api/designer/designs 收口）——manifest 升序（ui/ops.js 口径不变）。"""
        return self.definition_store.list_designs()

    # ---- 任务 8（P1-8 函数页）：fixtures 演示库枚举（GET /api/designer/fixtures） ----

    def designer_fixtures(self) -> dict:
        """fixtures 模块公开可调用枚举——函数页 fn.ref 下拉数据源（任务 8 P1-8）。

        importlib 动态导入 FIXTURES_MODULE（root/fixtures.py）；跳过下划线开头/
        模块/类，只收公开可调用，name 升序稳定输出；doc 取首行。导入失败
        结构化回报（refs 空＋error 原因）——路由层仍 200，下拉显示空态与
        原因，不阻塞函数页其余控件。
        """
        try:
            module = importlib.import_module(FIXTURES_MODULE)
        except Exception as exc:  # noqa: BLE001 —— 导入失败＝空目录＋原因
            return {"module": FIXTURES_MODULE, "refs": [],
                    "error": "%s: %s" % (type(exc).__name__, exc)}
        refs = []
        for name in sorted(dir(module)):
            if name.startswith("_"):
                continue
            target = getattr(module, name)
            if inspect.ismodule(target) or inspect.isclass(target):
                continue
            if not callable(target):
                continue
            doc_lines = (inspect.getdoc(target) or "").strip().splitlines()
            refs.append({
                "ref": "%s:%s" % (FIXTURES_MODULE, name),
                "name": name,
                "doc": doc_lines[0] if doc_lines else "",
            })
        return {"module": FIXTURES_MODULE, "refs": refs}

    # ---- 任务 7（P1-7 顶栏/状态栏）：GET /api/status 聚合（四项读真实源，禁硬编码） ----

    def status_view(self) -> dict:
        """工作台顶栏/状态栏聚合视图（GET /api/status；任务 7 P1-7）。

        顶栏模式条七段（doc D :58 逐字）；状态栏绑定四项（doc D H20:309）各读
        唯一真实源：校验状态←设计器六体校验链（validator.last 最近校验摘要＋
        designer rev/validated_rev/last_error——模型校验态以校验链报告为准，
        动作级拒绝经 last_error 字段透传，无校验记录时才以拒绝原因回告）；
        测试状态←system.last_tests（与 GET /api/tests 同源）；生成哈希←最近
        一次 /api/designer/generate 摘要（record_generate 落 last_generate）；
        发布状态←设计版本链最新 manifest（list_designs 升序末位）。另附 :74
        全条三不变量段（架构不变量，事实常真）。只读聚合：六体态持 self.lock，
        定义库清单读盘在锁外；每项 state＝机器口径、text＝状态栏渲染文本。

        任务 10（P10/H26/A-18）：render 段＝renderer 体态快照摘要（RenderSnapshot
        字面 kind 的外露面，doc A:187/:119；八键与事件载荷同源同构）——观测页签
        经 GET /api/status 消费（无新通道，spec §4-2 终局裁定）。

        任务 12（P12/H30/D-12，doc D:74）：状态栏前三指示三顶键——
        engine_integrity（引擎不变←基线活算 engine/*.py vs
        tools/engine_baseline.json，A:297）、timer_heap_count（定时器唯一←
        活 System 定时器堆数 TimerHeap.size，A:306）、
        telemetry_single_channel（无第二通道←遥测自检：sys.monitor 聚合点
        ＋INTERNAL_STREAMS 白名单无漂移，A:300）；序遵 D:74 居任务 7
        四项之前。
        """
        with self.lock:
            designer = dict(self._designer_body_state("designer") or {})
            validator = dict(self._designer_body_state("validator") or {})
            # 任务 10（P10/H26/A-18）：renderer 体态——RenderSnapshot 字面 kind 的
            # 快照摘要外露（并入既有聚合，spec §4-2 终局裁定；无新通道/新路由）。
            renderer = dict(self._designer_body_state("renderer") or {})
            # 任务 12（P12/H30/D-12）：定时器堆数活读（worker 经 system.pump()
            # 同持 self.lock tick——锁内读无竞态；与 timer 既有读取同口径，
            # TimerHeap.size 自持内部锁；BUSINESS_DSL 干净新装 12 条＝body
            # 类 timer_registrations＋固定心跳＋designer 双拍三注册源，DSL
            # 级恰一复合体 timers 声明（business_graph :1177））。
            timer_heap_count = int(self.timer.size)
        last_report = dict(validator.get("last") or {})
        report = dict(last_report.get("report") or {})
        rev = int(designer.get("rev") or 0)
        validated_rev = int(designer.get("validated_rev") or 0)
        last_error = str(designer.get("last_error") or "")
        if not last_report:
            # 校验链尚无报告：动作级拒绝（last_error）是唯一状态信号
            validation_state = "error" if last_error else "idle"
            validation_text = ("校验失败 · " + last_error)[:44] if last_error else "未校验"
        elif not report.get("ok"):
            issues = report.get("issues") or []
            lint = dict(report.get("lint") or {})
            errors = int(((lint.get("summary") or {}).get("errors")) or 0)
            detail = str(report.get("compile_error") or "") or (
                "问题 %d" % len(issues) if issues
                else "lint 错误 %d" % errors if errors
                else "校验未通过"
            )
            validation_state = "error"
            validation_text = ("校验失败 · " + detail)[:44]
        elif rev > validated_rev:
            validation_state = "stale"
            validation_text = "待校验"
        else:
            validation_state = "ok"
            validation_text = "校验通过"
        validation = {
            "state": validation_state,
            "text": validation_text,
            "rev": rev,
            "validated_rev": validated_rev,
            "issues": len(report.get("issues") or []),
            "last_error": last_error or None,
            "ts": last_report.get("ts"),
        }
        last_tests = dict(self.last_tests or {})
        tests_state = str(last_tests.get("status") or "idle")
        tests = {
            "state": tests_state,
            "text": "测试 " + TESTS_STATE_TEXT.get(tests_state, tests_state),
            "summary": str(last_tests.get("summary") or ""),
            "started": last_tests.get("started"),
            "finished": last_tests.get("finished"),
        }
        gen = dict(self.last_generate or {})
        genhash = {
            "state": "ok" if gen else "idle",
            "text": ("生成 %s · %s · %s 字节"
                     % (gen.get("target") or "—",
                        str(gen.get("sha256") or "")[:8] or "—",
                        gen.get("bytes") or 0)) if gen else "未生成",
            "target": str(gen.get("target") or ""),
            "sha256": str(gen.get("sha256") or ""),
            "bytes": int(gen.get("bytes") or 0),
            "ts": gen.get("ts"),
        }
        manifests = self.list_designs_library()
        latest = manifests[-1] if manifests else None  # 升序清单：末位＝最新版本
        if not isinstance(latest, dict):
            latest = None
        publish = {
            "state": "ok" if latest else "idle",
            "text": ("发布 v%s · %s"
                     % (str(latest.get("version") or ""),
                        str(latest.get("created") or "")[:19])) if latest else "未发布",
            "version": str((latest or {}).get("version") or ""),
            "created": str((latest or {}).get("created") or ""),
        }
        # 任务 10（P10/H26/A-18）：渲染快照段——renderer 体态派生八键摘要（doc
        # A:119 对齐：卡片=bodies、连线=streams、面板=issues/compiled/
        # planned_streams、覆盖层=selection）；与 RenderSnapshot 事件载荷同源同构
        # （GET /api/status 唯一下发通道；观测页签消费，状态栏绑定四项不扩）。
        render_model = renderer.get("model") or {}
        render = {
            "state": "ok" if renderer.get("version") else "idle",
            "text": ("渲染 v%d · rev %d"
                     % (int(renderer.get("version") or 0),
                        int(renderer.get("rev") or 0)))
            if renderer.get("version") else "未渲染",
            "version": int(renderer.get("version") or 0),
            "rev": int(renderer.get("rev") or 0),
            "bodies": len(render_model.get("bodies") or []),
            "streams": len(render_model.get("streams") or []),
            "selection": len(renderer.get("selection") or []),
            "issues": len((renderer.get("problems") or {}).get("issues") or []),
            "compiled": bool((renderer.get("compile") or {}).get("ok"))
            if isinstance(renderer.get("compile"), dict) else False,
            "planned_streams": len((renderer.get("plan") or {}).get("streams") or []),
        }
        # 任务 12（P12/H30/D-12，doc D:74 前三指示）：引擎不变←基线活算
        # （引擎源文件集与基线集全等＋逐文件 sha256 全等；fail-closed——
        # 基线缺失/文件集不匹配/哈希异任一即 False，A:297 引擎常数）；
        # 无第二通道←遥测自检真算（sys.monitor 为 sys.metrics 唯一聚合点
        # ＋构造注入的内部流白名单与现行 config.graph.INTERNAL_STREAMS
        # 一致无漂移，A:300 单一数据通道）。只读盘 I/O 在锁外。
        engine_integrity, _engine_detail = _check_engine_integrity(
            ENGINE_ROOT, ENGINE_BASELINE_PATH)
        telemetry_single_channel = (
            self.monitor_body.metrics_stream == METRICS_STREAM
            and METRICS_STREAM in (self.monitor_body.subscribe or ())
            and self.monitor_body.internal_streams
            == frozenset({METRICS_STREAM}) | frozenset(INTERNAL_STREAMS)
        )
        return {
            "ok": True,
            "modes": list(WORKBENCH_MODES),
            "invariants": dict(WORKBENCH_INVARIANTS),
            "engine_integrity": engine_integrity,
            "timer_heap_count": timer_heap_count,
            "telemetry_single_channel": telemetry_single_channel,
            "validation": validation,
            "tests": tests,
            "genhash": genhash,
            "publish": publish,
            "render": render,
        }

    def record_generate(self, result) -> None:
        """记录最近一次生成产物摘要（任务 7：status_view 生成哈希项唯一写点）。

        只存摘要（target/name/sha256/bytes/ts），不存产物全文；契约外结构
        字段回落空值（状态栏不因产物结构漂移而炸）。
        """
        result = result if isinstance(result, dict) else {}
        self.last_generate = {
            "target": str(result.get("target") or ""),
            "name": str(result.get("name") or ""),
            "sha256": str(result.get("sha256") or ""),
            "bytes": int(result.get("bytes") or 0),
            "ts": time.time(),
        }

    # ---- 任务 4（4.6 设计收口）：写路径同经 sys.lifecycle（registry 唯一写者） ----

    def publish_design_library(self, dsl, note="", operator="workbench") -> dict:
        """设计发布（4.6 收口）→ manifest 应答（version/id；ui/ops.js 读 version）。

        重构队列入账由路由先行处理（record_refactor 写 artifacts/refactors/，
        非定义库域）；设计版本落盘经 sys.lifecycle → DefinitionStore。
        失败抛 DefinitionError（路由包 400，与遗留口径一致）。
        """
        response = self.lifecycle_action(
            "publish_design",
            {"dsl": dsl, "note": str(note or "")},
            operator=operator,
        )
        if not response.get("ok"):
            raise DefinitionError(
                str(response.get("error") or "设计发布失败")
            )
        return dict(response.get("result") or {})

    def rollback_design_library(self, version, operator="workbench") -> dict:
        """设计回滚（4.6 收口）→ {"dsl", "manifest"}（digest 校验；ui/ops.js 读 dsl）。"""
        response = self.lifecycle_action(
            "rollback_design",
            {"version": str(version)},
            operator=operator,
        )
        if not response.get("ok"):
            raise DefinitionError(
                str(response.get("error") or "设计回滚失败")
            )
        return dict(response.get("result") or {})

    # ---- 任务 5（P0-1 平台即统一体）：设计器六体事件链（sys.designer.bus 通道） ----

    def designer_event(self, kind, payload, operator="workbench") -> dict:
        """设计器 UI 编辑请求唯一入口（任务 5.5.3）：kind＋payload →
        Cmd user.input → _designer_drain 同步排空 → 应答。

        与 lifecycle_action 同构：持 self.lock 构造 Cmd user.input 信封
        （{kind, payload}）投 sys.designer.bus（input_source 源体转发），
        随后 _designer_drain 同步排空——六体批处理＋产出事件回投，事件链
        多跳传播在 POST 处理器内同步步进到静默。与 pump 同持 self.lock：
        正常泵帧期间队列恒空，engine.iterate 永不见设计器事件（pump 安全）。
        未知 kind ValueError（HTTP 层 400）；模型真相在后端 designer 体，
        界面只在应答成功后拉取渲染快照（GET /api/designer/render）。
        """
        kind = str(kind or "")
        if kind not in DESIGNER_UI_KINDS:
            raise ValueError(
                "未知设计器动作 %r（可用: %s）"
                % (kind, ", ".join(sorted(DESIGNER_UI_KINDS)))
            )
        payload = dict(payload or {})
        with self.lock:
            request = new_event(
                "Cmd",
                "user.input",
                "designer",
                {"kind": kind, "payload": payload},
                {"source": "workbench", "operator": str(operator or "workbench")},
                ts=time.time(),
            )
            self.engine.submit(DESIGNER_BUS_STREAM, request)
            produced = self._designer_drain()
            designer = self._designer_body_state("designer") or {}
            return {
                "ok": True,
                "kind": kind,
                "request": kind,
                "event_id": request.id,
                "produced": len(produced),
                "seq": int(designer.get("seq", 0)),
                "rev": int(designer.get("rev", 0)),
                "dirty": int(designer.get("rev", 0))
                != int(designer.get("saved_rev", 0)),
                "history": len(designer.get("history") or []),
                "future": len(designer.get("future") or []),
                "last_error": designer.get("last_error"),
            }

    def _designer_body_state(self, body_id):
        """设计器六体活状态（drain 重绑 body.state 后仍读最新引用）。"""
        for body in getattr(self, "_designer_bodies", []) or []:
            if body.id == body_id:
                return body.state
        return None

    def _designer_drain(self) -> list:
        """同步排空 sys.designer.bus：六体批处理＋产出事件回投
        （_drain_lifecycle 同机制）。

        每轮 queue.drain() 取批，按链路固定顺序（input_source→designer→
        validator→compiler→renderer→problem_view）调体 fn（engine._deliver
        同契约：fn(state, events) → (new_state, out_events)；out.kind 必须
        命中流 schema——_route_output 同口径检查），产出事件回投队列进入
        下一轮；轮空即收，超过 DESIGNER_MAX_ROUNDS 轮抛 RuntimeError
        （防御级联失控）。返回排空期间产出的全部事件（可观察计数/测试）。
        """
        queue = self.bus.stream(DESIGNER_BUS_STREAM)
        schema = queue.spec.schema
        produced = []
        for _ in range(DESIGNER_MAX_ROUNDS):
            batch = queue.drain()
            if not batch:
                return produced
            for body in self._designer_bodies:
                new_state, out_events = body.fn(body.state, batch)
                body.state = new_state
                for out in out_events:
                    if out.kind not in schema:
                        raise ValueError(
                            "设计器产出事件 kind %r 不在 %s schema（路由契约）"
                            % (out.kind, DESIGNER_BUS_STREAM)
                        )
                    self.engine.submit(DESIGNER_BUS_STREAM, out)
                    produced.append(out)
        if queue.drain():
            raise RuntimeError(
                "设计器排空超过 %d 轮（级联失控防护）" % DESIGNER_MAX_ROUNDS
            )
        return produced

    def designer_render(self) -> dict:
        """设计器渲染快照（GET /api/designer/render）：renderer 物化镜像＋
        designer 节拍/序号（只读，持锁深拷贝）。

        模型真相在 designer 体（history/future 撤销栈同驻），视图物化在
        renderer 体；问题面板读 problem.report 物化槽，编译/执行计划读
        compile.result/execution.plan 物化槽。dirty = rev≠saved_rev
        （发布收口对齐 saved_rev；草稿落盘由任务 13 泵后挂钩承担且不对齐
        saved_rev，本端点只报状态）。
        """
        with self.lock:
            designer = self._designer_body_state("designer") or {}
            renderer = self._designer_body_state("renderer") or {}
            beats = designer.get("beats") or {}
            return {
                "ok": True,
                "model": copy.deepcopy(renderer.get("model")),
                "text": str(designer.get("text") or ""),
                "selection": copy.deepcopy(renderer.get("selection")) or [],
                "view": copy.deepcopy(renderer.get("view"))
                or {"zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0, "grid": True,
                    "snap": True},
                "beats": {
                    "autosave": int(beats.get("autosave", 0)),
                    "autovalidate": int(beats.get("autovalidate", 0)),
                },
                "seq": int(designer.get("seq", 0)),
                "rev": int(designer.get("rev", 0)),
                "dirty": int(designer.get("rev", 0))
                != int(designer.get("saved_rev", 0)),
                "problems": copy.deepcopy(renderer.get("problems")),
                "compile": copy.deepcopy(renderer.get("compile")),
                "plan": copy.deepcopy(renderer.get("plan")),
                "render": {
                    "version": int(renderer.get("version", 0)),
                    "rev": int(renderer.get("rev", 0)),
                },
                "history": len(designer.get("history") or []),
                "future": len(designer.get("future") or []),
                "last_error": designer.get("last_error"),
            }

    def designer_mark_saved(self) -> dict:
        """发布收口对齐已保存修订（任务 5）：saved_rev=rev → render 的 dirty 归 False。

        界面 DS.dirty 语义（发布后清脏）与后端 rev/saved_rev 口径对齐；草稿
        落盘（任务 13 _autosave_draft_tick）不在此对齐——写盘不等于保存，
        dirty 语义仍以发布收口为准。
        """
        with self.lock:
            designer = self._designer_body_state("designer") or {}
            designer["saved_rev"] = int(designer.get("rev", 0))
            return {"ok": True, "saved_rev": int(designer["saved_rev"])}

    def designer_publish_finalize(self) -> dict:
        """发布收口（任务 5.5）：已入账草稿重构队列清账＋saved_rev 对齐。

        发布路由成功后调用：草稿 design.refactors 队列已由发布路由入账
        （designer_record_refactor），不清账会导致下次发布重复入账。清账走
        正规事件链（set_model → 六体批处理：validator/compiler/renderer 全链
        刷新），随后 designer_mark_saved 对齐修订（dirty 归 False）；撤销栈
        保留清账前文本（undo 可回到带队列态——与前端旧口径一致）。幂等咽喉
        （bodies/designer.py _mutate）保证无队列可清时不增修订。
        """
        with self.lock:
            text = str((self._designer_body_state("designer") or {}).get("text") or "")
        if text:
            try:
                model = json.loads(text)
            except ValueError:
                model = None
            if isinstance(model, dict):
                design = model.get("design")
                if isinstance(design, dict) and design.get("refactors"):
                    design["refactors"] = []
                    self.designer_event(
                        "set_model",
                        {"text": json.dumps(model, ensure_ascii=False),
                         "reason": "发布收口清账"},
                        operator="publish",
                    )
        return self.designer_mark_saved()

    def console_eval_record(self, expr, sample, result) -> dict:
        """任务 9（P9/H25 doc A §4:175 表达式控制台视图统一体）：求值历史入树。

        POST /api/designer/expression 求值后调用（成功/失败都入史——前端
        exprHistory 先例）：Evt console.eval 投 sys.designer.bus 并
        _designer_drain 同步排空（designer_event 同机制持 self.lock——pump
        帧期该流恒空，engine.iterate 不见设计器事件，bodies/designer.py
        不变量不动）。求值本身不进运行系统（AST 白名单纯函数，
        designer_eval_expression）；本调用只把求值结果物化进设计器树
        （console_view 历史状态 ≤12 条，跨会话持久），不触碰业务图。
        """
        with self.lock:
            event = new_event(
                "Evt",
                "console.eval",
                "designer",
                {
                    "expr": str(expr or ""),
                    "sample": str(sample or ""),
                    "ok": bool((result or {}).get("ok")),
                    "value": (result or {}).get("value"),
                    "error": str((result or {}).get("error") or ""),
                    "ts": time.time(),
                },
                {"source": "workbench"},
                ts=time.time(),
            )
            self.engine.submit(DESIGNER_BUS_STREAM, event)
            self._designer_drain()
            console = self._designer_body_state("console_view") or {}
            return {
                "ok": True,
                "count": len(console.get("history") or []),
            }

    # ---- 任务 13（P1-13 草稿持久化 MF-7）----
    # autosave 拍驱动的设计器草稿落盘＋启动恢复。唯一定时器例外（doc A
    # §9.12:306）：不新建线程级定时器/独立调度器/第二堆——节拍由 Tmr
    # timer.tick 事件推进（engine._tick 弹唯一堆发布），本侧只在泵帧后观察
    # beats.autosave 增量落盘；恢复走 set_model 正规六体链不旁路模型真相。

    def _draft_essence(self, designer: dict) -> dict:
        """草稿本质载荷（变更比对与落盘共用体；ts 由写盘时另附）。"""
        return {
            "schema": DESIGNER_DRAFT_SCHEMA,
            "text": str(designer.get("text") or ""),
            "rev": int(designer.get("rev", 0)),
            "saved_rev": int(designer.get("saved_rev", 0)),
            "seq": int(designer.get("seq", 0)),
            "view": copy.deepcopy(designer.get("view") or {}),
            "selection": [str(item) for item in (designer.get("selection") or [])],
        }

    def _autosave_draft_tick(self) -> dict:
        """autosave 拍观察（任务 13）：beats.autosave 增量即写设计器草稿。

        写盘条件＝仅变更时（二选一口径之一，已披露）：拍内本质载荷（text/
        rev/saved_rev/seq/view/selection）与上次落盘不同才写——空闲拍不空转
        写盘，改动后至多一个 autosave 周期内落定（30s 引擎秒；快进钟按
        advance_step 比例折算实秒，LiveClock 即 30 实秒）。空设计（text 空、
        首次 set_model 前）不写——UI 由运行图播种，无可落内容。saved_rev
        原样入盘不对齐（dirty 语义＝发布收口）。原子写 temp+rename（半文件
        不可见）；失败记 self.draft_error 不阻塞泵帧（保险层不拖垮引擎）。
        """
        designer = self._designer_body_state("designer") or {}
        beat = int((designer.get("beats") or {}).get("autosave", 0))
        if beat <= self._draft_last_beat:
            return {"ok": True, "written": False, "reason": "no-beat"}
        self._draft_last_beat = beat
        essence = self._draft_essence(designer)
        if not essence["text"]:
            return {"ok": True, "written": False, "reason": "empty-design"}
        if essence == self._draft_last_payload:
            return {"ok": True, "written": False, "reason": "unchanged"}
        payload = dict(essence)
        payload["ts"] = time.time()
        try:
            directory = os.path.dirname(self.draft_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            tmp_path = self.draft_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
            os.replace(tmp_path, self.draft_path)
        except OSError as exc:
            self.draft_error = "%s: %s" % (type(exc).__name__, exc)
            return {"ok": False, "written": False, "error": self.draft_error}
        self.draft_error = ""
        self._draft_last_payload = essence
        return {"ok": True, "written": True, "beat": beat}

    def designer_draft_bootstrap(self) -> dict:
        """启动草稿恢复（任务 13）：上会话 autosave 草稿经正规事件链回填。

        服务器启动引导（bootstrap_lifecycle 同区先例，main() 于 HTTP 服务
        前调用）：草稿在则 set_model 走正规六体链（validator/compiler/
        renderer 全链刷新——designer_publish_finalize 同链不旁路模型真相），
        随后回填 rev/validated_rev/saved_rev（designer_mark_saved 直写先例；
        saved_rev 原样恢复不对齐——dirty 语义跨重启保留）与 view；selection
        经 select 正规链回填（渲染镜像随链同步）。幂等：无草稿零副作用；
        schema 不识别/文本不合法打印告警跳过（不阻塞启动——下个 autosave
        拍会以当前态重写覆盖）。恢复后 /api/designer/render 即返草稿设计
        （UI loadDesign 拉 render 全量重建，localStorage 非模型真相）。
        """
        try:
            with open(self.draft_path, "r", encoding="utf-8") as handle:
                draft = json.load(handle)
        except FileNotFoundError:
            return {"ok": True, "recovered": False, "reason": "no-draft"}
        except (OSError, ValueError) as exc:
            print("[工作台] 设计器草稿读取失败（%s: %s），跳过恢复"
                  % (type(exc).__name__, exc))
            return {"ok": False, "recovered": False, "reason": "unreadable"}
        if not isinstance(draft, dict):
            print("[工作台] 设计器草稿结构异常（%s），跳过恢复"
                  % type(draft).__name__)
            return {"ok": False, "recovered": False, "reason": "shape"}
        if int(draft.get("schema") or 0) != DESIGNER_DRAFT_SCHEMA:
            print("[工作台] 设计器草稿 schema 不识别（%r），跳过恢复"
                  % (draft.get("schema"),))
            return {"ok": False, "recovered": False, "reason": "schema"}
        text = str(draft.get("text") or "")
        try:
            model = json.loads(text)
        except ValueError:
            model = None
        if not text or not isinstance(model, dict):
            print("[工作台] 设计器草稿文本不是合法 JSON 对象，跳过恢复")
            return {"ok": False, "recovered": False, "reason": "text"}
        rev = max(1, int(draft.get("rev") or 0))
        saved_rev = max(0, min(int(draft.get("saved_rev") or 0), rev))
        with self.lock:
            self.designer_event(
                "set_model", {"text": text, "reason": "草稿恢复"},
                operator="draft",
            )
            designer = self._designer_body_state("designer") or {}
            designer["rev"] = rev
            designer["validated_rev"] = rev
            designer["saved_rev"] = saved_rev
            view = draft.get("view")
            if isinstance(view, dict) and view:
                merged = dict(designer.get("view") or {})
                merged.update(copy.deepcopy(view))
                designer["view"] = merged
            selection = draft.get("selection")
            if isinstance(selection, list) and selection:
                self.designer_event(
                    "select",
                    {"ids": [str(item) for item in selection]},
                    operator="draft",
                )
            designer = self._designer_body_state("designer") or {}
            # 恢复即同步比对基准：下个拍仅在再有变更时重写（仅变更时写口径）
            self._draft_last_beat = int(
                (designer.get("beats") or {}).get("autosave", 0))
            self._draft_last_payload = self._draft_essence(designer)
        return {
            "ok": True,
            "recovered": True,
            "rev": rev,
            "saved_rev": saved_rev,
        }

    def note_client_seen(self) -> None:
        """任务 13（MF-7 断开兜底）：客户端活跃戳——/api 入口每次调用刷新。"""
        self._client_seen_at = time.time()

    def _draft_pending(self) -> bool:
        """任务 13：设计器有未落盘内容（autosave 拍待补——数据安全未收口）。"""
        designer = self._designer_body_state("designer") or {}
        if not str(designer.get("text") or ""):
            return False
        return self._draft_essence(designer) != self._draft_last_payload

    def auto_resume_for_pending_draft(self) -> bool:
        """任务 13（MF-7 断开兜底）：暂停中客户端已断开且草稿未收口——复泵。

        设计模式进入即暂停引擎（ui/ops.js MODES.design.pause=true），断开后
        autosave 拍随之停摆——「断开 ≤30s 自动落草稿」无法成立。仅当（暂停中
        ∧ 设计器有未落盘内容 ∧ 客户端 DRAFT_RESUME_GRACE 秒无 /api 请求）
        解除暂停：已连接客户端（浏览器遥测轮询 0.6s/2s 档）不自动复泵；显式
        暂停（设计器无未落盘内容）不受影响。复泵后落盘仍由 TimerEvent 拍驱动
        ——本检查挂在 worker 循环既有暂停唤醒里，不新增定时机制/线程/堆
        （doc A §9.12:306 唯一定时器例外不破）；xproc 同步复泵沿
        legacy_control resume 口径。
        """
        if not self.paused:
            return False
        if time.time() - self._client_seen_at < DRAFT_RESUME_GRACE:
            return False
        with self.lock:
            if not self._draft_pending():
                return False
            self.paused = False
            if self.xproc is not None:
                self.xproc.paused = False
        print("[工作台] 设计客户端已断开且草稿未收口：复泵补 autosave 拍（任务 13）")
        return True

    def legacy_control(self, payload) -> dict:
        """旧 /api/control 动作兼容垫片（ui/app.js 既有调用：
        pause/resume/step/interval）。

        v3-6 P0-3 后 /api/control 首选 ControlEvent（post_control_event），
        旧动作仍直改暂停/间隔：工作台节拍控制不在 Control 事件域——Control
        事件面向统一体 enable/disable/hot_update。未知动作 ValueError。
        """
        payload = dict(payload or {})
        action = payload.get("action")
        if "interval" in payload:
            self.set_interval(payload["interval"])
        if action == "pause":
            self.paused = True
            if self.xproc is not None:
                self.xproc.paused = True
        elif action == "resume":
            self.paused = False
            if self.xproc is not None:
                self.xproc.paused = False
        elif action == "step":
            if self.xproc is not None and self.xproc.active:
                self.xproc.step_once()
            else:
                self.step()
        else:
            raise ValueError("未知动作: %r" % (action,))
        if self.xproc is not None and self.xproc.active:
            iteration = int(self.xproc.telemetry().get("iteration") or 0)
        else:
            # 任务 6（R1）：iteration 取内部指标流聚合槽（原 self.engine.iteration）。
            iteration = int(self._engine_metrics().get("iteration") or 0)
        return {
            "ok": True,
            "paused": self.paused,
            "interval": self.interval,
            "iteration": int(iteration),
        }

    def inject_order(self, symbol: str = "600000.SH") -> dict:
        """注入一条超限目标权重订单：走真实引擎路径产出风控审计链（T6-R9）。

        构造超过风控上限的 portfolio.target 事件，经 engine.submit 后由
        风控闸门自然处理（超限→规则命中→拦截→告警）；无风控闸门时拒绝。
        """
        with self.lock:
            gate = self.engine.body_table.get("risk.gate")
            if gate is None or "portfolio.target" not in self.bus.streams():
                return {"ok": False, "error": "当前图没有风控闸门或 portfolio.target 流"}
            limit = float(getattr(gate, "max_weight", 0.3) or 0.3)
            weight = round(limit * 1.5 + 0.05, 4)
            entity_id = str(symbol or "600000.SH")
            ts = time.time()
            event = new_event(
                "Evt",
                "portfolio.target",
                entity_id,
                {
                    "id": entity_id,
                    "weight": weight,
                    "price": 10.0,
                    "phase": "inject",
                    "ts": ts,
                },
                {"body": "workbench.inject", "source": "inject_order"},
                ts=ts,
            )
            submitted = self.engine.submit("portfolio.target", event)
            return {
                "ok": bool(submitted),
                "entity_id": entity_id,
                "event_id": event.id,
                "weight": weight,
                "limit": limit,
                "ts": ts,
            }

    def pump(self) -> dict:
        """推进一帧：必要时先推进事件时间，再注入一条事件后执行一次迭代。"""
        with self.lock:
            if self.advance_step:
                self.clock.advance(self.advance_step)
            self.inject()
            # 任务 17 缺口 12（③ N4）：热点路径分配计数——本帧 iterate 净新增内存块数（Python 运行时口径，负净出计 0）
            before_blocks = sys.getallocatedblocks()
            # 任务 18 单元 1：槽变更归因基线——本帧前 trace 环形缓冲水位（换行安全）与原语计数快照
            track = self.fn_trace_enabled
            ev_base = len(self.trace.events)
            tm_base = len(self.trace.timer_logs)
            prim_prev = {k: dict(r["bodies"]) for k, r in self.fn_sampler.funcs.items()} if track else {}
            # 任务 17 缺口 3（③ F1-F3/② VU-14/15/16）：fn 调用窗口 formulas.* 采样——
            # debug-views 门控（fn_trace_enabled），生产关态零开销（CPython sys.setprofile，循缺口 12 先例）
            sampler = self.fn_sampler if track else None
            if sampler is not None:
                sys.setprofile(sampler.profile)
            try:
                frame = self.engine.iterate()
            finally:
                if sampler is not None:
                    sys.setprofile(None)
            frame["alloc"] = max(0, sys.getallocatedblocks() - before_blocks)
            self.hot_allocs.append({"iteration": int(frame.get("iteration", 0)), "alloc": int(frame["alloc"])})
            if track:
                self._track_slots(frame, prim_prev, ev_base, tm_base)
            # 任务 13（P1-13 MF-7 草稿持久化）：autosave 拍观察——designer
            # beats.autosave 增量即落设计器草稿（TimerEvent 驱动、唯一定时器
            # 堆不新增机制；变更即写、原子落盘；saved_rev 不因写盘对齐——
            # dirty 语义仍＝发布收口 designer_mark_saved）。
            self._autosave_draft_tick()
            # 任务 6（R1）：回放归档已迁 replay 体（订阅 sys.metrics 承接），
            # 此处不再调 _archive_replay；帧遥测经引擎级 MetricEvent 通道送达。
            return frame

    def step(self) -> dict:
        """暂停并只推进一帧。"""
        with self.lock:
            self.paused = True
            return self.pump()

    def set_fn_trace(self, enabled: bool) -> dict:
        """任务 17 缺口 3：开/关 fn 调用窗口 formulas.* 采样（缺口 13 debug-views 开关的服务端半）。"""
        with self.lock:
            self.fn_trace_enabled = bool(enabled)
            if not self.fn_trace_enabled:
                self.fn_sampler.reset()
            return {"ok": True, "enabled": self.fn_trace_enabled}

    # ---- 任务 18 单元 1：槽变更追踪通道（③ U2/U3/U4；① S2/S21 变更来源与最近 10 次变更）----

    @staticmethod
    def _slot_key_diff(old_slot: dict, new_slot: dict) -> list[dict]:
        """两帧六槽视图间的键级增/删/改清单（每槽至多 6 条；体量大时截断——字节差仍完整可见）。"""
        old_entries = {e["key"]: e for e in old_slot.get("entries") or []}
        new_entries = {e["key"]: e for e in new_slot.get("entries") or []}
        out: list[dict] = []
        for key in sorted(set(old_entries) | set(new_entries)):
            old = old_entries.get(key)
            new = new_entries.get(key)
            if old is None:
                op = "增"
            elif new is None:
                op = "删"
            elif old.get("summary") != new.get("summary") or old.get("bytes") != new.get("bytes"):
                op = "改"
            else:
                continue
            out.append({
                "key": key,
                "op": op,
                "old": (old or {}).get("summary", ""),
                "new": (new or {}).get("summary", ""),
                "old_bytes": int((old or {}).get("bytes", 0)),
                "new_bytes": int((new or {}).get("bytes", 0)),
            })
            if len(out) >= 6:
                break
        return out

    def _track_slots(self, frame: dict, prim_prev: dict, ev_base: int, tm_base: int) -> None:
        """每帧对比各体六槽视图：变化落 per 体 per 槽 10 条环形记录，附来源归因（fn/事件 kind/定时/原语）。"""
        iteration = int(frame.get("iteration", 0))
        wall = time.time()
        # 来源 1：本帧首见事件记录 → 每体收到的 kind 计数（trace.events 原位更新，按首见 id 归因）
        if len(self._slot_ev_seen) > 4096:
            self._slot_ev_seen = set()
        new_events = []
        for rec in self.trace.events:
            event_id = str(rec.get("id") or "")
            if event_id and event_id in self._slot_ev_seen:
                continue
            if event_id:
                self._slot_ev_seen.add(event_id)
            new_events.append(rec)
        kinds_by_body: dict[str, dict[str, int]] = {}
        for rec in new_events:
            for body_id in rec.get("bodies") or ():
                bucket = kinds_by_body.setdefault(str(body_id), {})
                kind = str(rec.get("kind") or "?")
                bucket[kind] = bucket.get(kind, 0) + 1
        # 来源 2：本帧定时器发布 → 体级 timer 标记
        timers = list(self.trace.timer_logs)
        new_timers = timers[tm_base:] if len(timers) >= tm_base else timers
        timer_bodies = {str(r.get("body_id")) for r in new_timers
                        if str(r.get("action") or "").endswith("publish")}
        # 来源 3：本帧原语（formulas.*）调用增量 → 体级 {原语名: 次数}（③ U3 原语级变更归因）
        prim_delta: dict[str, dict[str, int]] = {}
        for key, record in self.fn_sampler.funcs.items():
            name = key.rsplit(".", 1)[-1]
            # 只归因具名原语：``<listcomp>``/``<genexpr>`` 等 Python 内部帧非原语（采样器原始计数不动）
            if name.startswith("<"):
                continue
            before = prim_prev.get(key) or {}
            for body_id, count in record["bodies"].items():
                delta = int(count) - int(before.get(body_id, 0))
                if delta > 0:
                    bucket = prim_delta.setdefault(str(body_id), {})
                    bucket[name] = bucket.get(name, 0) + delta
        # 本帧运行过的体（trace.calls 尾条 iteration 匹配——同帧多体各自落账）
        ran = {
            str(body_id): q[-1]
            for body_id, q in self.trace.calls.items()
            if q and q[-1].get("iteration") == iteration
        }
        # 体遍历含复合子体递归：body_table 只含顶层体（复合体 _dispatch_fn 内联跑子体，
        # 子体不在表）；引擎单线程确定性——子体 state 变化即其 fn 本帧已运行（来源段＝子体 fn）
        def _walk(body):
            yield body
            for child in getattr(body, "children", None) or ():
                for sub in _walk(child):
                    yield sub

        bodies_seq = []
        for top in self.engine.body_table.values():
            for body in _walk(top):
                bodies_seq.append(body)
        for body in bodies_seq:
            body_id = str(body.id)
            fresh = six_slot_view(body.state)
            prev = self._slot_prev.get(body_id)
            self._slot_prev[body_id] = fresh
            if prev is None:
                continue
            log = self.slotlog.setdefault(body_id, {})
            call = ran.get(body_id)
            prims = prim_delta.get(body_id) or {}
            kinds = kinds_by_body.get(body_id) or {}
            for slot, old in zip(fresh["slots"], prev["slots"]):
                if slot["bytes"] == old["bytes"] and slot["summary"] == old["summary"]:
                    continue
                record = {
                    "iter": iteration,
                    "ts": wall,
                    "body_id": body_id,
                    "slot": slot["key"],
                    # 来源段＝本体 fn（引擎单线程：state 变化即本 fn 已运行；复合子体父 fn＝_dispatch_fn）
                    "fn": getattr(body.fn, "__name__", ""),
                    "ran": bool(call),
                    "timer": body_id in timer_bodies,
                    "kinds": kinds,
                    "prims": prims,
                    "old_bytes": int(old["bytes"]),
                    "new_bytes": int(slot["bytes"]),
                    "old_summary": old["summary"],
                    "new_summary": slot["summary"],
                    "keys": self._slot_key_diff(old, slot),
                }
                log.setdefault(slot["key"], deque(maxlen=10)).append(record)

    def slotlog_view(self, body_id: str) -> dict:
        """指定体的槽变更环形记录视图（GET /api/slotlog 数据源；graph() 保持轻载不内嵌）。"""
        with self.lock:
            log = self.slotlog.get(str(body_id)) or {}
            slots: dict[str, list] = {}
            for slot_key, queue in log.items():
                slots[slot_key] = [copy.deepcopy(r) for r in reversed(queue)]
            return {
                "body_id": str(body_id),
                "version": "v1",
                "max": 10,
                "enabled": self.fn_trace_enabled,
                "slots": slots,
            }

    def _primcall_row(self, rec: dict, body_id: str, slot_key: str, prim: str) -> dict:
        """单条原语调用行（S5 L273-278：原语名/参数摘要/影响槽/耗时）。"""
        keys = rec.get("keys") or []
        params = "；".join(
            "%s %s: %s → %s" % (k.get("op"), k.get("key"), k.get("old"), k.get("new"))
            for k in keys[:6]
        )
        # 耗时＝来源 fn 本帧 ms（原语级无独立计时通道，段级口径诚实标注）
        call_ms = None
        queue = self.trace.calls.get(body_id)
        if queue:
            for item in reversed(queue):
                if item.get("iteration") == rec.get("iter"):
                    call_ms = item.get("ms")
                    break
        return {
            "prim": prim,
            "body_id": str(body_id),
            "slot": str(slot_key),
            "iter": int(rec.get("iter") or 0),
            "ts": float(rec.get("ts") or 0.0),
            "params": params or str(rec.get("new_summary") or "")[:80],
            "old_summary": rec.get("old_summary"),
            "new_summary": rec.get("new_summary"),
            "ms": call_ms,
            "timer": bool(rec.get("timer")),
            "kinds": copy.deepcopy(rec.get("kinds") or {}),
            "fn": str(rec.get("fn") or ""),
        }

    def primcalls_view(self) -> dict:
        """全局最近 10 次原语调用（任务 18 单元 5，S5 F 类「原语调用」标签页数据源）。

        全体全槽槽变更记录摊平按 (iter, ts) 排序取尾 10：每条记录按具名原语增量逐行
        （无具名原语增量＝纯事件/定时通道，prim 留空一行诚实保留变更来源）；
        槽变更环形缓冲本身有界（每体每槽 10 条），walk 轻载。
        """
        with self.lock:
            rows: list[dict] = []
            for body_id, log in self.slotlog.items():
                for slot_key, queue in log.items():
                    for rec in queue:
                        prims = rec.get("prims") or {}
                        if prims:
                            for prim in prims:
                                rows.append(self._primcall_row(rec, body_id, slot_key, str(prim)))
                        else:
                            rows.append(self._primcall_row(rec, body_id, slot_key, ""))
            rows.sort(key=lambda r: (int(r["iter"]), float(r["ts"])))
            recent = rows[-10:]
            return {
                "version": "v1",
                "max": 10,
                "enabled": self.fn_trace_enabled,
                "rows": [copy.deepcopy(r) for r in recent],
            }

    def _body_recent_prims(self, body_id: str) -> dict:
        """体最近一帧的原语增量（cards[].five.prims——「算」段原语调用图标序列数据，S5 viz）。"""
        with self.lock:
            log = self.slotlog.get(str(body_id)) or {}
            best_iter = -1
            merged: dict[str, int] = {}
            for queue in log.values():
                for rec in reversed(queue):
                    if int(rec.get("iter") or 0) >= best_iter and (rec.get("prims") or {}):
                        if int(rec.get("iter") or 0) > best_iter:
                            best_iter = int(rec.get("iter") or 0)
                            merged = {}
                        for prim, count in (rec.get("prims") or {}).items():
                            merged[str(prim)] = merged.get(str(prim), 0) + int(count)
            return merged

    # ---- 任务 20（F-OBS-06）：滞后/跳过只读观测（trace/池台账推导，引擎零改动） ----

    _LAG_GRACE_BY_PHASE = {
        "Candidate": "admit_grace",
        "Admitted": "reside_grace",
        "Resident": "expire_seconds",
        "Leaving": "leave_grace",
    }

    @staticmethod
    def _lag_stats(values):
        """滞后样本统计（count/max/mean/last；空窗全 None 诚实呈现）。"""
        if not values:
            return {"count": 0, "max": None, "mean": None, "last": None}
        return {
            "count": len(values),
            "max": max(values),
            "mean": sum(values) / len(values),
            "last": values[-1],
        }

    def lag_view(self) -> dict:
        """任务 20（F-OBS-06）：定时器触发延迟／池生命周期转换延迟／订阅过滤跳过计数。

        只读推导（engine/sdk/formulas 零改动），三源：
        - 定时器触发延迟＝事件 ts−payload.next_ts（触发时刻−到期时刻，事件时间域；
          trace 事件环 cat=Tmr 记录，TimerEvent 由 engine/core.py _tick 构造）；
        - 池转换延迟＝逐实体相邻转换 ts 差（dwell）；timer 驱动转换滞后＝所在阶段
          驻留−宽限（admit/reside/exit 基＝阶段进入时刻 stage_ts，自环不重置非
          Resident 阶段的 stage_ts；expire 基＝入池 entered_ts，Resident 自环只动
          stage_ts 不动 entered_ts）；源＝池 recent_transitions 环形台账
          （sdk/pool.py）＋池宽限配置；
        - 订阅过滤跳过＝Σ(received−inputs)（trace 调用环，engine/core.py
          _trace_call received=过滤前/inputs=过滤后，record_call 双计数）。
        GET /api/lag 数据源；graph()/telemetry() 保持轻载不内嵌。
        """
        with self.lock:
            # (a) 定时器触发延迟
            timer_lags = []
            timer_by_kind: dict[str, list] = {}
            timer_samples = []
            for record in list(self.trace.events):
                if record.get("cat") != "Tmr":
                    continue
                envelope = record.get("envelope") or {}
                next_ts = (envelope.get("payload") or {}).get("next_ts")
                if next_ts is None:
                    continue
                lag = float(envelope.get("ts", record.get("ts") or 0.0)) - float(next_ts)
                kind = str(record.get("kind") or "")
                timer_lags.append(lag)
                timer_by_kind.setdefault(kind, []).append(lag)
                timer_samples.append(
                    {
                        "kind": kind,
                        "subject": str(record.get("subject") or ""),
                        "ts": float(record.get("ts") or 0.0),
                        "lag": lag,
                    }
                )
            # (b) 池生命周期转换延迟（任务 6 6.3#10：迭代装配体表——池体
            #     recent_transitions 为体侧台账，装配集与运行体表等价）
            pool_rows = []
            for body in self._assembly_bodies:
                body_id = body.id
                if not hasattr(body, "recent_transitions"):
                    continue
                graces = {
                    phase: float(getattr(body, attr))
                    for phase, attr in self._LAG_GRACE_BY_PHASE.items()
                    if getattr(body, attr, None) is not None
                }
                by_entity: dict[str, list] = {}
                transitions = 0
                for item in body.recent_transitions():
                    transitions += 1
                    by_entity.setdefault(str(item.get("id")), []).append(item)
                dwells = []
                lags = []
                pairs = []
                for entity_id, rows in by_entity.items():
                    rows.sort(key=lambda row: float(row.get("ts") or 0.0))
                    entered_ts = None  # 入池/重入时刻＝entered_ts（expire 到期基）
                    stage_entry = None  # 阶段进入时刻＝stage_ts（admit/reside/exit 到期基）
                    prev_ts = None
                    for cur in rows:
                        ts = float(cur.get("ts") or 0.0)
                        from_phase = str(cur.get("from") or "")
                        to_phase = str(cur.get("to") or "")
                        trigger = str(cur.get("trigger") or "")
                        if from_phase == "":
                            # 入池/重入/链入：entered_ts 重置（expire 到期基）
                            entered_ts = ts
                        lag = None
                        if (
                            trigger == "expire"
                            and from_phase == "Resident"
                            and entered_ts is not None
                        ):
                            # expire 到期基＝入池 entered_ts（非 stage_ts；
                            # Resident 自环 update/sector 只动 stage_ts 不动 entered_ts）
                            lag = ts - (entered_ts + graces.get("Resident", 0.0))
                        elif (
                            trigger in ("admit", "reside", "exit")
                            and stage_entry is not None
                            and from_phase in graces
                        ):
                            # admit/reside/exit 到期基＝from 阶段进入时刻（stage_ts）；
                            # Candidate/Admitted/Leaving 无重置 stage_ts 的自环
                            lag = ts - (stage_entry + graces[from_phase])
                        if from_phase != to_phase:
                            # 本行进入 to 阶段——滞后计算后重置 stage_ts 基点
                            stage_entry = ts
                        if lag is not None:
                            lags.append(lag)
                        if prev_ts is not None:
                            dwells.append(ts - prev_ts)
                            pairs.append(
                                {
                                    "id": entity_id,
                                    "from": from_phase,
                                    "to": to_phase,
                                    "trigger": trigger,
                                    "ts": ts,
                                    "dwell": ts - prev_ts,
                                    "lag": lag,
                                }
                            )
                        prev_ts = ts
                pool_rows.append(
                    {
                        "pool": str(body_id),
                        "window": "最近 20 条转换",
                        "transitions": transitions,
                        "graces": graces,
                        "dwell": self._lag_stats(dwells),
                        "timer_lag": self._lag_stats(lags),
                        "pairs": pairs[-8:],
                    }
                )
            # (c) 订阅过滤跳过计数
            skip_rows = []
            total_skipped = 0
            for body_id in sorted(self.trace.calls):
                rows = list(self.trace.calls.get(body_id) or [])
                if not rows:
                    continue
                received = sum(int(item.get("received") or 0) for item in rows)
                delivered = sum(int(item.get("inputs") or 0) for item in rows)
                skipped = received - delivered
                total_skipped += skipped
                latest = rows[-1]
                skip_rows.append(
                    {
                        "body": str(body_id),
                        "window_calls": len(rows),
                        "received": received,
                        "delivered": delivered,
                        "skipped": skipped,
                        "latest": {
                            "received": int(latest.get("received") or 0),
                            "delivered": int(latest.get("inputs") or 0),
                            "skipped": int(latest.get("received") or 0)
                            - int(latest.get("inputs") or 0),
                        },
                    }
                )
            return {
                "version": "v1",
                "domain": "事件时间域（跳过为纯计数）；窗口均为只读环形近窗",
                "windows": {
                    "timer": "trace 事件环近窗（cat=Tmr）",
                    "pool": "每池最近 20 条转换",
                    "skips": "每体最近 10 次调用",
                },
                "timer_trigger_lag": {
                    **self._lag_stats(timer_lags),
                    "by_kind": {
                        kind: self._lag_stats(values)
                        for kind, values in sorted(timer_by_kind.items())
                    },
                    "samples": timer_samples[-8:],
                },
                "pool_transition_lag": {
                    "pools": pool_rows,
                    "total_transitions": sum(int(row["transitions"]) for row in pool_rows),
                    "total_pairs": sum(int(row["dwell"]["count"]) for row in pool_rows),
                    "total_lag_count": sum(int(row["timer_lag"]["count"]) for row in pool_rows),
                },
                "filter_skips": {
                    "bodies": skip_rows,
                    "total_skipped": total_skipped,
                    "bodies_with_skips": sum(1 for row in skip_rows if row["skipped"] > 0),
                },
            }

    # ---- S23 双进程物理分区与失败隔离：编排入口（E2/E3） ----
    def start_xproc(self) -> dict:
        """启动双进程物理分区：校验分区表后暂停本进程引擎，交由节奏器推进。

        落盘/恢复/故障注入接口在 xproc 模式下直接拒绝（R5/R8）；
        图谱与遥测读合并快照，双分区各自持有独立引擎与订阅表。
        """
        with self.lock:
            if self.xproc is not None and self.xproc.active:
                return {"ok": True, "active": True, "already": True}
            compiled = compile_graph(self.dsl, expand=False, eliminate_pure=True)
            validate_partition_table(compiled)
            self.paused = True
            system = DualProcessSystem(
                self.dsl,
                faults=self.faults,
                advance_step=self.advance_step or 1.2,
                interval=self.interval,
                dsl_name=self.dsl_name,
            )
            self.xproc = system
            system.start()
            return {"ok": True, "active": True}

    def stop_xproc(self) -> dict:
        """停用双进程分区：join/terminate 子进程后恢复本进程引擎。"""
        with self.lock:
            system = self.xproc
            if system is None:
                return {"ok": True, "active": False, "already": True}
            result = system.stop()
            self.xproc = None
            return result

    def inject_fault(self, payload: dict) -> dict:
        """声明/更新一个叶子统一体的运行中故障（重挂装配，状态重置，R8）。"""
        body_id = str((payload or {}).get("body_id") or "")
        with self.lock:
            if not body_id:
                raise ValueError("缺少 body_id")
            if body_id not in self.engine.body_table:
                raise ValueError("统一体不存在: %s" % body_id)
            self.faults[body_id] = {
                "type": str(payload.get("type") or "raise"),
                "message": str(payload.get("message") or ""),
                "seconds": float(payload.get("seconds") or 0.05),
                "deadline_ms": float(payload.get("deadline_ms") or 30.0),
            }
            self._mount(self.dsl, self.clock, self.advance_step)
            return {"ok": True, "body_id": body_id, "fault": dict(self.faults[body_id])}

    def clear_faults(self) -> dict:
        """清除全部故障声明并重挂装配（隔离态随之复位）。"""
        with self.lock:
            if not self.faults:
                return {"ok": True, "cleared": 0}
            count = len(self.faults)
            self.faults = {}
            self._mount(self.dsl, self.clock, self.advance_step)
            return {"ok": True, "cleared": count}

    # ---- S22 持久化与监控：快照落盘/恢复 + 四指标遥测（只读写引擎既有公开通道） ----
    def _persist_skip_ids(self) -> set:
        """M10（v3-6 P0-3）：persist=off 剔除集——关闭体（含其复合子树分片）不落盘。

        递归走装配体表 _assembly_bodies（复合子树经 body.children）；modules.persist
        显式 False 才剔除，未声明（缺省开）与 TimerControlBody（无 modules 属性）
        照常落盘。任务 6（6.5 禁读集）：读取不经引擎内部——装配体表与引擎运行
        体表等价（同集同序），持久化语义不变。
        """
        skip: set = set()

        def _collect(node) -> list:
            out = [node]
            for child in getattr(node, "children", None) or []:
                out.extend(_collect(child))
            return out

        def _visit(body) -> None:
            modules = getattr(body, "modules", None)
            if isinstance(modules, dict) and modules.get("persist") is False:
                for node in _collect(body):
                    skip.add(str(getattr(node, "id", "") or ""))
                return
            for child in getattr(body, "children", None) or []:
                _visit(child)

        for body in self._assembly_bodies:
            _visit(body)
        skip.discard("")
        return skip

    def persist_snapshots(self, directory=None) -> dict:
        """把当前状态快照按 body_id 落盘，返回落盘记录（路径/大小/耗时）。

        落盘四物：parts/<body_id>.json 状态分片（store 原字节）、
        inflight.json 各流在途事件、meta.json 引擎进度与时钟、
        落盘记录本身（写入 self.last_persist 供遥测展示最近一次）。
        M10（v3-6 P0-3）：persist=off 的体（含复合子树分片）不落盘；
        M5 snapshot=off 的体本就不进 store（ids 不含），自然跳过。
        任务 16（P2-17 快照哈希）：meta["parts"] 每分片增 "sha256"（该分片
        原字节的十六进制小写 sha256）；meta 增总 "digest"（_snapshot_digest
        公式：按 body_id 排序的 "body_id:sha256" 行以 \\n 连接后整体 sha256，
        覆盖全部分片；空分片集即 sha256("")）——restore_snapshots 恢复前
        逐片校验＋总 digest 复核（缺字段的宽松口径见 restore docstring）。
        """
        with self.lock:
            target = str(directory) if directory else SNAPSHOT_DIR
            parts_dir = os.path.join(target, "parts")
            os.makedirs(parts_dir, exist_ok=True)
            skip = self._persist_skip_ids()
            # 任务 8（P8-H24）：落盘前按体实时状态刷新既有部件——帧尾消费型体
            # （view.dashboard 订阅 sys.metrics，Mtr 在引擎帧尾 _flush_metrics
            # 投递，晚于帧中 _snapshot 拍部件）部件滞后一拍，恢复将丢该拍的
            # 累计修订计数，恢复重放逐字节一致被破坏；其余体 _deliver 内完成
            # 状态更新，刷新幂等（部件字节不变）。只刷新 store 既有部件
            # （不新增），不产生 trace 快照记录（不经 engine._snapshot）。
            _existing_parts = set(self.store.ids())
            for _body in self.engine.body_table.values():
                for _part_id, _data in _body.snapshot_parts(_body.state).items():
                    if _part_id in _existing_parts:
                        self.store.put(_part_id, _data)
            records = []
            part_hashes = []
            total_bytes = 0
            started = time.perf_counter()
            for body_id in self.store.ids():
                if body_id in skip:
                    continue
                data = self.store.get(body_id) or b""
                part_path = os.path.join(parts_dir, "%s.json" % body_id)
                part_started = time.perf_counter()
                with open(part_path, "wb") as fh:
                    fh.write(data)
                records.append(
                    {
                        "body_id": body_id,
                        "path": part_path,
                        "bytes": len(data),
                        "ms": round((time.perf_counter() - part_started) * 1000.0, 3),
                    }
                )
                part_hashes.append(
                    (body_id, hashlib.sha256(data).hexdigest())
                )
                total_bytes += len(data)
            inflight = {}
            for name in self.bus.streams():
                inflight[name] = [
                    event_to_dict(event) for event in self.bus.peek(name)
                ]
            inflight_path = os.path.join(target, "inflight.json")
            with open(inflight_path, "w", encoding="utf-8") as fh:
                json.dump(inflight, fh, ensure_ascii=False, sort_keys=True)
            meta = {
                "iteration": int(self.engine.iteration),
                "next_seq": int(self.engine.next_seq),
                "now": float(self.clock.now()),
                "dsl_name": self.dsl_name,
                "advance_step": self.advance_step,
                "interval": self.interval,
                "cursor": int(self._cursor),
                "counter": int(self._counter),
                "created": time.time(),
                # 任务 4（4.4）＋任务 5（P0-1）：生命周期三装配体与设计器六体
                # 不进统一体集合口径——headless 生成模板（任务 3 冻结）不装配
                # 生命周期体/设计器六体且 restore 严格校验体集合相等；三体持久层
                # 在 definitions//audit.jsonl、六体草稿在后端 designer.state，
                # 状态分片仍随 parts 惰性透传（模板对 parts 无体集校验）。
                # 任务 12（P1-12＋12.7）：装配挂载的平台引擎体（generator）同
                # 口径排除——模板体集不含；分片仍随 parts 透传（digest 含分片）。
                "bodies": sorted(
                    body_id
                    for body_id in self.engine.body_table
                    if body_id not in self._lifecycle_body_ids
                    and body_id not in DESIGNER_BODY_IDS
                    and body_id not in PLATFORM_MOUNT_BODY_IDS
                ),
                "parts": [
                    {
                        "body_id": r["body_id"],
                        "bytes": r["bytes"],
                        # 任务 16（P2-17）：分片原字节 sha256（十六进制小写），
                        # restore 逐片校验依据；既有键只增不删
                        "sha256": dict(part_hashes)[r["body_id"]],
                    }
                    for r in records
                ],
                # 任务 16（P2-17）：总 digest——_snapshot_digest（按 body_id
                # 排序的 "body_id:sha256" 行以 \n 连接后整体 sha256）
                "digest": _snapshot_digest(part_hashes),
            }
            meta_path = os.path.join(target, "meta.json")
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False, sort_keys=True)
            result = {
                "dir": target,
                "created": meta["created"],
                "records": records,
                "total_bytes": int(total_bytes),
                "total_ms": round((time.perf_counter() - started) * 1000.0, 3),
                "iteration": meta["iteration"],
            }
            self.last_persist = result
            return result

    def shutdown(self) -> list:
        """任务 11（P11/H27/B-2，doc B:73）destroy 钩子：关闭路径逐体恰一次。

        方案 b 关闭层：持 self.lock（RLock，防御性——main() 路径 join 超时后
        worker 理论可能仍在最后一拍；可重入无死锁风险）遍历引擎体表
        （调度权威）；contract.lifecycle.destroy 真值者零参调用 body.destroy()
        （装配期 _check_lifecycle_destroy 已保证可调用）；体实例哨兵
        _lifecycle_destroy_done 防双调（成功才置位，失败体可经再次 shutdown
        重试）。per-body 异常收集不中断遍历（关闭尽力而为），本方法不抛
        （finally 路径不掩盖既有异常），错误经 stderr 打印并返回
        [(body_id, repr(exc)), …]。调用方须先停泵（main() 于 stop_event.set()
        ＋server.server_close()＋thread.join() 后调用；run_once --once 非关闭
        路径不接）。手装驻留体无 contract 属性 → 跳过，天然安全。
        """
        errors = []
        with self.lock:
            table = dict(getattr(self.engine, "body_table", None) or {})
            for body in table.values():
                lifecycle = ((getattr(body, "contract", None) or {})
                             .get("lifecycle") or {})
                if not lifecycle.get("destroy"):
                    continue
                if getattr(body, "_lifecycle_destroy_done", False):
                    continue
                body_id = str(getattr(body, "id", "") or "?")
                try:
                    body.destroy()
                    body._lifecycle_destroy_done = True
                except Exception as exc:  # 关闭尽力而为：单体失败不阻断其余体
                    errors.append((body_id, repr(exc)))
        for body_id, message in errors:
            print("[shutdown] 统一体 %s destroy 失败: %s" % (body_id, message),
                  file=sys.stderr)
        return errors

    def restore_snapshots(self, directory) -> dict:
        """从快照目录恢复：存储原字节回填 + 各体状态重播 + 时钟定位 + 堆快进 + 在途重推。

        恢复五要素（11.8/8.7）：分片字节、引擎进度、时钟时间、定时器堆（不快照，
        按注册表重建后以 pop_due 快进到恢复时刻）、在途总线事件（下一迭代交付，
        不恢复会状态发散）。装配约定：恢复目标须是与落盘时同参数新建的 System；
        /api/timer/* 人工突变不在恢复范围内。
        任务 16（P2-17 快照哈希）：恢复前逐片校验——分片 item 含 "sha256" 即逐片
        比对（不符 ValueError 点名 body_id＋期望/实际）；全部分片过后 meta 含
        "digest" 再比对总 digest（_snapshot_digest 同公式，不符 ValueError）。
        两遍原子性：第一遍只读只校验，任一不符即抛错且 System 零状态突变
        （store.put/体状态/进度/时钟/堆/在途回填全部在校验通过后才进行）。
        宽松口径（互通保持）：分片 item 缺 "sha256" 跳过该片哈希校验、meta 缺
        "digest" 跳过总校验（headless 模板快照即此无哈希形态），其余校验照旧；
        返回增 "verified_parts"（实校验通过的分片数，无哈希字段不计入）。
        """
        with self.lock:
            target = str(directory)
            meta_path = os.path.join(target, "meta.json")
            if not os.path.isfile(meta_path):
                raise FileNotFoundError("快照目录缺少 meta.json: %s" % target)
            with open(meta_path, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
            # 任务 4（4.4）＋任务 5（P0-1）：对账口径与 persist_snapshots 对称——
            # 生命周期三装配体与设计器六体不进统一体集合比较（headless 模板体集
            # 可互通；状态分片走 parts 回填）。
            # 任务 12（P1-12＋12.7）：装配挂载的平台引擎体（generator）同口径
            # 排除（PLATFORM_MOUNT_BODY_IDS——与 persist 对称）。
            bodies_now = sorted(
                body_id
                for body_id in self.engine.body_table
                if body_id not in self._lifecycle_body_ids
                and body_id not in DESIGNER_BODY_IDS
                and body_id not in PLATFORM_MOUNT_BODY_IDS
            )
            bodies_saved = sorted(meta.get("bodies") or [])
            if bodies_now != bodies_saved:
                raise ValueError(
                    "统一体集合与快照不符: %s != %s" % (bodies_saved, bodies_now)
                )
            parts_dir = os.path.join(target, "parts")
            # 任务 16（P2-17）：第一遍只读只校验——逐片哈希（item 含 "sha256"
            # 时比对原字节，不符点名 body_id）＋总 digest（meta 含 "digest" 时
            # 按同公式复核）；宽松口径：缺字段即跳过该项校验（headless 模板
            # 快照形态，互通保持）。任一不符在此抛错，System 零状态突变。
            restored_parts = []
            verified_parts = 0
            for item in meta.get("parts") or []:
                body_id = str(item["body_id"])
                part_path = os.path.join(parts_dir, "%s.json" % body_id)
                if not os.path.isfile(part_path):
                    raise FileNotFoundError("快照分片缺失: %s" % part_path)
                with open(part_path, "rb") as fh:
                    data = fh.read()
                expected = str(item.get("sha256") or "").strip().lower()
                if expected:
                    actual = hashlib.sha256(data).hexdigest()
                    if actual != expected:
                        raise ValueError(
                            "快照分片哈希不符: %s 期望 sha256 %s 实际 %s"
                            % (body_id, expected, actual)
                        )
                    verified_parts += 1
                restored_parts.append((body_id, data))
            expected_digest = str(meta.get("digest") or "").strip().lower()
            if expected_digest:
                actual_digest = _snapshot_digest(
                    (body_id, hashlib.sha256(data).hexdigest())
                    for body_id, data in restored_parts
                )
                if actual_digest != expected_digest:
                    raise ValueError(
                        "快照总 digest 不符: 期望 %s 实际 %s"
                        % (expected_digest, actual_digest)
                    )
            # 在途事件文件存在即读（存在性与解析属校验面——任何读校验失败都
            # 先于回填发生，原子性闭环；JSON 损坏同样零突变）
            inflight_path = os.path.join(target, "inflight.json")
            if not os.path.isfile(inflight_path):
                raise FileNotFoundError("快照缺少在途事件文件: %s" % inflight_path)
            with open(inflight_path, "r", encoding="utf-8") as fh:
                inflight = json.load(fh)
            # 第二遍：全部校验通过才回填（put/体状态/进度/时钟/堆/在途原子推进）
            for body_id, data in restored_parts:
                self.store.put(body_id, data)
            restored = len(restored_parts)
            for body_id, body in self.engine.body_table.items():
                data = self.store.get(body_id)
                if data is not None:
                    body.state = json.loads(data)
            self.engine.iteration = int(meta["iteration"])
            self.engine.next_seq = int(meta["next_seq"])
            self._cursor = int(meta.get("cursor", 0))
            self._counter = int(meta.get("counter", 0))
            now = float(meta["now"])
            self.clock.set_time(now)
            # 定时器堆快进：与直跑同一续订链（pop_due 返回前已续订重推），防御上限保护
            guard = 0
            while guard < 100000:
                due, _ = self.timer.pop_due(now)
                if not due:
                    break
                guard += 1
            for name, events in inflight.items():
                if name not in self.bus.streams():
                    continue
                for item in events:
                    self.engine.submit(name, event_from_dict(item))
            # v3-6 P0-3 M5/M10：不参与快照的体（snapshot=off 不进 store；
            # persist=off 未落盘）恢复后保持初值——显式列出，不再静默跳过。
            not_in_snapshot = [
                {"id": body_id, "note": "该体不参与快照，恢复后状态为初值"}
                for body_id in self.engine.body_table
                if self.store.get(body_id) is None
            ]
            return {
                "iteration": int(self.engine.iteration),
                "digest": self.store.digest(),
                "restored_parts": int(restored),
                # 任务 16（P2-17）：实校验通过的分片数（逐片 sha256 比对过的）；
                # 无哈希字段（headless 模板快照）不计入——宽松口径如实计数
                "verified_parts": int(verified_parts),
                "not_in_snapshot": not_in_snapshot,
            }

    def snapshot_tree(self) -> dict:
        """任务 17（P2-18 快照树）：当前快照状态的按父子路径节点树。

        原审核项 18（快照树形化）建议落 engine/store.py——StateStore 仅平铺
        body_id→bytes 无体图，树所需父子结构不在 store；System 持装配体表
        _assembly_bodies（任务 6 口径：与引擎运行体表等价、读取不经引擎内部），
        故树视图落 System。遍历顶层体——内置体（生命周期/设计器/平台装配）
        如实入树（快照全景视图）；复合体递归 body.children（与 sdk/composite.py
        snapshot_parts 拍平的是同一子图：树即该平铺面的按路径展开）。
        平铺存储零改动（任务 16 闭合面）：StateStore/composite.snapshot_parts/
        persist_snapshots/restore_snapshots 一律不动——树是视图非存储改写。
        节点 part_sha256 与任务 16 persist 哈希同源（store 分片原字节的
        sha256 十六进制小写）；不在 store 为 null（M5 snapshot=off 体不进
        store），bytes 同口径计 0。返回 {"roots": [节点], "total": 节点数}；
        节点 {"id", "path"（"/" 连接父子路径，顶层即 id）, "part_sha256",
        "bytes", "children"}。
        """
        def _node(body, parent_path: str) -> dict:
            body_id = str(getattr(body, "id", "") or "")
            path = body_id if not parent_path else "%s/%s" % (parent_path, body_id)
            part = self.store.get(body_id)
            return {
                "id": body_id,
                "path": path,
                "part_sha256": (
                    hashlib.sha256(part).hexdigest() if part is not None else None
                ),
                "bytes": len(part) if part is not None else 0,
                "children": [
                    _node(child, path)
                    for child in getattr(body, "children", None) or []
                ],
            }

        def _count(node: dict) -> int:
            return 1 + sum(_count(child) for child in node["children"])

        with self.lock:
            roots = [_node(body, "") for body in self._assembly_bodies]
            return {"roots": roots, "total": sum(_count(root) for root in roots)}

    def load_panel_layout(self) -> dict | None:
        """任务 19（P2-20 面板布局，doc D H22:311）：读取服务端面板布局存档。

        GET /api/layout 数据源（UI 载入链第一环；无存档/损坏/不可读返回
        None——{"layout": null} 客户端回落 localStorage，永不 500）。宽松
        读取（T16 口径）：未知键忽略、数值越界夹紧（PANEL_LAYOUT_BOUNDS）、
        类型不符跳过、dock 非法回落缺省（POST 侧才拒绝——服务端写点只有
        save_panel_layout 经校验的布局；本读侧面向历史/手改文件容错）。
        仅返回识别的键（客户端按缺省补全缺项）。
        """
        try:
            with open(self.layout_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            return None  # 损坏/不可读：无存档口径（客户端回落 localStorage→缺省）
        if not isinstance(payload, dict):
            return None
        layout: dict = {}
        for key, (low, high) in PANEL_LAYOUT_BOUNDS.items():
            value = payload.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                layout[key] = min(high, max(low, value))
        for key in PANEL_LAYOUT_BOOLEANS:
            if isinstance(payload.get(key), bool):
                layout[key] = payload[key]
        for key in ("libDock", "inspDock"):
            if payload.get(key) in PANEL_LAYOUT_DOCKS:
                layout[key] = payload[key]
        return layout

    def save_panel_layout(self, layout) -> dict:
        """任务 19（P2-20 面板布局，doc D H22:311）：保存面板布局（POST /api/layout）。

        校验口径（审核项 20）：非 JSON 对象拒绝（400）；dock 枚举非法拒绝
        （400，整单不落盘——校验即拒绝非静默改写）；数值越界夹紧到
        PANEL_LAYOUT_BOUNDS（200，clamped 明示夹紧键）；布尔类型不符跳过；
        未知键宽松跳过（T16 口径）。落盘原子 temp+rename（半文件不可见；
        _autosave_draft_tick 先例）；OSError 记错误返回 ok=False（调用方
        400；localStorage 兜底已写不阻塞 UI）。返回 {"ok", "saved", "clamped",
        "skipped"}；saved 为落盘后的布局（仅识别键）。
        """
        if not isinstance(layout, dict):
            return {"ok": False, "error": "ValueError: layout 需为 JSON 对象"}
        saved: dict = {}
        clamped: list[str] = []
        skipped: list[str] = []
        for key, (low, high) in PANEL_LAYOUT_BOUNDS.items():
            if key not in layout:
                continue
            value = layout[key]
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                skipped.append(key)  # 类型不符：宽松跳过（保留现值/缺省）
                continue
            fixed = min(high, max(low, value))
            if fixed != value:
                clamped.append(key)
            saved[key] = int(fixed) if float(fixed).is_integer() else fixed
        for key in PANEL_LAYOUT_BOOLEANS:
            if key not in layout:
                continue
            if not isinstance(layout[key], bool):
                skipped.append(key)
                continue
            saved[key] = layout[key]
        for key in ("libDock", "inspDock"):
            if key not in layout:
                continue
            if layout[key] not in PANEL_LAYOUT_DOCKS:
                return {"ok": False, "error": "ValueError: %s 需为 left/right（当前 %r）" % (key, layout[key])}
            saved[key] = layout[key]
        if not saved:
            return {"ok": False, "error": "ValueError: layout 无可识别键（libW/inspW/bottomH/libCollapsed/inspCollapsed/bottomCollapsed/libDock/inspDock）"}
        payload = dict(saved)
        payload["ts"] = time.time()
        try:
            os.makedirs(self.artifacts_dir, exist_ok=True)
            tmp_path = self.layout_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
            os.replace(tmp_path, self.layout_path)
        except OSError as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        return {"ok": True, "saved": saved, "clamped": clamped, "skipped": skipped}

    # ---- 任务 6（R1 单一数据通道）：原 _monitor_metrics/_archive_replay/
    # _replay_frame_aggs/_replay_day_date 已删除——四指标与回放归档分别由
    # telemetry（聚合 sys.monitor 槽）与 replay 体（订阅 sys.metrics）承接。----

    def _metrics_snapshot(self) -> dict:
        """绩效摘要（去掉逐点曲线，避免按日归档体积膨胀）。"""
        stats = dict(self._metrics_stats())
        stats.pop("equity_curve", None)
        stats.pop("equity_dates", None)
        return stats

    def replay_days_view(self) -> list[dict]:
        """按日下采样索引：日期、迭代区间、日内帧数。"""
        with self.lock:
            return [
                {
                    "index": int(day["index"]),
                    "date": str(day["date"]),
                    "start_iter": int(day["start_iter"]),
                    "end_iter": int(day["end_iter"]),
                    "frames": len(day["frames"]),
                }
                for day in self.replay_days
            ]

    def replay_payload(self, day_index=None) -> dict:
        """回放数据：缺省给按日时间轴（每日末帧）；指定交易日给该日细帧。"""
        with self.lock:
            days = self.replay_days_view()
            base = {
                "mode": "day_downsample",
                "total_days": len(days),
                "days": days,
                "stream_names": list(self.replay_body.state.get("stream_names") or []),
                "metrics": self._metrics_snapshot(),
                # 任务 6（R1，6.3#11）：digest 取内部指标流聚合槽（spec §1.2
                # digest=最近一次快照摘要；原 self.store.digest() 直读内部）。
                "digest": self._engine_metrics().get("digest"),
                "data_source": self.data_source(),
            }
            if day_index is None:
                base["frames"] = [
                    dict(copy.deepcopy(day["frames"][-1]), day_index=int(day["index"]),
                         date=str(day["date"]))
                    for day in self.replay_days if day["frames"]
                ]
                return base
            match = next(
                (day for day in self.replay_days if int(day["index"]) == int(day_index)),
                None,
            )
            if match is None:
                raise ValueError("回放无此交易日: %s" % day_index)
            base.update(
                {
                    "day": {
                        "index": int(match["index"]),
                        "date": str(match["date"]),
                        "start_iter": int(match["start_iter"]),
                        "end_iter": int(match["end_iter"]),
                        "frames": len(match["frames"]),
                    },
                    "frames": copy.deepcopy(match["frames"]),
                }
            )
            return base

    # ---- 只读视图 ----
    def _stream_views(self) -> list[dict]:
        """流的六元组声明 + 运行时水位/深度/背压。

        任务 6（6.3#4）：声明读编译期（compiled.streams，剔除内部指标流）；
        运行时表读 MonitorBody 流表（引擎级 MetricEvent.watermarks——
        StreamQueue.stats() 十键，引擎发布侧已剔除 sys.metrics 自身）。
        """
        payload = self._engine_metrics()
        runtime = {
            str(stats.get("stream")): dict(stats)
            for stats in payload.get("watermarks") or []
        }
        rows = []
        for spec in self.compiled.streams:
            if spec.name in INTERNAL_STREAMS:
                continue
            item = dict(runtime.get(spec.name) or {})
            item["name"] = spec.name
            item["schema"] = sorted(spec.schema)
            item["key"] = spec.key
            rows.append(item)
        return rows

    def _receive_classify(self, events) -> dict:
        """任务 17 缺口 6：收段分类——事件环近窗按体×kind/subject 计数（trace 快照一次性构建）。"""
        out: dict[str, dict] = {}
        for record in events:
            for body_id in record.get("bodies") or []:
                entry = out.setdefault(str(body_id), {"by_kind": {}, "by_subject": {}})
                kind = str(record.get("kind") or "—")
                subject = str(record.get("subject") or "—")
                entry["by_kind"][kind] = entry["by_kind"].get(kind, 0) + 1
                entry["by_subject"][subject] = entry["by_subject"].get(subject, 0) + 1
        return out

    def _five_segment_view(self, body, calls, receive) -> dict:
        """任务 17 缺口 6（S3/②VU-03/①S0·S3）：五段收/路/调/算/发可推导数据。

        裁决（tasks.md:64）：收=输入按 kind/subject 分类（事件环近窗）；路=绑定表命中
        本层 vs 子体（composite: routed/unmatched＋routes() 计数；叶子: 本层直收）；
        调=子体调用列表（叶子「无子体」）；算=函数名＋Σ最近 10 次调用耗时（仅此段可测
        ——fn 调用计时 engine/core.py:211-213；段边界无引擎通道 core.py:146 单 fn 调用）
        ＋E 槽 transition/S 槽累加（可推导槽变更）；发=产出事件数＋产出流背压（bus stats）。
        """
        recent = list(calls or [])[-10:]
        latest = recent[-1] if recent else {}
        composite = isinstance(body, CompositeBody)
        if composite:
            route = {
                "kind": "composite",
                "routed": int(body.state.get("routed", 0)),
                "unmatched": int(body.state.get("unmatched", 0)),
                "children": [
                    {"child": row["child"], "count": int(row["count"])}
                    for row in body.routes()
                ],
            }
            counts = {row["child"]: row["count"] for row in body.routes()}
            children = []
            for row in body.child_view():
                row["routes"] = counts.get(row["id"], 0)
                children.append(row)
        else:
            route = {"kind": "leaf", "local": True}
            children = None
        pool = body.pool_summary() if hasattr(body, "pool_summary") else None
        s_slot = next(
            (
                slot
                for slot in six_slot_view(body.state)["slots"]
                if slot["key"] == "S" and not slot.get("empty")
            ),
            None,
        )
        # 任务 6（6.3#5）：产出流背压读 MonitorBody 流表（引擎级 MetricEvent
        # .watermarks——引擎发布侧已剔除 sys.metrics；原 bus.stream().stats() 直读）。
        # 任务 5（5.5）：装配侧体（设计器六体）的产出流 sys.designer.bus 不入引擎
        # 水位表——「每条产出流一项」契约不缺行：查不到水位按背压 0 补齐。
        watermark = {
            str(stats.get("stream")): stats
            for stats in self._engine_metrics().get("watermarks") or []
        }
        backpressure = []
        for name in body.produce:
            stats = watermark.get(name)
            backpressure.append({
                "stream": name,
                "backpressure": int(stats["backpressure"]) if stats else 0,
            })
        return {
            "receive": {
                "iteration": int(latest.get("iteration", 0)) if latest else 0,
                "latest_received": int(latest["received"]) if latest else None,
                "latest_inputs": int(latest["inputs"]) if latest else None,
                "by_kind": dict(receive["by_kind"]) if receive else {},
                "by_subject": dict(receive["by_subject"]) if receive else {},
            },
            "route": route,
            "dispatch": {"leaf": not composite, "children": children},
            "compute": {
                "fn": getattr(body.fn, "__name__", None) or "fn",
                "recent_calls": len(recent),
                "compute_ms": round(sum(float(row.get("ms", 0.0)) for row in recent), 4),
                "e_transitions": int(pool["transitions"]) if pool else None,
                "s_summary": s_slot["summary"] if s_slot else None,
                # 任务 18 单元 5（①S5 viz L267-271）：「算」段原语调用图标序列（最近一帧原语增量）
                "prims": self._body_recent_prims(str(body.id)),
            },
            "emit": {
                "latest_outputs": int(latest["outputs"]) if latest else None,
                "recent_outputs": sum(int(row.get("outputs", 0)) for row in recent),
                "produce": list(body.produce),
                "backpressure": backpressure,
            },
        }

    def _body_view(self, body, calls, entry, receive=None) -> dict:
        """单个体视图：树、分发表、容器标注、实体状态摘要、定时与五段视图。"""
        dispatch = []
        folded = None
        children = []
        routes = []
        if isinstance(body, CompositeBody):
            folded = bool(body.folded)
            dispatch = [
                {
                    "child": rule["child"],
                    "kinds": None if rule["kinds"] is None else list(rule["kinds"]),
                    "subjects": None if rule["subjects"] is None else list(rule["subjects"]),
                }
                for rule in body.dispatch
            ]
            counts = {row["child"]: row["count"] for row in body.routes()}
            for row in body.child_view():
                row["routes"] = counts.get(row["id"], 0)
                children.append(row)
            routes = body.routes()
        entity = body.entity_summary() if hasattr(body, "entity_summary") else None
        pool = body.pool_summary() if hasattr(body, "pool_summary") else None
        state_schema = []
        if isinstance(body.state, dict):
            state_schema = sorted(key for key in body.state.keys() if key != "children")
        return {
            "id": body.id,
            "label": body.label,
            "type": getattr(body, "dsl_type", "leaf"),
            "role": getattr(body, "dsl_role", ""),
            "subscribe": list(body.subscribe),
            "produce": list(body.produce),
            # v4.0 §3：模块开关镜像（编译期 _apply_module_switches 归一后的 11 键；
            # 未声明恒 {}——默认全开，与 body.modules 同源）
            "modules": dict(getattr(body, "modules", {}) or {}),
            "state_bytes": len(body.serialize(body.state)),
            "calls": calls,
            "timer": self._timer_info(entry),
            "folded": folded,
            "dispatch": dispatch,
            "children": children,
            "routes": routes,
            "container": container_to_dict(getattr(body, "container", None)),
            "state_schema": state_schema,
            # 任务 17 缺口 1：六槽视图（U 类；声明 config/slots.py；VU-02 同源唯一产物）
            "slots": six_slot_view(body.state),
            "entity": entity,
            "pool": pool,
            "stats": body.stats() if hasattr(body, "stats") else None,
            # 任务 17 缺口 6：五段收/路/调/算/发可推导视图（S3 五小格＋BodyInspector 逐段追踪同源）
            "five": self._five_segment_view(body, calls, receive),
            # 任务 17 缺口 5：本卡调用集族形态——算段函数标签 [A]-[D] 数据源
            # （随缺口 3 通道采样：fn_trace 关态恒 {}，零标签零开销）
            "families": dict(self.fn_sampler.body_family.get(body.id) or {}),
        }

    def lint(self) -> dict:
        """结构 linter 结果（缓存；图切换后重算）。"""
        with self.lock:
            if self.lint_cache is None:
                report = lint_graph(self.compiled, dsl=self.compiled.dsl)
                report["patterns"] = pattern_summary()
                self.lint_cache = report
            return self.lint_cache

    def graph(self) -> dict:
        """图数据：列 + 卡片 + 运行中统一体树 + 流语义 + DSL 体树 + linter 摘要。"""
        with self.lock:
            snap = self.trace.snapshot()
            calls = snap["calls"]
            # 任务 5（R3-B4.2）：按体收集定时条目为列表——designer 双定时节拍
            # （autosave/autovalidate）不再被 dict 折叠掉；_timer_info 单条/多条
            # 兼容（单定时体形状逐字节不变）。
            entries: dict = {}
            for item in self.timer.entries():
                entries.setdefault(item["body"], []).append(item)
            # 任务 17 缺口 6：收段分类一次性构建（体×kind/subject），供五段视图复用
            classify = self._receive_classify(snap["events"])
            # 任务 6（6.3#8）：运行体表改读装配体表（编译期体∪守卫包装体∪基础
            # 设施体）——与引擎运行体表等价，不经引擎内部；基础设施体入 bodies
            # 列表（/api/graph.bodies 含 sys.monitor/replay/sys.timer.control）。
            bodies = [
                self._body_view(
                    body,
                    calls.get(body.id, []),
                    entries.get(body.id),
                    classify.get(body.id),
                )
                for body in self._assembly_bodies
            ]
            active = {item["id"]: item for item in bodies}

            # 运行态镜像（v2.0 §8/§11.6 应用闭环）：卡片＝当前挂载图的统一体，
            # 设计器应用/模板切换后甲板即时跟随。目录内体沿用目录元数据（业务
            # 甲板序/内容字节级不变）；目录外体（设计器自定义体等）按 TYPE_META
            # 域·角色派生卡片（域不落 11 列时按 id 前缀开列）；未挂载目录卡不再
            # 以未激活占位出现——甲板只镜像真实运行的统一体；装配基础设施体不
            # 展（sys.timer.control/sys.monitor/replay——原仅排除定时控制体，
            # 装配体表新增聚合/回放体后按 DECK_INFRA_IDS 显式排除，卡片集合不
            # 变；replay 改数据域 id 后弃 sys. 前缀过滤）。
            mounted = {body.id for body in self._assembly_bodies}
            catalog_by_id = {card["id"]: card for card in CARDS}
            column_keys = {col["key"] for col in COLUMNS}
            used_columns = []

            def _card_item(base, body_id):
                item = dict(base)
                runtime = active.get(body_id)
                item["active"] = runtime is not None
                item["state_bytes"] = runtime["state_bytes"] if runtime else 0
                item["calls"] = runtime["calls"] if runtime else []
                item["timer"] = self._timer_info(entries.get(body_id))
                item["children"] = runtime["children"] if runtime else []
                item["folded"] = runtime["folded"] if runtime else None
                item["child_count"] = len(item["children"])
                item["entity"] = runtime["entity"] if runtime else None
                item["pool"] = runtime["pool"] if runtime else None
                item["stats"] = runtime["stats"] if runtime else None
                item["container"] = runtime["container"] if runtime else None
                item["state_schema"] = runtime["state_schema"] if runtime else []
                # 任务 17 缺口 1：卡片六槽摘要区数据＝bodies[].slots 同一 six_slot_view 产物（VU-02 同源）
                item["slots"] = runtime["slots"] if runtime else None
                # 任务 17 缺口 6：卡片五段流程区数据＝bodies[].five 同源（VU-03/S0 四区之五段区）
                item["five"] = runtime["five"] if runtime else None
                # 任务 17 缺口 5：卡片算段函数族标签数据＝bodies[].families 同源（⑤/VU-13）
                item["families"] = runtime["families"] if runtime else {}
                item["kind"] = runtime["type"] if runtime else "catalog"
                # S23：分区归属（E2/R7）与健康覆盖层（E3）
                item["partition"] = PARTITION_OF.get(body_id)
                item["health"] = self.ledger.entry(body_id)
                if runtime:
                    item["subs"] = runtime["subscribe"]
                    item["prods"] = runtime["produce"]
                if item["column"] not in used_columns:
                    used_columns.append(item["column"])
                return item

            cards = [
                _card_item(card, card["id"])
                for card in CARDS
                if card["id"] in mounted
            ]
            for body in self._assembly_bodies:
                body_id = body.id
                # 任务 6（6.3#8）：卡片集合＝编译期体∪守卫包装体（排除装配基础
                # 设施体）——sys.monitor/replay 不产生卡片，甲板集合不变；replay
                # 改数据域 id 后弃前缀过滤，按 DECK_INFRA_IDS 显式排除。
                if body_id in catalog_by_id or body_id in DECK_INFRA_IDS:
                    continue
                runtime = active[body_id]
                meta = TYPE_META.get(runtime["type"], {})
                label = runtime["label"]
                role = runtime["role"] or meta.get("role") or (
                    "container" if runtime["container"] else
                    "pool" if runtime["pool"] else
                    "entity" if runtime["entity"] else
                    "operator"
                )
                shape = role if role in ("container", "pool", "entity") else "operator"
                domain = meta.get("domain")
                column = domain if domain in column_keys else (
                    body_id.split(".", 1)[0] if "." in body_id else "custom"
                )
                cards.append(_card_item(
                    {
                        "id": body_id,
                        "name": label if label and label != body_id else (meta.get("label") or body_id),
                        "column": column,
                        "role": role,
                        "shape": shape,
                        "subs": list(runtime["subscribe"]),
                        "prods": list(runtime["produce"]),
                        "desc": meta.get("desc") or "设计器挂载统一体（目录外派生卡）",
                    },
                    body_id,
                ))
            columns = [col for col in COLUMNS if col["key"] in used_columns]
            known_columns = {col["key"] for col in columns}
            for key in used_columns:
                if key not in known_columns:
                    columns.append({"key": key, "title": key})
                    known_columns.add(key)
            return {
                # 任务 6（6.3#8）：graph_version 取内部指标流聚合槽（聚合滞后一帧；
                # 首帧前回退 "v1"——引擎初始版本号，避免空载期 None）。
                "graph_version": self._engine_metrics().get("graph_version") or "v1",
                "columns": columns,
                "cards": cards,
                "bodies": bodies,
                "streams": self._stream_views(),
                "design": dsl_to_dict(self.compiled),
                "expand": self.expand_pref,
                "ports": graph_port_view(self.compiled),
                # 任务 17 缺口 8b（S22/VU-22 F 半）：函数四族注册表（静态声明＋代表函数行号运行时反射）
                "formulas": formula_registry_view(),
                # 任务 17 缺口 3（③ F1-F3/② VU-14/15/16）：formulas.* 调用采样视图（debug-views 门控；关态空表零开销）
                "fntrace": {
                    "enabled": self.fn_trace_enabled,
                    "funcs": self.fn_sampler.view(),
                },
                "partitions": {"table": PARTITION_TABLE, "routes": XPROC_ROUTES},
                # 任务 18 单元 4（②VU-17、①F7/F8，13.6/13.11）：四层加速体系＋十项清单；
                # 13.11.3 运行时结论由 config/xvalidate.py 交叉验证注入（模块级缓存，首次毫秒级）
                "accel": accel_summary(run_xvalidate()),
                # 任务 18 单元 5（②VU-05、①S5，L273-278 F 类）：最近 10 次原语调用（有界轻载）
                "primcalls": self.primcalls_view(),
                # 任务 19（F-DYN-09/10、V-DYN-01/02/06/07、V-OP-07）：场动态数值层
                # 配置视图（纯表现层，参数可调/按模式切换；回测确定性不受影响）
                "field": field_view(),
                "linter": {
                    "errors": int(self.lint()["summary"]["errors"]),
                    "warnings": int(self.lint()["summary"]["warnings"]),
                },
            }

    @staticmethod
    def _timer_info(entry) -> dict | None:
        """把定时条目裁剪为卡片/统一体展示所需字段。

        任务 5（R3-B4.2）：单条目 → {kind, next, interval, end_time}（单定时体
        逐字节不变）；多条目（designer 双定时节拍）→ 主字段取首条 + ``entries``
        全量行（每行含 body/kind/next/interval/end_time）——bodies 元素无
        ``timers`` 复数字段，过滤用 ``id``。
        """
        if not entry:
            return None
        items = entry if isinstance(entry, list) else [entry]
        rows = sorted(
            (
                {
                    "body": item["body"],
                    "kind": item["kind"],
                    "next": item["next"],
                    "interval": item["interval"],
                    "end_time": item["end_time"],
                }
                for item in items
            ),
            key=lambda row: str(row["kind"]),
        )
        primary = rows[0]
        if len(rows) == 1:
            return {
                "kind": primary["kind"],
                "next": primary["next"],
                "interval": primary["interval"],
                "end_time": primary["end_time"],
            }
        return {
            "kind": primary["kind"],
            "next": primary["next"],
            "interval": primary["interval"],
            "end_time": primary["end_time"],
            "entries": rows,
        }

    def telemetry(self) -> dict:
        """遥测数据（任务 6 R1 单一数据通道）：追踪旁路 + 指标流聚合 + 装配体表。

        引擎级计数（迭代/图版本/存储摘要/水位/背压/时间基准）改读 sys.monitor
        聚合的引擎级 MetricEvent 载荷（最多滞后一帧）；路由/实体/池/审计迭代
        装配体表；事件环与订阅表过滤内部指标流（R1：遥测输出不见 sys.metrics）。
        """
        with self.lock:
            data = self.trace.snapshot()
            # 任务 17 缺口 12（③ N4）：把热点路径分配计数叠加进帧快照（trace 本体无此键，引擎零改动）
            hot_alloc = {int(item["iteration"]): int(item["alloc"]) for item in self.hot_allocs}
            for frame in data.get("frames", []):
                alloc = hot_alloc.get(int(frame.get("iteration", -1)))
                if alloc is not None:
                    frame["alloc"] = alloc
            # 任务 6（R1）：事件环过滤内部指标流记录；订阅表剔除内部流键
            # （sys.metrics → [sys.monitor, replay] 不外泄）。
            data["events"] = [
                record
                for record in data.get("events", [])
                if record.get("stream") not in INTERNAL_STREAMS
            ]
            data["subscriptions"] = {
                name: list(sinks)
                for name, sinks in (data.get("subscriptions") or {}).items()
                if name not in INTERNAL_STREAMS
            }
            # 任务 6（R1）：引擎级载荷——十键 MetricEvent（§1.2）聚合槽。
            payload = self._engine_metrics()
            # 定时器视图重建：now/heap_size 取引擎载荷；entries/log 读定时器与
            # trace 台账（timer.entries/timer_log 非 6.5 禁读项）。
            timers = {
                # 任务 6（R1）：now 走引擎载荷；未泵载荷为空时回退时钟，
                # 保证 float 类型不缺省（runtime/partition 合并遥测强转）。
                "now": (
                    payload.get("now")
                    if payload.get("now") is not None
                    else self.clock.now()
                ),
                "entries": self.timer.entries(),
                "heap_size": int(payload.get("timer_entries") or 0),
                "log": list(self.trace.timer_log()),
            }
            routes = []
            recent = []
            entity_stores = {}
            pools = {}
            audit_records = []
            audit_blocked = 0
            audit_alerts = 0
            for body in self._assembly_bodies:
                body_id = body.id
                if isinstance(body, CompositeBody):
                    routes.extend(body.routes())
                    recent.extend(body.recent_routes())
                if hasattr(body, "entity_summary"):
                    entity_stores[body_id] = body.entity_summary()
                if hasattr(body, "pool_summary"):
                    summary = body.pool_summary()
                    summary["recent_transitions"] = body.recent_transitions()
                    summary["recent_alerts"] = body.recent_alerts()
                    pools[body_id] = summary
                if hasattr(body, "audit_records"):
                    audit_records.extend(body.audit_records())
                    body_stats = body.stats() if hasattr(body, "stats") else {}
                    audit_blocked += int(body_stats.get("blocked", 0) or 0)
                    audit_alerts += int(body_stats.get("alerts", 0) or 0)
            # 审计记录按时间排序后取最新 200 条（时间升序，最新在末尾）
            audit_records.sort(
                key=lambda record: (
                    float(record.get("ts", 0.0)),
                    str(record.get("event_id", "")),
                )
            )
            # 任务 6（S22 四指标并入遥测，原 _monitor_metrics 删除）：
            # 队列水位＝引擎水位流表深度和；定时器堆＝载荷 timer_entries
            # （有效注册数口径——原 snapshot_now().heap_size 为裸堆长，仅
            # 含未清理的取消项时偏大，常态等价）；递归深度＝装配体表体树深；
            # 快照树＝装配体表（含复合子体递归）非空快照部件体数——稳定
            # body-id 部件键 + snapshot_every=1 下与 store.ids() 逐项相等。
            queue_level = 0
            for stats in payload.get("watermarks") or []:
                queue_level += int(stats.get("depth", 0) or 0)
            # 偏差#19：sys.metrics 不在载荷水位表（MF-R4-6 引擎侧自排除），
            # 其在队深度由「累计推送 − sys.monitor 已收」推导补齐——Latest-64
            # 每帧排空、丢弃恒 0，与旧 Σ 全流 bus.watermarks() 口径逐值相等
            # （tests/test_m6.py MonitorMetricsTests 跨检不 Edit 即绿）。
            queue_level += max(
                0,
                int((payload.get("stream_pushed") or {}).get(METRICS_STREAM) or 0)
                - int(self.monitor_body.state.get("received") or 0),
            )

            def _body_depth(body) -> int:
                children = getattr(body, "children", None) or []
                if not children:
                    return 1
                return 1 + max(_body_depth(child) for child in children)

            def _count_snapshot_parts(body) -> int:
                count = 0
                parts = getattr(body, "snapshot_parts", None)
                if parts:
                    part_dict = parts(body.state) if callable(parts) else parts
                    if part_dict:
                        count += 1
                for child in getattr(body, "children", None) or []:
                    count += _count_snapshot_parts(child)
                return count

            recursion_depth = 0
            snapshot_tree = 0
            for body in self._assembly_bodies:
                recursion_depth = max(recursion_depth, _body_depth(body))
                snapshot_tree += _count_snapshot_parts(body)
            data.update(
                {
                    "iteration": int(payload.get("iteration") or 0),
                    "graph_version": payload.get("graph_version") or "v1",
                    "control_events": int(self.monitor_body.state.get("control_events") or 0),
                    "paused": self.paused,
                    "interval": self.interval,
                    "backpressure": int(payload.get("backpressure") or 0),
                    "watermarks": [
                        dict(stats) for stats in (payload.get("watermarks") or [])
                    ],
                    "store_bytes": int(payload.get("store_bytes") or 0),
                    # 未泵（0 帧遥测）载荷为空时回退空串，保持 str 类型。
                    "digest": payload.get("digest") or "",
                    "monitor": {
                        "queue_level": int(queue_level),
                        "timer_heap": int(payload.get("timer_entries") or 0),
                        "recursion_depth": int(recursion_depth),
                        "snapshot_tree": int(snapshot_tree),
                        "snapshot_bytes": int(payload.get("store_bytes") or 0),
                    },
                    "health": self.ledger.summary(),
                    "persist": dict(self.last_persist),
                    "time_source": self.time_source,
                    # 任务 6（R1）：now 走引擎载荷；未泵回退时钟保 float 不缺省
                    # （runtime/partition._partition_summary 对其强转 float）。
                    "now": (
                        payload.get("now")
                        if payload.get("now") is not None
                        else self.clock.now()
                    ),
                    "timer_entries": int(payload.get("timer_entries") or 0),
                    "timer_log": list(self.trace.timer_log()),
                    "timers": timers,
                    "routes": routes,
                    "recent_routes": recent[-20:],
                    "entity_stores": entity_stores,
                    "pools": pools,
                    "audit": {
                        "records": audit_records[-200:],
                        "blocked": audit_blocked,
                        "alerts": audit_alerts,
                    },
                    "refactors": list(self.refactors[-10:]),
                    "expand": self.expand_pref,
                    "dsl_name": self.dsl_name,
                    "data_source": self.data_source(),
                    "jobs": {
                        "backtest": self.last_backtest,
                        "tests": self.last_tests,
                    },
                    "backtest": {
                        "metrics": self._metrics_stats(),
                        # 任务 6（R1）：事件计数改读引擎载荷 stream_pushed
                        # （剔除内部指标流；原 bus.streams()+stats() 直读）。
                        "events": {
                            str(name): int(count or 0)
                            for name, count in (payload.get("stream_pushed") or {}).items()
                            if name not in INTERNAL_STREAMS
                        },
                    },
                    "strategy": self._strategy_summary(),
                    "replay": {
                        "mode": "day_downsample",
                        "total_days": len(self.replay_days),
                        "frames": sum(len(day["frames"]) for day in self.replay_days),
                    },
                }
            )
            return data

    def data_source(self) -> dict:
        """行情源只读摘要（任务 6 6.3#6：改读 SourceSummaryEvent 聚合槽）。

        载荷 = 行情源 stats ∪ meta 四字段（label/tdx_dir/csv_path/requested_
        start/requested_end），平铺形状与旧直读 body.stats()+meta 一致；
        数据由 sys.monitor 聚合，最多滞后一帧。
        """
        state = getattr(self, "monitor_body", None)
        payload = (state.state.get("data_source") if state else None) or {}
        stats = dict(payload.get("stats") or {})
        meta = dict(payload.get("meta") or {})
        return {**stats, **meta}

    def _metrics_stats(self) -> dict:
        """绩效摘要（任务 6 6.3#7：MetricEvent{source:"metrics.performance"} 聚合槽）。"""
        state = getattr(self, "monitor_body", None)
        payload = (state.state.get("metrics_performance") if state else None) or {}
        return dict(payload.get("stats") or {})

    def _strategy_summary(self) -> dict:
        """当前工作图的策略口径：只读 DSL 参数，不触碰引擎状态。"""
        bodies = {
            str(node.get("id")): node
            for node in self.dsl.get("bodies") or []
            if isinstance(node, dict)
        }
        signal = bodies.get("signal.threshold") or {}
        params = signal.get("params") or {}
        source = (bodies.get("data.market_source") or {}).get("params") or {}
        intent = (bodies.get("order.intent_gen") or {}).get("params") or {}
        book = (bodies.get("position.book") or {}).get("params") or {}
        return {
            "name": str(signal.get("type") or ""),
            "fast": params.get("fast"),
            "slow": params.get("slow"),
            "notional": intent.get("notional", params.get("notional")),
            "cash": book.get("cash", params.get("cash")),
            "symbols": list(source.get("symbols") or []),
            "start": source.get("start"),
            "end": source.get("end"),
        }

    @staticmethod
    def _subscription_map(bodies) -> dict:
        """把统一体列表编译为订阅表（不实例化引擎，仅用于差异预览）。"""
        subs: dict[str, list] = {}
        for body in bodies:
            for name in body.subscribe:
                subs.setdefault(name, []).append(body.id)
        return subs

    def expand_config(self, expand: bool) -> dict:
        """运行中切换折叠/展开：迁移 state 与定时，在批次边界应用新图。"""
        expand = bool(expand)
        target = compile_graph(self.dsl, expand=expand)
        with self.lock:
            # 1) 补齐目标配置中出现、但总线尚未注册的流
            for spec in target.streams:
                try:
                    self.bus.stream(spec.name)
                except KeyError:
                    self.bus.add_stream(spec)
            # 2) 规划 state 与定时迁移（控制体在切换时同步保留）
            # 任务 6（R1）：基础设施体（sys.monitor/replay）随切换全程驻留——
            # 否则切换后内部指标流失去订阅者，遥测/回放通道断流。
            action = "expand" if expand else "fold"
            before_ids = [body.id for body in self.compiled.bodies]
            before_subs = self._subscription_map(self.compiled.bodies)
            # 任务 4（4.4）：生命周期三装配体与基础设施体同口径——切换全程驻留
            # （RegistryBody/GateBody/AuditBody 卸载即断定义库唯一写者/发布门禁/
            # 审计链，且 lifecycle 排空会因事件无消费者失控）。
            # 任务 5（P0-1）：设计器六体同口径驻留（默认 demo 服务 /api/graph
            # 必见 designer；六体 id 对称于 LIFECYCLE_INFRA_IDS 让位清单，
            # target.bodies 不含六体——DSL 单例契约防重复）。
            staged_bodies = target.bodies + [
                self.control_body,
                self.monitor_body,
                self.replay_body,
                self.registry_body,
                self.gate_body,
                self.audit_body,
            ] + self._designer_bodies
            plan = migrate_switch(
                self.engine.body_table,
                staged_bodies,
                self.timer.entries(),
                action,
            )
            # 3) 批次边界切换：先暂存，再应用
            self._switch_seq += 1
            version = "v1-x%d" % self._switch_seq
            self.engine.stage_graph(
                staged_bodies,
                version,
                seed_states=plan["seed_states"],
            )
            self.engine.apply_graph_version(version)
            # 4) 定时迁移：先取消后注册，注册的 end_time None 表示无限
            for body_id, kind in plan["cancel"]:
                self.timer_client.cancel(body_id, kind)
            for reg in plan["register"]:
                self.timer_client.register(
                    reg["body_id"], reg["kind"], reg["interval"], None
                )
            # 5) 保存新配置与迁移记录；任务 6（6.3#8）：装配体表与业务体
            #    指标旁路随切换重建（新编译体未包装，装配侧补包）。
            self.compiled = target
            self._assembly_bodies = staged_bodies
            self._wire_business_metrics()
            self.expand_pref = expand
            self.lint_cache = None
            record = plan["record"]
            record["version"] = version
            record["ts"] = time.time()
            self.refactors.append(record)
            path = write_record(record)
            after_ids = [body.id for body in target.bodies]
        return {
            "ok": True,
            "applied": True,
            "expand": expand,
            "version": version,
            "record": record,
            "record_path": path,
            "before": {"bodies": before_ids, "subscriptions": before_subs},
            "after": {
                "bodies": after_ids,
                "subscriptions": self._subscription_map(target.bodies),
            },
            "diff": {
                "added_bodies": record["bodies"]["added"],
                "removed_bodies": record["bodies"]["removed"],
                "subscriptions": record["subscription_migration"]["stream"],
            },
        }


def _source_day_date(body, index: int) -> str:
    """从行情源的日分组取该日日期；合成行情无日期时留空（原 _replay_day_date 逻辑）。"""
    groups = getattr(body, "csv_groups", None) or []
    if 1 <= index <= len(groups) and groups[index - 1]:
        return str(groups[index - 1][0].get("date") or "")
    return ""


def _wire_source_metrics(bus, body, stream: str) -> None:
    """行情源 fn 包装：每轮直推 SourceProgressEvent + SourceSummaryEvent。

    装配侧包装在守卫之外层（wrap 守卫包装体的 fn）：守卫抑制帧仍发进度——与
    原 _archive_replay 读 state 的逐帧语义一致。日期取 csv_groups 日分组。
    """
    if getattr(body, "_metrics_wired", False):
        return
    original = body.fn

    def wrapped(state, events):
        new_state, outputs = original(state, events)
        source = new_state if isinstance(new_state, dict) else state
        index = int(source.get("index", 0) or 0)
        bus.push(
            stream,
            new_event(
                "Evt",
                "Mtr",
                "data.market_source",
                {
                    "source": "data.market_source",
                    "metric": "progress",
                    "index": index,
                    "date": _source_day_date(body, index),
                    "exhausted": bool(source.get("exhausted", False)),
                },
            ),
        )
        stats = body.stats() if hasattr(body, "stats") else {}
        meta = dict(getattr(body, "meta", {}) or {})
        bus.push(
            stream,
            new_event(
                "Evt",
                "Mtr",
                "data.market_source",
                {
                    "source": "data.market_source",
                    "metric": "summary",
                    "stats": dict(stats),
                    "meta": {
                        "label": str(meta.get("label") or ""),
                        "tdx_dir": str(meta.get("tdx_dir") or ""),
                        "csv_path": str(meta.get("csv_path") or ""),
                        "requested_start": str(meta.get("requested_start") or ""),
                        "requested_end": str(meta.get("requested_end") or ""),
                    },
                },
            ),
        )
        return (new_state, outputs)

    body.fn = wrapped
    body._metrics_wired = True


def _wire_perf_metrics(bus, body, stream: str) -> None:
    """绩效体 fn 包装：每轮直推绩效摘要 MetricEvent（source=metrics.performance）。"""
    if getattr(body, "_metrics_wired", False):
        return
    original = body.fn

    def wrapped(state, events):
        new_state, outputs = original(state, events)
        stats = body.stats() if hasattr(body, "stats") else {}
        bus.push(
            stream,
            new_event(
                "Evt",
                "Mtr",
                "metrics.performance",
                {
                    "source": "metrics.performance",
                    "metric": "summary",
                    "stats": dict(stats),
                },
            ),
        )
        return (new_state, outputs)

    body.fn = wrapped
    body._metrics_wired = True


def worker(system: System, stop_event: threading.Event) -> None:
    """后台守护线程：未暂停时按间隔推进引擎。"""
    while not stop_event.is_set():
        if system.paused:
            # 任务 13（MF-7 断开兜底）：暂停唤醒内检查——客户端断开且草稿
            # 未收口则复泵（autosave 拍由 TimerEvent 驱动补写）；幂等，已
            # 连接/无待补均静默跳过。
            try:
                system.auto_resume_for_pending_draft()
            except Exception as exc:  # 兜底失败不终止工作台
                system.latest_error = "%s: %s" % (type(exc).__name__, exc)
            time.sleep(system.interval)
            continue
        try:
            system.pump()
        except Exception as exc:  # 引擎异常只记录，不终止工作台
            system.latest_error = "%s: %s" % (type(exc).__name__, exc)
        time.sleep(system.interval)


class WorkbenchHandler(BaseHTTPRequestHandler):
    """HTTP 路由：静态资源 + 图/遥测/控制/注入/定时器 JSON 接口。"""

    server_version = "UnifiedBodyWorkbench/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 静默访问日志
        return None

    @property
    def system(self) -> System:
        return self.server.system

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_DELETE(self):
        # 任务 4（4.5）：REST DELETE /api/definitions/{id}（≡ archive_definition）
        # 派发方法缺失则 BaseHTTPRequestHandler 对真实 HTTP DELETE 应 501。
        self._dispatch("DELETE")

    def _dispatch(self, method: str):
        path = unquote(urlsplit(self.path).path)
        try:
            if path.startswith("/api/"):
                self._api(method, path)
            elif method == "GET":
                self._static(path)
            else:
                self._json(404, {"error": "未知路径: %s" % path})
        except Exception as exc:
            self._json(500, {"error": "%s: %s" % (type(exc).__name__, exc)})

    def _api(self, method: str, path: str):
        system = self.system
        # 任务 13（MF-7 断开兜底）：客户端活跃戳——所有 /api 请求刷新；
        # worker 暂停分支据此判「已断开」（DRAFT_RESUME_GRACE 宽限）。
        system.note_client_seen()
        # ---- 任务 4（P0-6 生命周期）：定义库 REST（写路径唯一经 sys.lifecycle） ----
        if path == "/api/definitions" and method == "GET":
            # 定义索引（registry 镜像落盘口径；任务 4.5）
            self._json(200, system.definition_index())
        elif path == "/api/definitions" and method == "POST":
            # 新建定义（create_definition → createDefinition；任务 4.5 链路）
            payload = self._read_json()
            status, body = system.definition_http(
                "create_definition",
                {"definition": payload.get("definition") or {}},
                operator=str(payload.get("operator") or "workbench"),
            )
            self._json(status, body)
        elif path.startswith("/api/definitions/"):
            # /api/definitions/{id}[/{validate|test|generate|publish|restore}]（任务 4.5）
            self._definitions_api(method, path)
        elif path.startswith("/api/collab/"):
            # 任务 3（v3-7 P3/H33 协作）：任务/变更集/锁定/批注 REST（写路径
            # 唯一经 sys.collab——collab_action 持锁排空）。
            self._collab_api(method, path)
        elif path == "/api/ai/tools" and method == "GET":
            # 任务 12（12.1 工具面）：AI 白名单枚举（十一工具；count 恒 11，
            # doc C §7.1:267-278）＋网关调用计数（只读投影）。
            self._json(200, system.ai_gateway_view())
        elif path.startswith("/api/ai/tools/") and method == "POST":
            # 任务 12（12.1/12.2 工具面）：白名单工具调用（结构化表单→JSON
            # payload；只读/提案四类）。写路径唯一——提案采纳走既有
            # PATCH /api/definitions/{id}（operator=ai_gateway 审计留痕）。
            name = path[len("/api/ai/tools/"):]
            payload = self._read_json()
            status, body = system.ai_tool_http(
                name,
                payload.get("payload") if isinstance(payload, dict) else None,
                operator=str(
                    (payload or {}).get("operator") or "ai_gateway"
                ),
            )
            self._json(status, body)
        elif path == "/api/designer/event" and method == "POST":
            # 任务 4.5＋任务 5（P0-1）统一入口分类：生命周期 kind →
            # definition_http（sys.lifecycle 链，任务 4 行为不变）；UI 编辑 kind
            # → designer_event（sys.designer.bus 链，六体事件链）；未知 kind 400。
            payload = self._read_json()
            kind = str(payload.get("kind") or "")
            if kind in LIFECYCLE_ACTIONS:
                status, body = system.definition_http(
                    kind,
                    dict(payload.get("payload") or {}),
                    operator=str(payload.get("operator") or "workbench"),
                )
            elif kind in DESIGNER_UI_KINDS:
                try:
                    body = system.designer_event(
                        kind,
                        dict(payload.get("payload") or {}),
                        operator=str(payload.get("operator") or "workbench"),
                    )
                    status = 200
                except ValueError as exc:
                    status, body = 400, {
                        "ok": False,
                        "kind": kind,
                        "error": str(exc),
                        "error_kind": "validation",
                    }
            else:
                status, body = 400, {
                    "ok": False,
                    "kind": kind,
                    "error": "未知设计器动作 %r（生命周期: %s；UI 编辑: %s）"
                    % (kind, ", ".join(LIFECYCLE_ACTIONS), ", ".join(sorted(DESIGNER_UI_KINDS))),
                    "error_kind": "validation",
                }
            self._json(status, body)
        elif path == "/api/designer/render" and method == "GET":
            # 任务 5（5.5.3）：设计器渲染快照（renderer 物化镜像；只读）
            self._json(200, system.designer_render())
        elif path == "/api/graph" and method == "GET":
            self._json(200, system.graph())
        elif path == "/api/audit" and method == "GET":
            # 任务 11（P1-11 审查+diff+审计+协作）：审计时间线只读出口（doc D
            # §3.12:199；H19 底部面板审计类目数据面）。audit.jsonl 唯一写者
            # 仍为 AuditBody（bodies/audit.py）——本端点零写零读盘（体尾缓存）。
            # v3-7 任务 6（P6/H15）：六参流式过滤（doc D:202-204）——
            # since/until/actor/ai/definition_id/op 任一出现即走 audit_timeline
            # （流式读 audit.jsonl，保序过滤＋六要素投影＋三类跳转目标）；
            # 无过滤参数保持既有 audit_view 应答（向后兼容，UI 旧调用不断）。
            query = parse_qs(urlsplit(self.path).query)
            try:
                limit = int(str((query.get("limit") or ["50"])[0]).strip())
            except ValueError:
                limit = 50

            def _audit_param(name):
                return str((query.get(name) or [""])[0]).strip()

            since_s = _audit_param("since")
            until_s = _audit_param("until")
            actor_s = _audit_param("actor")
            ai_s = _audit_param("ai")
            defid_s = _audit_param("definition_id")
            op_s = _audit_param("op")
            if any([since_s, until_s, actor_s, ai_s, defid_s, op_s]):
                ai_value = None
                if ai_s:
                    norm = ai_s.lower()
                    if norm not in ("true", "1", "false", "0"):
                        self._json(400, {
                            "ok": False,
                            "error_kind": "validation",
                            "error": "ai 必须是 true/false（1/0 同义）",
                        })
                        return
                    ai_value = norm in ("true", "1")
                try:
                    body = system.audit_timeline(
                        since=since_s or None,
                        until=until_s or None,
                        actor=actor_s or None,
                        ai=ai_value,
                        definition_id=defid_s or None,
                        op=op_s or None,
                        limit=limit,
                    )
                except ValueError as exc:  # since/until 归一失败
                    self._json(400, {
                        "ok": False,
                        "error_kind": "validation",
                        "error": str(exc),
                    })
                    return
                self._json(200, body)
            else:
                self._json(200, system.audit_view(limit))
        elif path == "/api/search" and method == "GET":
            # v3-7 任务 7（P7/H18）全局搜索（doc D:307「全局搜索可定位统一体/
            # 流/事件/问题/产物」）：GET /api/search?q=<词>——五类聚合只读出口，
            # 组键恒在（空查询/无命中返空列表不报错）；每条命中带跳转目标（口径
            # 同任务 6）。零写零审计（search_all 纯读 definition_store）。
            query = parse_qs(urlsplit(self.path).query)
            q_value = str((query.get("q") or [""])[0])
            try:
                search_limit = int(str((query.get("limit") or ["20"])[0]).strip())
            except ValueError:
                search_limit = 20
            self._json(200, system.search_all(q_value, limit=search_limit))
        elif path == "/api/snapshot" and method == "GET":
            query = parse_qs(urlsplit(self.path).query)
            body_id = str((query.get("id") or [""])[0])
            data = system.store.get(body_id)
            if data is None:
                self._json(404, {"error": "无快照: %s" % body_id})
            else:
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    text = None
                self._json(
                    200,
                    {
                        "id": body_id,
                        "bytes": len(data),
                        "digest": hashlib.sha256(data).hexdigest(),
                        "text": text,
                        "hex": data[:2048].hex(),
                    },
                )
        elif path == "/api/telemetry" and method == "GET":
            if system.xproc is not None and system.xproc.active:
                self._json(200, system.xproc.telemetry())
            else:
                self._json(200, system.telemetry())
        elif path == "/api/replay" and method == "GET":
            query = parse_qs(urlsplit(self.path).query)
            raw_day = str((query.get("day") or [""])[0]).strip()
            try:
                payload = system.replay_payload(int(raw_day) if raw_day else None)
            except ValueError as exc:
                self._json(404, {"error": str(exc)})
                return
            self._json(200, payload)
        elif path == "/api/linter" and method == "GET":
            self._json(200, system.lint())
        elif path == "/api/slotlog" and method == "GET":
            # 任务 18 单元 1（③ U2/U3/U4）：体级槽变更环形记录——最近 10 次变更/来源原语/旧新摘要
            query = parse_qs(urlsplit(self.path).query)
            body_id = str((query.get("body") or [""])[0])
            if not body_id:
                self._json(400, {"error": "缺少 body 查询参数"})
            else:
                self._json(200, system.slotlog_view(body_id))
        elif path == "/api/lag" and method == "GET":
            # 任务 20（F-OBS-06）：三类滞后/跳过只读观测（trace/池台账推导，引擎零改动）
            self._json(200, system.lag_view())
        elif path == "/api/graph/expand" and method == "POST":
            payload = self._read_json()
            self._json(200, system.expand_config(payload.get("expand", False)))
        elif path == "/api/fntrace" and method == "POST":
            payload = self._read_json()
            # 任务 17 缺口 3（③ F1-F3/② VU-14/15/16）：debug-views 开关联动采样器开关
            self._json(200, system.set_fn_trace(payload.get("enabled", False)))
        elif path == "/api/control" and method == "POST":
            # v3-6 P0-3 M11：/api/control 首选 ControlEvent（post_control_event
            # → sys.control 流，enable/disable/hot_update）；旧动作（pause/resume/
            # step/interval，ui/app.js 既有调用）经 System.legacy_control 兼容垫片。
            # 分支不再直改 system.paused/interval（MF-R3-2 AST 断言保障）。
            payload = self._read_json()
            action = payload.get("action")
            if action in CONTROL_ACTIONS:
                try:
                    result = system.post_control_event(
                        payload.get("target"),
                        action,
                        payload.get("payload"),
                        payload.get("expectedVersion"),
                    )
                except ValueError as exc:
                    self._json(400, {"error": str(exc)})
                else:
                    self._json(200, result)
            else:
                try:
                    self._json(200, system.legacy_control(payload))
                except ValueError as exc:
                    self._json(400, {"error": str(exc)})
        elif path == "/api/inject" and method == "POST":
            payload = self._read_json()
            subject = payload.get("subject")
            n = int(payload.get("n", 0))
            accepted = system.inject(subject=subject, n=n)
            # 任务 6（6.3#12 MF-R3-2）：流 stats 改读 sys.monitor 聚合的引擎
            # 水位流表（原 bus.stream("demo.in").stats() 直读总线内部；深度
            # 最多滞后一帧——R1 通道化读取的既定口径）。
            watermark = next(
                (
                    stats
                    for stats in system._engine_metrics().get("watermarks") or []
                    if stats.get("stream") == "demo.in"
                ),
                None,
            )
            depth = int(watermark["depth"]) if watermark else 0
            self._json(
                200,
                {
                    "ok": True,
                    "accepted": accepted,
                    "depth": depth,
                },
            )
        elif path == "/api/event" and method == "POST":
            payload = self._read_json()
            try:
                result = system.submit_event(
                    str(payload.get("stream") or ""),
                    str(payload.get("kind") or ""),
                    subject=str(payload.get("subject") or ""),
                    payload=payload.get("payload") or {},
                    meta=payload.get("meta") or {},
                    cat=str(payload.get("cat") or "Evt"),
                )
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
            else:
                self._json(200, result)
        elif path == "/api/timer/register" and method == "POST":
            payload = self._read_json()
            entry = system.timer_client.register(
                payload.get("body_id"),
                payload.get("kind", "clock.tick"),
                float(payload.get("interval", 1.0)),
                payload.get("end_time"),
            )
            self._json(
                200,
                {
                    "ok": True,
                    "entry": {
                        "body": entry.body_id,
                        "kind": entry.kind,
                        "next": entry.next_ts,
                        "interval": entry.interval,
                        "end_time": entry.end_time,
                        "seq": entry.seq,
                    },
                },
            )
        elif path == "/api/timer/cancel" and method == "POST":
            payload = self._read_json()
            ok = system.timer_client.cancel(
                payload.get("body_id"), payload.get("kind", "clock.tick")
            )
            self._json(200, {"ok": bool(ok), "cancelled": bool(ok)})
        elif path == "/api/persist" and method == "POST":
            if system.xproc is not None and system.xproc.active:
                self._json(400, {"error": "xproc 模式不支持"})
                return
            payload = self._read_json()
            try:
                self._json(200, system.persist_snapshots(payload.get("dir")))
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/restore" and method == "POST":
            if system.xproc is not None and system.xproc.active:
                self._json(400, {"error": "xproc 模式不支持"})
                return
            payload = self._read_json()
            directory = payload.get("dir")
            if not directory:
                self._json(400, {"error": "ValueError: restore 需要 dir 参数"})
                return
            try:
                self._json(200, system.restore_snapshots(directory))
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/data/probe" and method == "GET":
            self._json(200, system.probe_data())
        elif path == "/api/data/import" and method == "POST":
            self._import_data(system, self._read_json())
        elif path == "/api/dsl" and method == "GET":
            self._json(200, {"name": system.dsl_name, "dsl": system.dsl})
        elif path == "/api/dsl" and method == "POST":
            payload = self._read_json()
            try:
                result = system.switch_dsl(payload.get("name"), payload.get("params"))
                self._json(200, result)
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/design" and method == "GET":
            self._json(200, {"name": system.dsl_name, "dsl": system.dsl})
        elif path == "/api/snapshot/tree" and method == "GET":
            # 任务 17（P2-18 快照树）：运行快照树（父子路径＋分片 sha256）——
            # 快照差异页「运行快照树」区块数据源（只读视图；平铺存储零改动）。
            self._json(200, system.snapshot_tree())
        elif path == "/api/layout" and method == "GET":
            # 任务 19（P2-20 面板布局，doc D H22:311）：面板布局读取——UI 载入
            # 链第一环（服务端 artifacts/layout.json → localStorage → 缺省）；
            # 无存档/损坏 {"layout": null}（客户端回落，永不 500）。
            self._json(200, {"layout": system.load_panel_layout()})
        elif path == "/api/layout" and method == "POST":
            # 任务 19（P2-20 面板布局，doc D H22:311）：面板布局保存——数值夹紧
            # ＋dock 枚举校验（非法 400 整单不落盘）＋未知键宽松跳过（T16 口径）；
            # 成功 200 {"saved"/"clamped"/"skipped"}，失败 400（localStorage 兜底）。
            payload = self._read_json()
            result = system.save_panel_layout(
                payload.get("layout") if isinstance(payload, dict) else None
            )
            self._json(200 if result.get("ok") else 400, result)
        elif path == "/api/design" and method == "POST":
            payload = self._read_json()
            try:
                self._json(200, system.apply_design(payload.get("dsl") or {}))
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/catalog" and method == "GET":
            # 自由设计工作台（任务 1）：资源库聚合视图（类型/卡片/端口族/公式族/模板/事件字典/定时 kind）
            self._json(200, designer_catalog_view(system.dsl))
        elif path == "/api/designer/fixtures" and method == "GET":
            # 任务 8（P1-8 函数页）：fixtures 演示库枚举——fn.ref 下拉数据源
            # （root/fixtures.py 公开可调用；导入失败仍 200，refs 空＋原因）。
            self._json(200, system.designer_fixtures())
        elif path == "/api/designer/template" and method == "GET":
            # 自由设计工作台（任务 1）：模板 DSL 深拷贝（demo/business/real/csv；csv 需 csv_path）
            query = parse_qs(urlsplit(self.path).query)
            name = (query.get("name") or [""])[0]
            params = {
                key: values[0]
                for key, values in query.items()
                if values and key != "name"
            }
            symbols = params.get("symbols")
            if isinstance(symbols, str):
                # 逗号分隔的标的串 → 列表（build_real_dsl 不接受裸字符串）
                params["symbols"] = [item for item in symbols.split(",") if item]
            try:
                self._json(200, designer_template_dsl(name, params))
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/validate" and method == "POST":
            # 自由设计工作台（任务 3）：免挂载校验（类型→编译→lint→环检测；不触碰运行系统）
            payload = self._read_json()
            self._json(200, designer_validate_design(payload.get("dsl") or {}))
        elif path == "/api/designer/compile" and method == "POST":
            # 自由设计工作台（任务 3）：编译产物六表＋执行计划（只读不挂载；异常按既有惯例 400）
            payload = self._read_json()
            try:
                self._json(
                    200,
                    designer_compile_view(
                        payload.get("dsl") or {},
                        expand=bool(payload.get("expand", False)),
                        eliminate_pure=bool(payload.get("eliminate_pure", False)),
                    ),
                )
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/expression" and method == "POST":
            # 自由设计工作台（任务 4）：表达式控制台安全求值（AST 白名单；结果
            # 结构化、永不抛异常）。任务 9（P9/H25 §4:175）：求值不进运行系统，
            # 但结果物化进设计器树（console_view 视图体历史 ≤12 条，跨会话持久
            # ——页签历史区改读体输出；求值域仍为 AST 白名单纯安全求值）。
            payload = self._read_json()
            result = designer_eval_expression(payload.get("expr"), payload.get("sample"))
            try:
                system.console_eval_record(
                    payload.get("expr"),
                    json.dumps(payload.get("sample") or {}, ensure_ascii=False),
                    result,
                )
            except Exception as exc:  # 历史物化失败不阻断求值应答（求值已结构化）
                print("[工作台] console_eval_record 失败: %s: %s" % (type(exc).__name__, exc))
            self._json(200, result)
        elif path == "/api/designer/fn-expr" and method == "POST":
            # 任务 8（P1-8 函数页）：fn.expr 语法即时校验＋试跑——与控制台分域
            # （fn.expr 为运行体声明：compile＋eval 绑 state/events/e，与
            # resolve_body_fn 挂载口径同源；结构化应答永不抛异常）。
            payload = self._read_json()
            self._json(200, fn_expr_trial(
                payload.get("expr"), payload.get("state"), payload.get("events")))
        elif path == "/api/designer/migration-trial" and method == "POST":
            # 任务 9（P1-9 迁移向导）：迁移回放试算——steps×快照重放，实测两次
            # 应用比对验幂等（A19 可回放可测试）；纯试算不落盘（fn-expr 先例，
            # 迁移脚本落盘走 /api/definitions/{id}/migrations → sys.lifecycle）。
            payload = self._read_json()
            self._json(200, migration_trial(
                payload.get("steps"), payload.get("snapshot")))
        elif path == "/api/designer/yaml" and method == "POST":
            # 自由设计工作台（任务 4）：DSL↔YAML 双向（direction=to_yaml/from_yaml；参数缺失/方向非法 400）
            payload = self._read_json()
            direction = payload.get("direction")
            try:
                if direction == "to_yaml":
                    if payload.get("dsl") is None:
                        self._json(400, {"error": "ValueError: to_yaml 需要 dsl 参数"})
                        return
                    self._json(200, {"yaml": dsl_to_yaml(payload["dsl"])})
                elif direction == "from_yaml":
                    if payload.get("yaml") is None:
                        self._json(400, {"error": "ValueError: from_yaml 需要 yaml 参数"})
                        return
                    self._json(200, {"dsl": yaml_to_dsl(payload["yaml"])})
                else:
                    self._json(
                        400,
                        {
                            "error": "ValueError: 未知方向 %r（须为 to_yaml/from_yaml）"
                            % (direction,)
                        },
                    )
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/designs" and method == "GET":
            # 任务 4（4.6 收口）：设计稿版本列表改读定义库（definitions/ 唯一数据
            # 源，无第二写者）；manifest 形不变（version/created/digest/parent/
            # note/operator），ui/ops.js 口径不变。
            self._json(200, system.list_designs_library())
        elif path == "/api/designer/publish" and method == "POST":
            # 任务 4（4.6 收口）：发布写定义库（sys.lifecycle → DefinitionStore，
            # registry 唯一写者＋审计留痕）；重构队列入账保留（record_refactor →
            # artifacts/refactors/，非定义库域；异常不吞随本路由包 400）。
            payload = self._read_json()
            try:
                dsl = payload.get("dsl") or {}
                queue = []
                if isinstance(dsl, dict):
                    design = dsl.get("design")
                    if (
                        isinstance(design, dict)
                        and isinstance(design.get("refactors"), list)
                    ):
                        queue = list(design["refactors"])
                for item in queue:
                    designer_record_refactor(
                        item["kind"],
                        item.get("from_dsl") or {},
                        item.get("to_dsl") or {},
                        note=item.get("note") or "",
                    )
                if queue:
                    dsl = copy.deepcopy(dsl)
                    dsl.setdefault("design", {})["refactors"] = []
                manifest = system.publish_design_library(
                    dsl,
                    note=payload.get("note") or "",
                    operator=payload.get("operator") or "",
                )
                # 任务 5.5：发布收口（草稿重构队列清账＋saved_rev 对齐，dirty 归 False）
                system.designer_publish_finalize()
                self._json(200, manifest)
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/rollback" and method == "POST":
            # 任务 4（4.6 收口）：回滚读定义库发布层（digest 校验；失败/不存在 400）
            payload = self._read_json()
            try:
                self._json(
                    200,
                    system.rollback_design_library(payload.get("version")),
                )
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/refactor" and method == "GET":
            # 自由设计工作台（任务 5）：DSL 级重构日志列表（design-*.json 按 ts 降序）
            self._json(200, designer_list_refactors())
        elif (path.startswith("/api/designer/view/") and method == "GET"
                and path[len("/api/designer/view/"):] in DESIGNER_VIEW_IDS):
            # 任务 9（P9/H25 doc A §4:172-175 设计面四视图体）：页签数据源只读
            # 路由（禁写动词；白名单四体，state 深拷贝应答——活体状态不经
            # 引擎内部读取）。/api/designer/render 同先例（只读镜像）。
            body_id = path[len("/api/designer/view/"):]
            with system.lock:
                state = copy.deepcopy(system._designer_body_state(body_id) or {})
            self._json(200, {"ok": True, "body": body_id, "state": state})
        elif path == "/api/designer/apply" and method == "POST":
            # 自由设计工作台（任务 5）：挂载运行（复用 System.apply_design；编译失败保留运行系统，400 包装）
            payload = self._read_json()
            try:
                self._json(200, system.apply_design(payload.get("dsl") or {}))
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/generate" and method == "POST":
            payload = self._read_json()
            try:
                artifact = designer_generate(
                    payload.get("dsl") or {},
                    target=str(payload.get("target") or "headless-script"),
                )
                system.record_generate(artifact)  # 任务 7：生成哈希项数据源（GET /api/status）
                self._json(200, artifact)
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/designer/verify-artifact" and method == "POST":
            # 任务 15（P2-16 MF-22）：产物文本级核验入口——verify_artifact 同一语义
            # （头四行齐整＋// hash: 行与头后内容摘要一致）；生成面板「比对」按钮唯一
            # 数据源（面板哈希口径：只取 /api/designer/generate 响应，前端禁自算）。
            payload = self._read_json()
            self._json(200, verify_artifact(str(payload.get("text") or "")))
        elif path == "/api/backtest" and method == "POST":
            payload = self._read_json()
            self._json(200, system.start_backtest(payload))
        elif path == "/api/backtest" and method == "GET":
            self._json(200, system.last_backtest or {"status": "idle"})
        elif path == "/api/tests" and method == "POST":
            payload = self._read_json()
            self._json(200, system.start_tests(payload))
        elif path == "/api/tests" and method == "GET":
            self._json(200, system.last_tests or {"status": "idle"})
        elif path == "/api/test/panel" and method == "GET":
            # 任务 10（P1-10 测试面板，10.1）：八层测试分类表＋七套件词汇表＋
            # 可选定义测试态投影（?id=…；H10 面板数据源——失败详情四项见
            # 各套件 failures 列表，config.testing.FAILURE_FIELDS）。
            query = parse_qs(urlsplit(self.path).query)
            def_id = (query.get("id") or [""])[0]
            self._json(200, system.test_panel(def_id or None))
        elif path == "/api/status" and method == "GET":
            # 任务 7（P1-7 顶栏/状态栏）：顶栏模式条七段（doc D :58 逐字）＋状态栏
            # 绑定四项（H20:309——校验/测试/生成哈希/发布状态，各读唯一真实源）
            # ＋ :74 三不变量段；聚合口径见 System.status_view。
            self._json(200, system.status_view())
        elif path == "/api/xproc" and method == "GET":
            active = system.xproc is not None and system.xproc.active
            self._json(
                200,
                {
                    "active": bool(active),
                    "processes": ["proc_a", "proc_b"] if active else [],
                    "error": system.xproc.latest_error if system.xproc else "",
                },
            )
        elif path == "/api/xproc" and method == "POST":
            payload = self._read_json()
            action = payload.get("action")
            try:
                if action == "start":
                    self._json(200, system.start_xproc())
                elif action == "stop":
                    self._json(200, system.stop_xproc())
                else:
                    self._json(400, {"error": "未知动作: %r" % (action,)})
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/fault" and method == "POST":
            # 故障注入仅单进程模式可用；重挂装配即状态重置（R8）
            if system.xproc is not None and system.xproc.active:
                self._json(400, {"error": "xproc 模式不支持"})
                return
            payload = self._read_json()
            action = payload.get("action")
            try:
                if action == "inject":
                    self._json(200, system.inject_fault(payload))
                elif action == "clear":
                    self._json(200, system.clear_faults())
                else:
                    self._json(400, {"error": "未知动作: %r" % (action,)})
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        elif path == "/api/inject_order" and method == "POST":
            # 超限订单注入仅单进程模式可用；走真实引擎路径产出审计链（T6-R9）
            if system.xproc is not None and system.xproc.active:
                self._json(400, {"error": "xproc 模式不支持"})
                return
            payload = self._read_json()
            try:
                result = system.inject_order(str(payload.get("symbol") or "600000.SH"))
                self._json(200 if result.get("ok") else 400, result)
            except Exception as exc:
                self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})
        else:
            self._json(404, {"error": "未知接口: %s" % path})

    def _collab_api(self, method: str, path: str) -> None:
        """任务 3（v3-7 P3/H33 协作）：/api/collab/* REST → 协作请求映射。

        GET  /collab/state                            → 协作面板只读投影
                                                          （六键镜像）
        POST /collab/locks     {id, action, operator} → lock/unlock（action
                                                          缺省 lock；幂等续锁/
                                                          仅持锁人解锁）
        POST /collab/comments  {id, text, operator}   → comment_add
        POST /collab/tasks     {def_id, title, source?, source_comment_id?,
                                operator}             → task_create（审查
                                                          「转任务」source=
                                                          review）
        POST /collab/tasks/{task_id}/assign {assignee, operator}
                                                        → task_assign
        POST /collab/tasks/{task_id}/transition {operator}
                                                        → task_transition
        POST /collab/changesets {items: [{def_id, from_rev, to_rev}],
                                 operator}             → changeset_register
        POST /collab/changesets/{cs_id}/review {decision, operator}
                                                        → changeset_review
        POST /collab/changesets/{cs_id}/merge {operator}
                                                        → collab_merge（逐项
                                                          Definition API 管道，
                                                          H33 判据 3）
        写路径唯一经 sys.collab（collab_action 持锁排空）；operator 身份取
        payload.operator（缺省 workbench）。
        """
        system = self.system
        parts = [part for part in path.split("/") if part]
        section = parts[2] if len(parts) > 2 else ""
        if not section:
            self._json(404, {"error": "未知接口: %s" % path})
            return
        if section == "state" and method == "GET" and len(parts) == 3:
            self._json(200, system.collab_view())
            return
        if len(parts) > 5:
            self._json(404, {"error": "未知接口: %s" % path})
            return
        payload = self._read_json()
        operator = str(payload.get("operator") or "workbench")
        if section == "locks" and method == "POST" and len(parts) == 3:
            action = str(payload.get("action") or "lock").strip() or "lock"
            if action not in ("lock", "unlock"):
                self._json(
                    400,
                    {
                        "ok": False,
                        "kind": action,
                        "error": "锁定动作须为 lock/unlock",
                        "error_kind": "validation",
                    },
                )
                return
            status, body = system.collab_http(
                action, {"id": payload.get("id")}, operator=operator
            )
        elif section == "comments" and method == "POST" and len(parts) == 3:
            status, body = system.collab_http(
                "comment_add",
                {"id": payload.get("id"), "text": payload.get("text")},
                operator=operator,
            )
        elif section == "tasks" and method == "POST" and len(parts) == 3:
            status, body = system.collab_http(
                "task_create",
                {
                    "def_id": payload.get("def_id"),
                    "title": payload.get("title"),
                    "source": payload.get("source"),
                    "source_comment_id": payload.get("source_comment_id"),
                },
                operator=operator,
            )
        elif (
            section == "tasks"
            and method == "POST"
            and len(parts) == 5
            and parts[4] == "assign"
        ):
            status, body = system.collab_http(
                "task_assign",
                {"id": parts[3], "assignee": payload.get("assignee")},
                operator=operator,
            )
        elif (
            section == "tasks"
            and method == "POST"
            and len(parts) == 5
            and parts[4] == "transition"
        ):
            status, body = system.collab_http(
                "task_transition", {"id": parts[3]}, operator=operator
            )
        elif section == "changesets" and method == "POST" and len(parts) == 3:
            status, body = system.collab_http(
                "changeset_register",
                {"items": payload.get("items")},
                operator=operator,
            )
        elif (
            section == "changesets"
            and method == "POST"
            and len(parts) == 5
            and parts[4] == "review"
        ):
            status, body = system.collab_http(
                "changeset_review",
                {"id": parts[3], "decision": payload.get("decision")},
                operator=operator,
            )
        elif (
            section == "changesets"
            and method == "POST"
            and len(parts) == 5
            and parts[4] == "merge"
        ):
            status, body = system.collab_merge(parts[3], operator=operator)
        else:
            self._json(404, {"error": "未知接口: %s" % path})
            return
        self._json(status, body)

    def _definitions_api(self, method: str, path: str) -> None:
        """任务 4.5：/api/definitions/{id}[/{action}] REST → 生命周期请求映射。

        GET    /{id}                                → 记录直读（不存在 404）
        PATCH  /{id}      {patch, expectedVersion}  ≡ kind=patch_definition
                                                     （同版本乐观锁＋审计，与
                                                     POST kind 等价同管道）
        DELETE /{id}      {expectedVersion}         ≡ kind=archive_definition
                                                     （软删除→Archived）
        POST   /{id}/validate                       → validate（→Validated）
        POST   /{id}/test      {suites}             → run_tests（→Tested/回落）
        POST   /{id}/generate   {targets}           → generate（→Generated＋锁产物）
        POST   /{id}/publish    {version, releaseMeta} → publish（四门禁→Published）
        POST   /{id}/restore    {expectedVersion}   → restore_definition（←Archived）
        POST   /{id}/migrations {from, to, steps}   → write_migration（任务 9
                                                     P1-9：迁移脚本落盘走
                                                     sys.lifecycle 管线，A19 审计）
        GET    /{id}/diff[?base=&head=]            → 审查 diff 聚合（任务 11
                                                     11.2 P1-11 审查只读：定义
                                                     diff 字段级/生成 diff 产物
                                                     哈希/风险标记四类/测试结果
                                                     /审查态——doc D §3.10 三栏）
        POST   /{id}/review {decision, comment,    → review（任务 11 11.2 审查
                     assignee}                       四决策：批准/拒绝/要求修改/
                                                     指派；经 sys.lifecycle →
                                                     registry → review_definition
                                                     落记录留痕＋definition.changed
                                                     → 定义浏览器镜像＋审计留痕）
        POST   /{id}/deletion-check                 → deletion_check（任务 20
                                                     P2-21 删除检验 doc C
                                                     §5.1:201：真删 X→其余仍
                                                     生成/测试→恢复——零回归门；
                                                     检验完成即 200 报告承
                                                     passed（镜像 /test 状态
                                                     约定），X 缺失 404/已
                                                     归档 409 沿 delete 口径）
        GET    /{id}/releases                        → 发布层版本清单（v3-7 任务 5
                                                      P5/H13 发布向导步④回滚点数据
                                                      源：semver 新→旧，只读零写）
        POST   /{id}/gate-check                     → 发布门禁 dry-run（v3-7
                                                     任务 5 P5/H13 发布向导
                                                     doc D:192-194：四门＝校验/
                                                     测试/生成一致性/删除检验
                                                     逐项 pass/block＋原因＋
                                                     定位；只读零写零审计，
                                                     publish 既有 GateBody 门禁
                                                     独立成立＝双保险，判据 1）
        POST   /{id}/rollback {version}             → 回滚＋自动重新生成（v3-7
                                                     任务 5 P5/H13 doc D:196-197
                                                     选目标版本→回滚→自动重新
                                                     生成→审计：kind=rollback＋
                                                     kind=regenerate 恰两条审计，
                                                     判据 3；回滚点缺失 404）
        """
        system = self.system
        parts = [part for part in path.split("/") if part]
        def_id = parts[2] if len(parts) > 2 else ""
        action = parts[3] if len(parts) > 3 else ""
        if not def_id or len(parts) > 4:
            self._json(404, {"error": "未知接口: %s" % path})
            return
        if not action:
            if method == "GET":
                try:
                    self._json(200, system.definition_get(def_id))
                except DefinitionNotFound as exc:
                    self._json(
                        404,
                        {
                            "ok": False,
                            "error": "%s: %s" % (type(exc).__name__, exc),
                            "error_kind": "not_found",
                        },
                    )
                return
            payload = self._read_json()
            operator = str(payload.get("operator") or "workbench")
            if method == "PATCH":
                status, body = system.definition_http(
                    "patch_definition",
                    {
                        "id": def_id,
                        "patch": payload.get("patch") or {},
                        "expectedVersion": payload.get("expectedVersion"),
                    },
                    operator=operator,
                )
                self._json(status, body)
                return
            if method == "DELETE":
                status, body = system.definition_http(
                    "archive_definition",
                    {
                        "id": def_id,
                        "expectedVersion": payload.get("expectedVersion"),
                    },
                    operator=operator,
                )
                self._json(status, body)
                return
            self._json(404, {"error": "未知接口: %s" % path})
            return
        if method == "GET" and action == "diff":
            # 任务 11（P1-11 审查 11.2）：审查 diff 聚合（只读，零落盘）——doc D
            # §3.10:179-185 三栏数据面（定义 diff 字段级/生成 diff 产物哈希/风险
            # 标记四类）＋H12:301 测试结果同屏；版本层双快照比对
            # （DefinitionStore.definition_diff 唯一实现）。
            query = parse_qs(urlsplit(self.path).query)
            try:
                self._json(200, system.definition_diff(
                    def_id,
                    base_rev=(query.get("base") or [None])[0],
                    head_rev=(query.get("head") or [None])[0],
                ))
            except DefinitionNotFound as exc:
                self._json(404, {
                    "ok": False,
                    "error": "%s: %s" % (type(exc).__name__, exc),
                    "error_kind": "not_found",
                })
            return
        if method == "GET" and action == "safefix":
            # v3-7 任务 4（P4/H32）：只读扫描——当前定义安全修复候选（问题面板
            # 数据源；零落盘零审计，与 GET /{id} 同读口径，字段级 path 判据 5）
            try:
                record = system.definition_get(def_id)
            except DefinitionNotFound as exc:
                self._json(
                    404,
                    {
                        "ok": False,
                        "error": "%s: %s" % (type(exc).__name__, exc),
                        "error_kind": "not_found",
                    },
                )
                return
            hits = scan_safefixes(record.get("definition") or {})
            self._json(
                200,
                {
                    "ok": True,
                    "id": def_id,
                    "hits": hits,
                    "categories": sorted({hit.get("category") for hit in hits}),
                },
            )
            return
        if method == "GET" and action == "releases":
            # v3-7 任务 5（P5/H13）发布向导步④「回滚点」数据源：发布层版本
            # 清单（DefinitionStore.list_releases 只读零写零审计；semver 新→旧；
            # 每项即回滚点 releases/<version>.json）
            try:
                releases = system.definition_store.list_releases(def_id)
            except DefinitionNotFound as exc:
                self._json(404, {
                    "ok": False,
                    "error": "%s: %s" % (type(exc).__name__, exc),
                    "error_kind": "not_found",
                })
                return
            self._json(200, {"ok": True, "id": def_id, "releases": releases})
            return
        if method != "POST":
            self._json(404, {"error": "未知接口: %s" % path})
            return
        payload = self._read_json()
        operator = str(payload.get("operator") or "workbench")
        if action == "validate":
            status, body = system.definition_http(
                "validate", {"id": def_id}, operator=operator
            )
        elif action == "test":
            status, body = system.definition_http(
                "run_tests",
                {"id": def_id, "suites": payload.get("suites")},
                operator=operator,
            )
        elif action == "generate":
            status, body = system.definition_http(
                "generate",
                {"id": def_id, "targets": payload.get("targets")},
                operator=operator,
            )
        elif action == "publish":
            status, body = system.definition_http(
                "publish",
                {
                    "id": def_id,
                    "version": str(payload.get("version") or ""),
                    "releaseMeta": payload.get("releaseMeta") or {},
                },
                operator=operator,
            )
        elif action == "restore":
            status, body = system.definition_http(
                "restore_definition",
                {
                    "id": def_id,
                    "expectedVersion": payload.get("expectedVersion"),
                },
                operator=operator,
            )
        elif action == "migrations":
            # 任务 9（P1-9 迁移向导）：迁移脚本写入——传输别名等价
            # kind=write_migration（sys.lifecycle → registry 体 →
            # DefinitionStore.write_migration；from/to/steps 经管线校验＋审计）
            status, body = system.definition_http(
                "write_migration",
                {
                    "id": def_id,
                    "from": str(payload.get("from") or ""),
                    "to": str(payload.get("to") or ""),
                    "steps": payload.get("steps"),
                },
                operator=operator,
            )
        elif action == "review":
            # 任务 11（P1-11 审查 11.2）：审查四决策——传输别名等价 kind=review
            # （sys.lifecycle → registry 体 → DefinitionStore.review_definition；
            # doc D §3.10:185 批准/拒绝/要求修改/指派——留痕落盘经管线＋审计，
            # definition.changed → 定义浏览器体镜像 → index.updated）
            status, body = system.definition_http(
                "review",
                {
                    "id": def_id,
                    "decision": str(payload.get("decision") or ""),
                    "comment": str(payload.get("comment") or ""),
                    "assignee": payload.get("assignee"),
                },
                operator=operator,
            )
        elif action == "safefix":
            # v3-7 任务 4（P4/H32）：一键安全修复——preview 纯算 diff 不落盘
            # （rev 不动、expectedVersion 不消耗）；apply 经 PATCH 管线＋乐观锁
            # ＋审计；语义类/未知码 400「无安全修复」（safefix_http 单点收口）
            status, body = system.safefix_http(
                def_id,
                {
                    "codes": payload.get("codes"),
                    "preview": payload.get("preview"),
                    "expectedVersion": payload.get("expectedVersion"),
                },
                operator=operator,
            )
            self._json(status, body)
            return
        elif action == "deletion-check":
            # 任务 20（P2-21 删除检验，doc C §5.1:201）：真删 X→其余仍生成/
            # 测试→恢复——零回归门（kind=deletion_check 经 sys.lifecycle →
            # registry 体 → run_deletion_check；状态约定镜像 /test：检验完成
            # 即 200 报告承 passed，回归与否不入 HTTP 状态）
            status, body = system.definition_http(
                "deletion_check",
                {"id": def_id},
                operator=operator,
            )
        elif action == "gate-check":
            # v3-7 任务 5（P5/H13）发布门禁 dry-run（doc D:192-194 四门：校验/
            # 测试/生成一致性/删除检验逐项 pass/block＋原因＋定位；:194 门禁
            # 未过红色阻断）——只读零写零审计（预检不放行：publish 既有
            # GateBody 门禁独立成立＝双保险，判据 1）
            try:
                self._json(200, system.gate_check(def_id))
            except DefinitionNotFound as exc:
                self._json(404, {
                    "ok": False,
                    "error": "%s: %s" % (type(exc).__name__, exc),
                    "error_kind": "not_found",
                })
            return
        elif action == "rollback":
            # v3-7 任务 5（P5/H13）定义回滚（doc D:196-197 选目标版本→回滚→
            # 自动重新生成→审计）：rollback 经 sys.lifecycle 管线（审计恰
            # kind=rollback 一行）；成功即自动接续 regenerate（既有生成管线
            # 重锁产物哈希——审计恰 kind=regenerate 一行，共两条，判据 3）；
            # regenerate 失败如实回显（rollback 已生效，产物待重试，不吞错）
            status, body = system.definition_http(
                "rollback",
                {"id": def_id, "version": str(payload.get("version") or "")},
                operator=operator,
            )
            if status == 200 and body.get("ok"):
                reg_status, reg_body = system.definition_http(
                    "regenerate", {"id": def_id}, operator=operator
                )
                body = dict(body)
                if reg_status == 200 and reg_body.get("ok"):
                    body["regenerate"] = {
                        "ok": True,
                        "record": reg_body.get("record") or {},
                    }
                else:
                    body["regenerate"] = {
                        "ok": False,
                        "error": str(reg_body.get("error") or "自动重新生成失败"),
                        "error_kind": str(reg_body.get("error_kind") or "error"),
                    }
            self._json(status, body)
            return
        else:
            self._json(404, {"error": "未知接口: %s" % path})
            return
        self._json(status, body)

    def _import_data(self, system, payload) -> None:
        """导入行情：通达信目录或 CSV/Parquet 文件；缺数据时明确说明缺什么。"""
        csv_path = str(payload.get("csv_path") or "").strip()
        tdx_dir = str(payload.get("tdx_dir") or "").strip()
        start = str(payload.get("start") or DEFAULT_START)
        end = str(payload.get("end") or DEFAULT_END)
        symbols = payload.get("symbols") or list(DEFAULT_SYMBOLS)
        try:
            if csv_path:
                rows, kind = load_bar_file(csv_path)
                if not rows:
                    raise ValueError("行情文件为空: %s" % csv_path)
                dates = sorted({str(row.get("date")) for row in rows if row.get("date")})
                probe = {
                    "source": kind,
                    "path": csv_path,
                    "bars": len(rows),
                    "start": dates[0] if dates else "",
                    "end": dates[-1] if dates else "",
                }
                result = system.switch_dsl(
                    "csv",
                    {"csv_path": csv_path, "start": start, "end": end, "symbols": symbols},
                )
            elif tdx_dir:
                from market.tdx import load_tdx_bars

                data = load_tdx_bars(tdx_dir, symbols, start, end)
                meta = data["meta"]
                if meta["missing"]:
                    raise ValueError(
                        "通达信目录 %s 缺少日线文件: %s"
                        % (tdx_dir, ",".join(meta["missing"]))
                    )
                probe = meta
                result = system.switch_dsl(
                    "real",
                    {"tdx_dir": tdx_dir, "start": start, "end": end, "symbols": symbols},
                )
            else:
                raise ValueError("需要提供 tdx_dir 或 csv_path")
            self._json(200, {"ok": True, "probe": probe, "switch": result})
        except Exception as exc:
            self._json(400, {"error": "%s: %s" % (type(exc).__name__, exc)})

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    def _resolve(self, path: str) -> str | None:
        """把 URL 路径解析为 ui 目录内的真实文件，拒绝目录穿越。"""
        rel = path.lstrip("/") or "index.html"
        full = os.path.normpath(os.path.join(UI_DIR, rel))
        if not full.startswith(UI_DIR + os.sep):
            return None
        if not os.path.isfile(full):
            return None
        return full

    def _static(self, path: str):
        full = self._resolve(path)
        if full is None:
            self._json(404, {"error": "文件不存在: %s" % path})
            return
        with open(full, "rb") as handle:
            data = handle.read()
        ext = os.path.splitext(full)[1].lower()
        ctype = MIME.get(ext, "application/octet-stream")
        self._send_bytes(200, data, ctype)

    def _json(self, code: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(code, body, "application/json; charset=utf-8")

    def _send_bytes(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def run_once(interval: float, iterations: int = 120, dsl_name: str = "business",
             seed: int = 7) -> int:
    """自检模式：业务图默认跑 120 帧，打印订单/成交/持仓/绩效/池摘要与 digest。"""
    if dsl_name == "demo":
        return _run_once_demo(interval)
    result = run_backtest(iterations=iterations, seed=seed, dsl=BUSINESS_DSL)
    metrics = result["metrics"]
    pools = result["pools"]
    print("[自检] 业务图 帧=%d 种子=%d Bar=%d 成交=%d 持仓=%d" % (
        result["iterations"],
        int(seed),
        result["bars"],
        result["fills"],
        result["positions"].get("count", 0),
    ))
    print("[自检] 净值=%.6f 收益率=%.6f 最大回撤=%.6f 换手=%.6f" % (
        metrics.get("equity", 0.0),
        metrics.get("net_return", 0.0),
        metrics.get("max_drawdown", 0.0),
        metrics.get("turnover", 0.0),
    ))
    for name in ("candidate", "resident"):
        pool = pools.get(name) or {}
        print("[自检] 池 %s 实体=%d/%d 阶段=%s" % (
            name,
            pool.get("count", 0),
            pool.get("capacity", 0),
            json.dumps(pool.get("stage_counts") or {}, sort_keys=True, ensure_ascii=False),
        ))
    print("[自检] 事件 kind=%s" % json.dumps(result["events"], sort_keys=True, ensure_ascii=False))
    print("digest=%s" % result["digest"])
    return 0


def _run_once_demo(interval: float) -> int:
    """演示图自检：背测时钟跑固定帧数，打印定时器/实体/池/路由摘要与 digest 后退出。

    事件时间取自回测时钟（不使用墙钟），保证两次运行的 digest 逐字节一致。
    """
    system = System(interval, clock=BacktestClock(0.0), advance_step=CLOCK_INTERVAL)
    for index in range(6):
        subject = SUBJECTS[index % len(SUBJECTS)]
        system.engine.submit(
            "demo.in",
            new_event(
                "Evt",
                "demo.in",
                subject,
                {"n": index, "subject": subject},
                {"source": "selfcheck"},
                ts=system.clock.now(),
            ),
        )
        if index > 0:
            system.clock.advance(CLOCK_INTERVAL)
            system.engine.iterate()
    snap = system.trace.snapshot()
    total = system.store.total_bytes()
    fired = sum(int(frame.get("timer_fired", 0)) for frame in snap["frames"])
    timers = system.timer.snapshot_now()
    print("[自检] 迭代次数=%d 事件数=%d timer_fired=%d 背压=%d 时间源=%s" % (
        system.engine.iteration,
        len(snap["events"]),
        fired,
        system.bus.backpressure_total(),
        system.time_source,
    ))
    print("[自检] 定时器条目=%d 堆大小=%d 当前时钟=%.3f" % (
        len(timers["entries"]),
        timers["heap_size"],
        timers["now"],
    ))
    for entry in timers["entries"]:
        print("  条目 body=%s kind=%s next=%.3f interval=%.3f end_time=%.3f seq=%d" % (
            entry["body"],
            entry["kind"],
            entry["next"],
            entry["interval"],
            entry["end_time"],
            entry["seq"],
        ))
    print("[自检] 续订/发布日志（续订严格先于发布）:")
    for item in timers["log"][:12]:
        print("  %-11s body=%s kind=%s next=%.3f seq=%d" % (
            item["action"],
            item["body_id"],
            item["kind"],
            item["next_ts"],
            item["seq"],
        ))
    print("[自检] 快照字节=%d 快照体=%s" % (total, ",".join(system.store.ids())))
    for body_id, body in system.engine.body_table.items():
        if hasattr(body, "entity_summary"):
            summary = body.entity_summary()
            print("[自检] 实体状态 body=%s 版本=%d 实体数=%d 已应用=%d" % (
                body_id,
                summary["version"],
                summary["count"],
                summary["applied"],
            ))
        if isinstance(body, CompositeBody):
            for row in body.routes():
                print("[自检] 路由 parent=%s child=%s kind=%s count=%d" % (
                    row["parent"],
                    row["child"],
                    row["kind"],
                    row["count"],
                ))
        if hasattr(body, "pool_summary"):
            summary = body.pool_summary()
            print("[自检] 池 body=%s 版本=%d 实体=%d/%d 填充=%.4f 阶段=%s 吞吐=%s" % (
                body_id,
                summary["version"],
                summary["count"],
                summary["capacity"],
                summary["fill"],
                json.dumps(summary["stage_counts"], sort_keys=True, ensure_ascii=False),
                json.dumps(summary["throughput"], sort_keys=True, ensure_ascii=False),
            ))
            for row in body.recent_transitions()[-3:]:
                print("[自检] 池转换 body=%s id=%s %s→%s trigger=%s ts=%.3f" % (
                    body_id,
                    row["id"],
                    row["from"],
                    row["to"],
                    row["trigger"],
                    row["ts"],
                ))
    print("[自检] 迁移记录数=%d 展开偏好=%s" % (
        len(system.refactors),
        system.expand_pref,
    ))
    lint = system.lint()
    print("[自检] linter 规则=%d errors=%d warnings=%d promotions=%d" % (
        lint["summary"]["rules"],
        lint["summary"]["errors"],
        lint["summary"]["warnings"],
        len(lint["promotions"]),
    ))
    print("digest=%s" % system.store.digest())
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="统一体量化交易系统工作台")
    parser.add_argument("--port", type=int, default=8765, help="HTTP 端口，默认 8765")
    parser.add_argument("--interval", type=float, default=0.15, help="推进间隔秒，默认 0.15")
    parser.add_argument("--once", action="store_true", help="只跑固定帧数用于自检")
    parser.add_argument("--iterations", type=int, default=120, help="--once 帧数，默认 120")
    parser.add_argument("--seed", type=int, default=7, help="行情种子，默认 7")
    parser.add_argument(
        "--dsl",
        choices=["business", "demo"],
        default="business",
        help="工作图：business=业务链路（默认），demo=演示图",
    )
    parser.add_argument(
        "--data",
        choices=["auto", "tdx", "csv", "business", "demo"],
        default="auto",
        help="行情来源：auto=优先通达信本地日线（缺失则退回合成基线）",
    )
    parser.add_argument("--tdx-dir", default=None, help="通达信 vipdoc 目录")
    parser.add_argument("--csv-path", default=None, help="CSV/Parquet 行情文件")
    parser.add_argument("--start", default=DEFAULT_START, help="回测开始日 YYYY-MM-DD")
    parser.add_argument("--end", default=DEFAULT_END, help="回测结束日 YYYY-MM-DD")
    parser.add_argument("--fast", type=int, default=5, help="双均线快线")
    parser.add_argument("--slow", type=int, default=20, help="双均线慢线")
    parser.add_argument(
        "--artifacts",
        default=None,
        help="artifacts 目录注入（测试隔离：布局/草稿/审计落临时目录不染仓库；"
             "缺省仓库根 artifacts/ 不变）",
    )
    args = parser.parse_args(argv)

    if args.once:
        return run_once(args.interval, args.iterations, args.dsl, args.seed)

    # 工作台默认接入真实行情：auto 优先通达信目录，缺数据时明确打印并退回基线
    mode = args.data
    if mode == "auto" and args.csv_path:
        mode = "csv"
    if mode == "auto":
        try:
            from market.tdx import load_tdx_bars

            probe = load_tdx_bars(
                args.tdx_dir or default_tdx_dir(),
                DEFAULT_SYMBOLS[:2],
                args.start,
                args.end,
            )
            mode = "tdx" if not probe["meta"]["missing"] else "business"
            if mode == "business":
                print(
                    "[工作台] 通达信目录缺少日线文件，已退回合成基线（可用 --csv-path 导入行情）"
                )
        except Exception as exc:
            mode = "business"
            print("[工作台] 通达信不可用（%s），已退回合成基线" % exc)

    if mode in ("tdx", "csv"):
        params = {
            "tdx_dir": args.tdx_dir,
            "csv_path": args.csv_path,
            "start": args.start,
            "end": args.end,
            "fast": args.fast,
            "slow": args.slow,
        }
        system = System(
            args.interval,
            clock=BacktestClock(0.0),
            advance_step=1.2,
            dsl=build_real_dsl(**params),
            seed=args.seed,
            artifacts_dir=os.path.abspath(args.artifacts) if args.artifacts else None,
        )
        system.dsl_name = mode
        system.inject()
    else:
        dsl = BUSINESS_DSL if args.dsl == "business" else DEMO_DSL
        system = System(
            args.interval,
            dsl=dsl,
            seed=args.seed,
            artifacts_dir=os.path.abspath(args.artifacts) if args.artifacts else None,
        )
        system.dsl_name = args.dsl
        system.inject()

    stop_event = threading.Event()
    thread = threading.Thread(
        target=worker, args=(system, stop_event), name="engine-loop", daemon=True
    )
    thread.start()

    # 任务 4（4.6）：服务器启动生命周期引导——旧 artifacts/designs/*.json
    # 迁入定义库（幂等；经 migrate_designs 请求通道，审计留痕）。引导在
    # 引擎线程启动后、HTTP 服务前执行；失败打印告警不阻塞启动（迁移
    # 可经 POST /api/designer/event {kind:"migrate_designs"} 重试）。
    try:
        system.bootstrap_lifecycle()
    except Exception as exc:
        print("[工作台] 生命周期引导失败（%s: %s），可经 migrate_designs 重试" % (type(exc).__name__, exc))

    # 任务 13（P1-13 草稿持久化 MF-7）：启动草稿恢复——上会话 autosave 草稿
    # 经正规事件链回填（set_model → 六体批处理）；无草稿零副作用、损坏告警
    # 跳过，失败打印不阻塞启动（下个 autosave 拍以当前态重写）。HTTP 服务前
    # 执行——恢复后首个 /api/designer/render 即返草稿设计（UI 重载即见）。
    try:
        draft_state = system.designer_draft_bootstrap()
        if draft_state.get("recovered"):
            print("[工作台] 已恢复设计器草稿（rev=%s，saved_rev=%s）"
                  % (draft_state.get("rev"), draft_state.get("saved_rev")))
    except Exception as exc:
        print("[工作台] 设计器草稿恢复失败（%s: %s），忽略" % (type(exc).__name__, exc))

    server = ThreadingHTTPServer(("127.0.0.1", args.port), WorkbenchHandler)
    server.system = system
    print("工作台已启动: http://127.0.0.1:%d/ （Ctrl+C 退出）" % args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n收到中断，正在退出…")
    finally:
        stop_event.set()
        server.server_close()
        thread.join(timeout=2.0)
        system.shutdown()  # 任务 11（P11/H27/B-2）：destroy 钩子（worker 已停后逐体恰一次）
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
