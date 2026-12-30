"""被清退旧 v2 401 文件的逐项分类台账：生成、校验、复现。

旧实现（fa4bf61..d95783e 被删的 401 个 v2 文件）不再复活旧 Python / 旧路径；
每个文件逐项映射到新架构的替代物（声明式 YAML 配置 / 常数内核能力 / 归档流程工具）
与现行需求、行为测试。本模块只做两件事：
  1. 由 git 推出被清退清单并按固定映射生成 v2/migration/retired_v2_classification.yaml；
  2. 校验台账对 401 个文件逐一覆盖且引用的替代物、需求、测试都真实存在。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "v2" / "migration" / "retired_v2_classification.yaml"
BASE_COMMIT = "fa4bf61425b04932d4059211a4271e52d1429350"
RETIRED_COMMIT = "d95783e8af1efcbfe048ed2a0766fcc969def153"
EXPECTED_TOTAL = 401
ALLOWED_DISPOSITIONS = ("replaced-config", "replaced-kernel", "banned-mechanism", "process-retired", "test-migrated", "open-gap")
ALLOWED_EQUIVALENCE = ("direct-config", "kernel-capability", "declarative-stage", "test-capability", "process", "banned", "open-gap")

TRADING_REQ = "RQ-TRADING-LIFE-DECLARATIVE-001"
TRADING_TESTS = [
    "v2/tests/unified/test_trading_life_declarative.py::test_declarative_trading_life_pipeline_compiles_and_runs_cycle",
    "v2/tests/unified/test_trading_life_declarative.py::test_declarative_trading_life_completion_boundary_and_workbench_ready",
    "v2/tests/unified/test_trading_life_declarative.py::test_trading_life_risk_gate_halts_on_drawdown_feedback",
]
TRADING_FILES = ["v2/configs/trading-life/project.yaml"]

ENTITY_REQ = "RQ-ENTITY-LIFE-DECLARATIVE-001"
ENTITY_TESTS = [
    "v2/tests/unified/test_entity_life_declarative.py::test_entity_life_delta_to_snapshot_recorder_pipeline_runs_cycle",
    "v2/tests/unified/test_entity_life_declarative.py::test_entity_life_completion_boundary_and_delta_baseline_contract",
    "v2/tests/unified/test_entity_life_declarative.py::test_entity_life_snapshot_restore_preserves_materializer_and_recorder",
]
ENTITY_FILES = ["v2/configs/entity-life/project.yaml"]

SP_REQ = "RQ-SIGNAL-POOL-DECLARATIVE-001"
SP_TESTS = [
    "v2/tests/unified/test_signal_pool_declarative.py::test_signal_pool_lifecycle_candidate_enter_stay_expire_leave",
    "v2/tests/unified/test_signal_pool_declarative.py::test_signal_pool_capacity_and_stay_parameters_are_enforced",
    "v2/tests/unified/test_signal_pool_declarative.py::test_signal_pool_commands_defer_to_timer_boundary_and_evict_via_lifecycle",
    "v2/tests/unified/test_signal_pool_declarative.py::test_signal_pool_completion_and_boundary_are_green",
    "v2/tests/unified/test_signal_pool_declarative.py::test_pool_drain_body_really_consumes_pool_events_and_emits_expanded_snapshots",
]
SP_FILES = ["v2/configs/signal-pool-life/project.yaml"]


def _el_cfg(bid: str) -> list[str]:
    return [f"v2/configs/entity-life/bodies/{bid}/body.yaml"]


def _el_prog(name: str) -> list[str]:
    return [f"v2/resources/programs/{name}.yaml"]


def _sp_cfg(bid: str) -> list[str]:
    return [f"v2/configs/signal-pool-life/bodies/{bid}/body.yaml"]


def _tl_cfg(bid: str) -> list[str]:
    return [f"v2/configs/trading-life/bodies/{bid}/body.yaml"]


def _tl_prog(name: str) -> list[str]:
    return [f"v2/resources/programs/{name}.yaml"]


BODY_MAP: dict[str, tuple[list[str], list[str], list[str], str]] = {
    "tick_source": (TRADING_FILES + _tl_cfg("market_feed") + _tl_prog("trade_market_feed") + ["v2/configs/trading-life/events/timer.yaml", "v2/engine/timer.py"], [TRADING_REQ, "RQ-TIMER-T1-T7-001"], TRADING_TESTS[:2], "旧定时源统一体 → trading-life market_feed 配置 + 引擎唯一定时器堆"),
    "delay_feedback": (TRADING_FILES + _tl_cfg("feedback_delay") + _tl_prog("trade_feedback_delay"), [TRADING_REQ], TRADING_TESTS, "旧延迟反馈统一体 → trading-life feedback_delay 声明式 Program"),
    "src.signal": (TRADING_FILES + _tl_cfg("alpha_signal") + _tl_prog("trade_alpha_signal"), [TRADING_REQ], TRADING_TESTS, "旧信号源统一体 → trading-life alpha_signal 声明式 Program"),
    "factor_calc": (TRADING_FILES + _tl_cfg("factor_ma") + _tl_prog("trade_factor_ma"), [TRADING_REQ], TRADING_TESTS, "旧因子计算统一体 → trading-life factor_ma 声明式 Program"),
    "factor.perf": (TRADING_FILES + _tl_cfg("performance_monitor") + _tl_prog("trade_performance_monitor"), [TRADING_REQ], TRADING_TESTS, "旧绩效因子统一体 → trading-life performance_monitor"),
    "signal_pool": (SP_FILES + _sp_cfg("signal_pool") + _sp_cfg("market_feed") + ["v2/configs/signal-pool-life/streams/market.bars.yaml", "v2/configs/signal-pool-life/streams/pool.signals.yaml", "v2/configs/signal-pool-life/streams/pool.signals.drain.yaml", "v2/configs/signal-pool-life/streams/pool.signals.commands.yaml", "v2/configs/signal-pool-life/events/pool_command.yaml", "v2/configs/signal-pool-life/events/timer.yaml"] + _tl_prog("trade_signal_pool"), [SP_REQ], SP_TESTS, "旧池角色统一体（capacity/stay 候选→入池→停留→到期→离开 + 内聚延迟命令队列）→ signal-pool-life 纯声明式 Program trade_signal_pool（含通用 if 控制流）"),
    "exec.order": (TRADING_FILES + _tl_cfg("order_book") + _tl_prog("trade_order_book"), [TRADING_REQ], TRADING_TESTS, "旧下单执行统一体 → trading-life order_book 声明式撮合"),
    "materializer": (ENTITY_FILES + _el_cfg("materializer") + ["v2/configs/entity-life/streams/entity.deltas.yaml", "v2/configs/entity-life/streams/entity.snapshots.yaml"] + _el_prog("entity_materializer"), [ENTITY_REQ, "RQ-EVENT-BUS-E1-E8-001"], ENTITY_TESTS, "旧物化器（entity.deltas→entity.snapshots 实体表物化）→ entity-life 声明式 materializer 配置体 + entity.materializer Program（按实体键 upsert/touch/remove 的 EntityStore、派生总量、delta baseline 契约传播）"),
    "materializer.record": (ENTITY_FILES + _el_cfg("snapshot_recorder") + ["v2/configs/entity-life/streams/entity.snapshots.yaml"] + _el_prog("entity_snapshot_recorder"), [ENTITY_REQ, "RQ-SNAPSHOT-TREE-PERSIST-001"], [ENTITY_TESTS[0], ENTITY_TESTS[2]], "旧物化记录汇（订阅 entity.snapshots 留存供回放比对）→ entity-life 声明式 snapshot_recorder 配置体 + entity.snapshot_recorder Program（随引擎快照恢复逐字段保持）"),
    "sink.factor": (TRADING_FILES + _tl_cfg("performance_monitor") + _tl_cfg("feedback_delay"), [TRADING_REQ], TRADING_TESTS, "旧因子汇 → performance_monitor 产出 feedback.performance 回灌"),
    "delta.gen": (ENTITY_FILES + _el_cfg("delta_source") + ["v2/configs/entity-life/streams/entity.deltas.yaml", "v2/configs/entity-life/events/timer.yaml"] + _el_prog("entity_delta_source"), [ENTITY_REQ, "RQ-TIMER-T1-T7-001"], ENTITY_TESTS[:2], "旧实体增量源统一体（定时产出 entity.deltas：delta 语义 EntityDelta 含 base_generation）→ entity-life 声明式 delta_source 配置体 + entity.delta_source Program"),
    "dashboard_view": (["v2/ui/program_workbench.html", "v2/meta/visual.py", "v2/meta/render_frame.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas"], "旧看板视图统一体 → 工作台真实画布与视觉三层"),
    "term.display": (["v2/ui/program_workbench.html", "v2/ui/render_terminal.html", "v2/meta/render_frame.py", "v2/meta/meta_runtime.py"], ["RQ-UI-REAL-WORKBENCH-001", "RQ-DOC-TXT-20261212-B6A88E"], ["v2/tests/unified/test_p5_meta_visual_ownership.py::test_render_events_delivered_via_real_engine_to_terminal_consumer", "v2/tests/unified/test_p5_meta_visual_ownership.py::test_fixed_terminal_consumes_incremental_frames_and_code_is_constant"], "旧终端显示统一体 → 元统一体增量渲染帧 + 固定显示终端消费者"),
    "meta.self": (["v2/meta/meta_body.py", "v2/meta/program_meta.py", "v2/meta/seed.py", "v2/resources/meta/seed_core.yaml"], ["RQ-PROGRAM-META-G6-001", "RQ-DOC-TXT-20261209-3723B4"], ["v2/tests/unified/test_p3_program_meta.py::test_g1_to_g6_pipeline_renders_deterministic_json_and_real_engine_test", "v2/tests/unified/test_p5_meta_bootstrap.py::test_seed_core_under_800_lines_generates_l1_and_l1_prime"], "旧 meta.self 统一体 → 常数元统一体 + 种子核心 YAML 自举"),
    "test.runner": (["v2/runtime/test_body.py", "v2/runtime/test_registry.py"], ["RQ-TESTBODY-L1-L5-001"], ["v2/tests/unified/test_p5_test_body.py::test_l1_blackbox_and_l3_injection_and_whitebox_and_replay_and_deletion"], "旧测试执行统一体 → 同构 TestBody + 12 类测试注册表"),
    "workbench.designer": (["v2/tools/program_workbench_app.py", "v2/meta/definition_api.py", "v2/meta/interface_ops.py", "v2/meta/render_frame.py", "v2/ui/program_workbench.html"], ["RQ-UI-REAL-WORKBENCH-001", "RQ-DOC-TXT-20261123-8C4C78-API"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas", "v2/tests/unified/test_p6_human_interface.py::test_workflow_backend_generate_review_test_audit_collab_ai_search_undo_layout"], "旧设计器统一体 → 可交互工作台 + Definition API + 增量渲染"),
    "workbench.registry": (["v2/meta/definition_api.py", "v2/meta/config_reuse.py"], ["RQ-UI-CONTEXT-CREATE-001", "RQ-DOC-TXT-20261123-8C4C78-API"], ["v2/tests/unified/test_p5_four_entry.py::test_definition_api_optimistic_lock_soft_delete_and_ai_read_diff_propose"], "旧工作台注册表统一体 → Definition API 定义/版本/软删除管理"),
    "pool.command.feed": (SP_FILES + _sp_cfg("signal_pool") + ["v2/configs/signal-pool-life/streams/pool.signals.commands.yaml", "v2/configs/signal-pool-life/events/pool_command.yaml"] + _tl_prog("trade_signal_pool"), [SP_REQ], [SP_TESTS[2], SP_TESTS[3]], "旧展开版池命令馈送内聚子体（父体收命令即入队、下一 expire_scan 边界放行）→ trade_signal_pool Program 内置 pending 命令队列（不提前改池，定时边界生效；evict 走生命周期）"),
    "pool.drain": (SP_FILES + _sp_cfg("pool_drain") + ["v2/configs/signal-pool-life/streams/pool.signals.drain.yaml", "v2/configs/signal-pool-life/streams/pool.signals.yaml"] + _tl_prog("trade_pool_drain"), [SP_REQ], [SP_TESTS[4]], "旧展开版池排空/观测子体（每次池变化后的全池快照输出 pool.signals.drain）→ 独立声明式统一体 pool_drain + trade.pool_drain Program 真实订阅 pool.signals(PoolEvent)，在池条目 enter 追加/stay 更新阶段/leave 回收并产出含 keys/items 的 pool.signals.drain(PoolSnapshot)；signal_pool 不再直接产出 drain 流"),
    "alpha_signal": (TRADING_FILES + _tl_cfg("alpha_signal") + _tl_prog("trade_alpha_signal"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 alpha_signal → 新 trading-life 声明式 alpha_signal"),
    "factor_ma": (TRADING_FILES + _tl_cfg("factor_ma") + _tl_prog("trade_factor_ma"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 factor_ma → 新 trading-life 声明式 factor_ma"),
    "feedback_delay": (TRADING_FILES + _tl_cfg("feedback_delay") + _tl_prog("trade_feedback_delay"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 feedback_delay → 新 trading-life 声明式 feedback_delay"),
    "market_feed": (TRADING_FILES + _tl_cfg("market_feed") + _tl_prog("trade_market_feed"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 market_feed → 新 trading-life 声明式 market_feed"),
    "order_book": (TRADING_FILES + _tl_cfg("order_book") + _tl_prog("trade_order_book"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 order_book → 新 trading-life 声明式 order_book"),
    "performance_monitor": (TRADING_FILES + _tl_cfg("performance_monitor") + _tl_prog("trade_performance_monitor"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 performance_monitor → 新 trading-life 声明式 performance_monitor"),
    "position_account": (TRADING_FILES + _tl_cfg("position_account") + _tl_prog("trade_position_account"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 position_account → 新 trading-life 声明式 position_account"),
    "risk_gate": (TRADING_FILES + _tl_cfg("risk_gate") + _tl_prog("trade_risk_gate"), [TRADING_REQ], TRADING_TESTS, "旧交易实例 risk_gate → 新 trading-life 声明式 risk_gate"),
}

TRADING_STAGE_BODIES = frozenset({"tick_source", "delay_feedback", "src.signal", "factor_calc", "factor.perf", "sink.factor", "exec.order", "signal_pool", "pool.command.feed", "pool.drain", "delta.gen", "materializer", "materializer.record"})

STREAM_MAP: dict[str, tuple[list[str], list[str], list[str], str]] = {
    "market.bars": (["v2/configs/trading-life/streams/market.bars.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "行情流契约 → trading-life market.bars"),
    "factor.ma": (["v2/configs/trading-life/streams/factor.ma.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "因子流 → trading-life factor.ma"),
    "factor.ma20": (["v2/configs/trading-life/streams/factor.ma.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "旧 20 日均线因子流 → trading-life factor.ma"),
    "factor.signal": (["v2/configs/trading-life/streams/trade.signals.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "旧信号流 → trading-life trade.signals"),
    "factor.perf": (["v2/configs/trading-life/streams/trade.performance.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "旧绩效流 → trading-life trade.performance"),
    "feedback.signal": (["v2/configs/trading-life/streams/feedback.performance.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "旧反馈流 → trading-life feedback.performance"),
    "feedback.performance": (["v2/configs/trading-life/streams/feedback.performance.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "反馈流契约 → trading-life feedback.performance"),
    "exec.order": (["v2/configs/trading-life/streams/trade.orders.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "旧委托流 → trading-life trade.orders"),
    "exec.fills": (["v2/configs/trading-life/streams/exec.fills.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "成交流 → trading-life exec.fills"),
    "trade.signals": (["v2/configs/trading-life/streams/trade.signals.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "交易信号流 → trading-life trade.signals"),
    "trade.orders": (["v2/configs/trading-life/streams/trade.orders.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "交易委托流 → trading-life trade.orders"),
    "trade.account": (["v2/configs/trading-life/streams/trade.account.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "账户流 → trading-life trade.account"),
    "trade.performance": (["v2/configs/trading-life/streams/trade.performance.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "绩效流 → trading-life trade.performance"),
    "engine.to_bus": (["v2/configs/trading-life/streams/engine.to_bus.yaml"], [TRADING_REQ, "RQ-EVENT-BUS-E1-E8-001"], TRADING_TESTS[:1], "引擎总线流 → trading-life engine.to_bus"),
    "engine.runtime": (["v2/meta/visual.py", "v2/tools/program_workbench_app.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas"], "旧运行时流 → 工作台 state/runtime_view 真实引擎视图"),
    "entity.snapshots": (["v2/configs/entity-life/streams/entity.snapshots.yaml"] + _el_prog("entity_snapshot_recorder"), [ENTITY_REQ, "RQ-SNAPSHOT-TREE-PERSIST-001"], [ENTITY_TESTS[0], ENTITY_TESTS[2]], "实体快照流契约 → entity-life entity.snapshots 流 + snapshot_recorder Program/引擎树形快照"),
    "entity.deltas": (["v2/configs/entity-life/streams/entity.deltas.yaml"] + _el_prog("entity_delta_source"), [ENTITY_REQ, "RQ-EVENT-BUS-E1-E8-001"], ENTITY_TESTS[:2], "实体增量流契约（deltaBaseline/pendingCapacity）→ entity-life entity.deltas 流 + delta_source Program；引擎总线传播 delta 基线并支持 resync"),
    "meta.bodies.generated": (["v2/meta/program_meta.py"], ["RQ-PROGRAM-META-G6-001"], ["v2/tests/unified/test_p3_program_meta.py::test_g1_to_g6_pipeline_renders_deterministic_json_and_real_engine_test"], "旧生成统一体流 → ProgramMeta 确定性 JSON 产物"),
    "meta.config.changes": (["v2/meta/config_transaction.py"], ["RQ-CONFIG-TRANSACTION-001"], ["v2/tests/unified/test_p4_config_transaction.py::test_candidate_isolation_validation_atomic_publish_and_rollback"], "配置变更流 → 配置事务候选/原子发布"),
    "meta.problems": (["v2/meta/declarative_checks.py", "v2/meta/boundary.py"], ["RQ-RES-DECLARATIVE-ONLY-001", "RQ-DOC-TXT-20261212-538578"], ["v2/tests/unified/test_p4_resource_declarative_boundary.py::test_workbench_rejects_behavior_kind_and_checks_declarative_resources"], "问题流 → 声明式校验问题与三层结界"),
    "meta.render.frames": (["v2/meta/render_frame.py"], ["RQ-DOC-TXT-20261212-B6A88E"], ["v2/tests/unified/test_p5_meta_visual_ownership.py::test_meta_ui_is_infinite_canvas_and_meta_fn_builds_incremental_frames_pure"], "渲染帧流 → 元统一体增量渲染帧"),
    "dashboard.frames": (["v2/ui/program_workbench.html", "v2/meta/visual.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas"], "看板帧流 → 工作台真实画布渲染"),
    "designer.commands": (["v2/meta/definition_api.py", "v2/meta/interface_ops.py", "v2/tools/program_workbench_app.py"], ["RQ-DOC-TXT-20261123-2962BD", "RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_human_interface.py::test_workflow_backend_generate_review_test_audit_collab_ai_search_undo_layout"], "设计器命令流 → 工作台检查器/定义 API 操作"),
    "designer.render.frames": (["v2/meta/render_frame.py", "v2/ui/program_workbench.html"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p5_meta_visual_ownership.py::test_meta_ui_is_infinite_canvas_and_meta_fn_builds_incremental_frames_pure"], "设计器渲染帧 → 增量渲染帧/工作台画布"),
    "registry.commands": (["v2/meta/definition_api.py"], ["RQ-DOC-TXT-20261123-8C4C78-API"], ["v2/tests/unified/test_p5_four_entry.py::test_definition_api_optimistic_lock_soft_delete_and_ai_read_diff_propose"], "注册表命令 → Definition API"),
    "registry.results": (["v2/meta/definition_api.py"], ["RQ-DOC-TXT-20261123-8C4C78-API"], ["v2/tests/unified/test_p5_four_entry.py::test_definition_api_optimistic_lock_soft_delete_and_ai_read_diff_propose"], "注册表结果 → Definition API 返回"),
    "pool.signals": (["v2/configs/signal-pool-life/streams/pool.signals.yaml"] + _tl_prog("trade_signal_pool"), [SP_REQ], SP_TESTS, "旧信号池事件流契约 → signal-pool-life pool.signals 流 + trade.signal_pool Program 五阶段事件"),
    "pool.signals.commands": (["v2/configs/signal-pool-life/streams/pool.signals.commands.yaml", "v2/configs/signal-pool-life/events/pool_command.yaml"] + _tl_prog("trade_signal_pool"), [SP_REQ], [SP_TESTS[2], SP_TESTS[3]], "旧信号池命令流契约 → signal-pool-life pool.signals.commands 流 + PoolCommand 事件 + Program 延迟队列"),
    "pool.signals.drain": (["v2/configs/signal-pool-life/streams/pool.signals.drain.yaml", "v2/configs/signal-pool-life/bodies/pool_drain/body.yaml"] + _tl_prog("trade_pool_drain"), [SP_REQ], [SP_TESTS[4]], "旧信号池排空流契约 → signal-pool-life pool.signals.drain 流 + 独立 pool_drain 统一体/Program drain 快照 emit"),
    "test.requests": (["v2/runtime/test_body.py"], ["RQ-TESTBODY-L1-L5-001"], ["v2/tests/unified/test_p5_test_body.py::test_l1_blackbox_and_l3_injection_and_whitebox_and_replay_and_deletion"], "测试请求流 → TestBody 请求事件"),
    "test.results": (["v2/runtime/test_registry.py", "v2/runtime/test_body.py"], ["RQ-TESTBODY-L1-L5-001"], ["v2/tests/unified/test_p5_test_body.py::test_all_twelve_test_classes_have_declared_result_kinds"], "测试结果流 → TestBody 结果事件"),
}

EVENT_MAP: dict[str, tuple[list[str], list[str], list[str], str]] = {
    "timer_event": (["v2/configs/trading-life/events/timer.yaml", "v2/engine/timer.py"], ["RQ-TIMER-T1-T7-001"], ["v2/tests/unified/test_p2_timer.py::test_cancel_only_target_body_and_kind"], "定时事件 → 配置 timer 事件 + 引擎唯一定时器堆"),
    "bar_event": (["v2/configs/trading-life/events/timer.yaml", "v2/resources/programs/trade_market_feed.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "行情事件 → trading-life 周期 tick/行情流"),
    "signal_event": (["v2/configs/trading-life/streams/trade.signals.yaml", "v2/resources/programs/trade_alpha_signal.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "信号事件 → trade.signals"),
    "order_event": (["v2/configs/trading-life/streams/trade.orders.yaml", "v2/resources/programs/trade_order_book.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "委托事件 → trade.orders"),
    "fill_event": (["v2/configs/trading-life/streams/exec.fills.yaml", "v2/resources/programs/trade_order_book.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "成交事件 → exec.fills"),
    "account_event": (["v2/configs/trading-life/streams/trade.account.yaml", "v2/resources/programs/trade_position_account.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "账户事件 → trade.account"),
    "factor_event": (["v2/configs/trading-life/streams/factor.ma.yaml", "v2/resources/programs/trade_factor_ma.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "因子事件 → factor.ma"),
    "feedback_event": (["v2/configs/trading-life/streams/feedback.performance.yaml", "v2/resources/programs/trade_feedback_delay.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "反馈事件 → feedback.performance"),
    "performance_event": (["v2/configs/trading-life/streams/trade.performance.yaml", "v2/resources/programs/trade_performance_monitor.yaml"], [TRADING_REQ], TRADING_TESTS[:2], "绩效事件 → trade.performance"),
    "pool_event": (["v2/configs/signal-pool-life/streams/pool.signals.yaml", "v2/configs/signal-pool-life/bodies/pool_drain/body.yaml", "v2/configs/signal-pool-life/events/timer.yaml"] + _tl_prog("trade_signal_pool") + _tl_prog("trade_pool_drain"), [SP_REQ], [SP_TESTS[0], SP_TESTS[4]], "旧信号池事件契约 → signal-pool-life pool.signals 事件流（候选/入池/停留/到期/离开/evict）"),
    "pool_command": (["v2/configs/signal-pool-life/events/pool_command.yaml", "v2/configs/signal-pool-life/streams/pool.signals.commands.yaml"] + _tl_prog("trade_signal_pool"), [SP_REQ], [SP_TESTS[2], SP_TESTS[3]], "旧信号池命令事件契约 PoolCommand → signal-pool-life pool_command 事件 + Program 定时边界生效/evict 生命周期"),
    "entity_snapshot": (["v2/configs/entity-life/streams/entity.snapshots.yaml"] + _el_prog("entity_snapshot_recorder") + ["v2/engine/snapshot.py"], [ENTITY_REQ, "RQ-SNAPSHOT-TREE-PERSIST-001"], [ENTITY_TESTS[0], ENTITY_TESTS[2]], "实体快照事件 → entity-life entity.snapshots 流 + snapshot_recorder Program + 引擎树形快照"),
    "entity_delta": (["v2/configs/entity-life/streams/entity.deltas.yaml"] + _el_prog("entity_delta_source") + ["v2/core/program_runtime.py"], [ENTITY_REQ, "RQ-EVENT-BUS-E1-E8-001"], ENTITY_TESTS[:2], "实体增量事件 EntityDelta（delta 语义）→ entity-life entity.deltas 流 + delta_source Program + 内核契约传播"),
    "config_change": (["v2/meta/config_transaction.py"], ["RQ-CONFIG-TRANSACTION-001"], ["v2/tests/unified/test_p4_config_transaction.py::test_candidate_isolation_validation_atomic_publish_and_rollback"], "配置变更事件 → 配置事务"),
    "designer_command": (["v2/meta/definition_api.py", "v2/meta/interface_ops.py"], ["RQ-DOC-TXT-20261123-2962BD"], ["v2/tests/unified/test_p6_human_interface.py::test_workflow_backend_generate_review_test_audit_collab_ai_search_undo_layout"], "设计器命令事件 → 工作台操作接口"),
    "designer_render_frame": (["v2/meta/render_frame.py"], ["RQ-DOC-TXT-20261212-B6A88E"], ["v2/tests/unified/test_p5_meta_visual_ownership.py::test_meta_ui_is_infinite_canvas_and_meta_fn_builds_incremental_frames_pure"], "设计器渲染帧事件 → 增量渲染帧"),
    "render_frame": (["v2/meta/render_frame.py"], ["RQ-DOC-TXT-20261212-B6A88E"], ["v2/tests/unified/test_p5_meta_visual_ownership.py::test_meta_ui_is_infinite_canvas_and_meta_fn_builds_incremental_frames_pure"], "渲染帧事件 → 增量渲染帧"),
    "registry_command": (["v2/meta/definition_api.py"], ["RQ-DOC-TXT-20261123-8C4C78-API"], ["v2/tests/unified/test_p5_four_entry.py::test_definition_api_optimistic_lock_soft_delete_and_ai_read_diff_propose"], "注册表命令事件 → Definition API"),
    "registry_result": (["v2/meta/definition_api.py"], ["RQ-DOC-TXT-20261123-8C4C78-API"], ["v2/tests/unified/test_p5_four_entry.py::test_definition_api_optimistic_lock_soft_delete_and_ai_read_diff_propose"], "注册表结果事件 → Definition API"),
    "bodies_generated": (["v2/meta/program_meta.py"], ["RQ-PROGRAM-META-G6-001"], ["v2/tests/unified/test_p3_program_meta.py::test_g1_to_g6_pipeline_renders_deterministic_json_and_real_engine_test"], "生成事件 → ProgramMeta 产物"),
    "runtime_sample": (["v2/tools/program_workbench_app.py", "v2/runtime/program_spawn.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p3_program_spawn.py::test_spawn_program_from_config_dir_real_engine"], "运行样本事件 → 工作台运行样本/程序装配入口"),
}

EXACT_MAP: dict[str, tuple[str, list[str], list[str], list[str], str]] = {
    # disposition, replaced_by, requirements, test_ids, note
    "v2/growth.py": ("replaced-kernel", ["v2/evolution.py"], ["RQ-DOC-TXT-20261123-8C4C78"], ["v2/tests/unified/test_p4_lifecycle.py::test_six_state_sequence_persists_and_audits_each_transition"], "旧成长/演化模块 → v2/evolution.py 生命周期与审计时间线"),
    "v2/pipeline.py": ("replaced-kernel", ["v2/tools/unified_entry.py", "v2/tools/four_entry_worker.py"], ["RQ-PROGRAM-META-G6-001"], ["v2/tests/unified/test_p5_four_entry.py::test_four_entries_independent_processes_same_hashes_and_lifecycle_source"], "旧生成流水线 → 四入口统一入口与定义 API 管线"),
    "v2/meta/canvas.py": ("replaced-kernel", ["v2/ui/program_workbench.html", "v2/ui/canvas_design.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas"], "旧画布 Python 模块 → 真实浏览器画布与画布设计模块"),
    "v2/meta/codegen.py": ("banned-mechanism", ["v2/meta/program_meta.py", "v2/core/compiler.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_p4_resource_declarative_boundary.py::test_legacy_business_generators_deleted_and_gates_pass"], "旧 Python 代码生成器属禁止项 → ProgramMeta 确定性 JSON 产物与声明式编译"),
    "v2/ui/viewport.py": ("replaced-kernel", ["v2/ui/program_workbench.html", "v2/ui/canvas_design.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas"], "旧视口模块 → 工作台无限画布视口"),
    "v2/resources/operators.py": ("banned-mechanism", ["v2/core/interpreter.py", "v2/resources/programs/trade_factor_ma.yaml", "v2/resources/programs/window_guard.yaml"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_p1_interpreter.py::test_window_max_keeps_latest_three_and_emit_reads_state", "v2/tests/unified/test_p4_resource_declarative_boundary.py::test_resource_loader_only_serves_declarative_programs_and_rejects_legacy_refs"], "旧业务算子 Python 表属禁止项 → 声明式解释器 + Program YAML 资源"),
    "v2/resources/codegen_templates.py": ("banned-mechanism", ["v2/meta/program_meta.py", "v2/core/compiler.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_p4_resource_declarative_boundary.py::test_legacy_business_generators_deleted_and_gates_pass"], "旧业务代码模板属禁止项 → 声明式编译与确定性产物"),
    "v2/resources/behavior_catalog.json": ("banned-mechanism", ["v2/core/program_schema.py", "v2/core/interpreter.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_p1_effects.py::test_unknown_expression_operator_rejected"], "旧 behavior.kind 行为目录属禁止项 → program_schema 固定原语与解释器"),
    "v2/resources/workbench_ops.py": ("banned-mechanism", ["v2/meta/interface_ops.py", "v2/tools/program_workbench_app.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_human_interface.py::test_workflow_backend_generate_review_test_audit_collab_ai_search_undo_layout"], "旧工作台业务操作 Python → 工作台接口操作与 HTTP 应用"),
    "v2/runtime/control.py": ("replaced-kernel", ["v2/meta/lifecycle.py"], ["RQ-DOC-TXT-20261123-8C4C78"], ["v2/tests/unified/test_p4_lifecycle.py::test_six_state_sequence_persists_and_audits_each_transition"], "旧控制模块 → 生命周期六态控制与审计"),
    "v2/runtime/definition_tests.py": ("replaced-kernel", ["v2/meta/definition_api.py"], ["RQ-DOC-TXT-20261123-8C4C78-API"], ["v2/tests/unified/test_p5_four_entry.py::test_definition_api_rejects_skip_ai_forbidden_and_direct_publish"], "旧定义测试 → Definition API 定义/测试门禁"),
    "v2/runtime/governance.py": ("replaced-kernel", ["v2/meta/lifecycle.py", "v2/evolution.py"], ["RQ-DOC-TXT-20261123-8C4C78"], ["v2/tests/unified/test_p4_lifecycle.py::test_skip_and_backward_transitions_rejected_without_state_change"], "旧治理模块 → 生命周期状态机与演化审计"),
    "v2/runtime/life_gate.py": ("replaced-kernel", ["v2/meta/lifecycle.py"], ["RQ-DOC-TXT-20261123-8C4C78"], ["v2/tests/unified/test_p4_lifecycle.py::test_missing_or_false_evidence_rejected_atomic"], "旧生命门 → 六态证据门禁"),
    "v2/runtime/refactor_gates.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_arch_gate.py::test_core_boundary_artifact_hash_and_delete_check_really_reject"], "旧重构门禁脚本 → arch_gate 核心边界/删除检查门禁"),
    "v2/runtime/resilience.py": ("replaced-kernel", ["v2/meta/boundary.py", "v2/meta/completion.py"], ["RQ-DOC-TXT-20261212-538578"], ["v2/tests/unified/test_p5_boundary_layers.py::test_boundary_gate_serial_protocol_colorbody_life_all_pass_and_cannot_skip"], "旧弹性模块 → 三层结界与完成六件事体检"),
    "v2/runtime/spawn.py": ("replaced-kernel", ["v2/runtime/program_spawn.py"], ["RQ-PROGRAM-ENGINE-INTEGRATION-001"], ["v2/tests/unified/test_p3_program_spawn.py::test_spawn_program_from_config_dir_real_engine"], "旧运行时装配 → program_spawn 配置目录真实引擎装配"),
    "v2/runtime/trading_data.py": ("replaced-config", ["v2/configs/trading-life/project.yaml", "v2/resources/programs/trade_market_feed.yaml"], [TRADING_REQ], TRADING_TESTS[:1], "旧交易数据模块 → trading-life 声明式配置与行情 Program"),
    "v2/runtime/viz_test_runner.py": ("replaced-kernel", ["v2/meta/visual.py"], ["RQ-DOC-TXT-20261211-4126F2"], ["v2/tests/unified/test_p5_visual_layers.py::test_common_layer_is_fixed_pure_function_with_15_elements_and_personal_slots"], "旧可视化测试运行器 → 可视化两层纯函数与模板校验"),
    "v2/seal/port_linter.py": ("replaced-kernel", ["v2/seal/formation.py", "v2/core/program_schema.py"], ["RQ-PORT-DECLARED-001"], ["v2/tests/unified/test_p1_effects.py::test_undelared_output_port_rejected_at_compile_time"], "旧端口 linter → 阵法校验与编译期端口静态检查"),
    "v2/seal/port_registry.py": ("replaced-kernel", ["v2/seal/formation.py", "v2/core/compiler.py"], ["RQ-PORT-DECLARED-001"], ["v2/tests/unified/test_p2_compiler.py::test_pure_container_without_forward_map_rejected_not_silently_retained"], "旧端口注册表 → 阵法端口/键合校验"),
    "v2/seal/v14_linter.py": ("replaced-kernel", ["v2/seal/self_lock.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_self_lock.py::test_real_repo_self_lock_passes_auto_layers_and_reports_human_approval_pending"], "旧 v14 linter → 最小自锁五层门禁"),
    "v2/seeds/seed_core.py": ("replaced-config", ["v2/resources/meta/seed_core.yaml", "v2/meta/seed.py"], ["RQ-DOC-TXT-20261209-3723B4"], ["v2/tests/unified/test_p5_meta_bootstrap.py::test_seed_core_under_800_lines_generates_l1_and_l1_prime"], "旧 Python 种子核心 → YAML 声明式种子核心 + 自举加载"),
    "v2/seeds/__init__.py": ("replaced-config", ["v2/resources/meta/seed_core.yaml", "v2/meta/seed.py"], ["RQ-DOC-TXT-20261209-3723B4"], ["v2/tests/unified/test_p5_meta_bootstrap.py::test_seed_core_under_800_lines_generates_l1_and_l1_prime"], "旧种子包入口 → YAML 种子核心加载入口"),
}

OLD_TOOLS: dict[str, tuple[str, list[str], list[str], list[str], str]] = {
    "archive.py": ("process-retired", ["v2/tools/review_packet.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_review_packet.py::test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates"], "旧归档脚本 → review_packet 未签审核包"),
    "bootstrap_probe.py": ("replaced-kernel", ["v2/meta/seed.py"], ["RQ-DOC-TXT-20261209-3723B4"], ["v2/tests/unified/test_p5_meta_bootstrap.py::test_b3_l1_vs_l1_prime_behavior_equal_on_20_configs"], "旧自举探针 → seed.bootstrap_report 与 L1/L1′ 行为等价测试"),
    "ci_r1_r7.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_requirements_gate_rejects_missing_docs_and_fake_quote"], "旧 CI 门禁脚本 → arch_gate 门禁阶段"),
    "claims_audit.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_test_evidence_uses_real_pytest_and_rejects_static_only"], "旧声明审计 → arch_gate requirements/test-evidence"),
    "doc_drift_audit.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_requirements_gate_rejects_missing_docs_and_fake_quote"], "旧文档漂移审计 → arch_gate requirements 文档覆盖检查"),
    "docs_clause_matrix.py": ("process-retired", ["v2/tools/arch_gate.py", "v2/tests/unified/requirements.yaml"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_requirements_gate_rejects_missing_docs_and_fake_quote"], "旧条款矩阵 → 唯一需求清单 requirements.yaml + requirements 门禁"),
    "effect_review.py": ("process-retired", ["v2/tools/review_packet.py", "v2/meta/boundary.py"], ["RQ-DOC-TXT-20261212-538578"], ["v2/tests/unified/test_p5_boundary_layers.py::test_boundary_gate_serial_protocol_colorbody_life_all_pass_and_cannot_skip"], "旧效果审查 → 三层结界 + 审核包"),
    "evidence.py": ("process-retired", ["v2/tools/review_packet.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_review_packet.py::test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates"], "旧证据脚本 → review_packet 与 evidence-manifest"),
    "h2_cli_exhaustive.py": ("process-retired", ["v2/tools/unified_entry.py"], ["RQ-PROGRAM-META-G6-001"], ["v2/tests/unified/test_p5_four_entry.py::test_cli_terminal_and_legacy_worker_all_route_through_definition_api"], "旧 CLI 穷举 → unified_entry 四入口统一入口"),
    "human_review_packet.py": ("process-retired", ["v2/tools/review_packet.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_review_packet.py::test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates"], "旧人工审核包 → 未签 review_packet（不代签）"),
    "independence_check.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_core_boundary_artifact_hash_and_delete_check_really_reject"], "旧独立性检查 → arch_gate 核心边界门禁"),
    "independent_oracle.py": ("replaced-kernel", ["v2/meta/declarative_checks.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_p4_resource_declarative_boundary.py::test_workbench_rejects_behavior_kind_and_checks_declarative_resources"], "旧独立预言机 → 声明式检查"),
    "lock_fixed_staging.py": ("replaced-kernel", ["v2/seal/self_lock.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_self_lock.py::test_real_repo_self_lock_passes_auto_layers_and_reports_human_approval_pending"], "旧锁暂存脚本 → 自锁基线 pending_amendment"),
    "lock.py": ("replaced-kernel", ["v2/seal/self_lock.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_self_lock.py::test_tampered_baseline_and_forbidden_meta_are_rejected"], "旧锁工具 → 最小自锁五层"),
    "lock_trust_root.py": ("replaced-kernel", ["v2/seal/self_lock.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_self_lock.py::test_l1_type_lock_and_l4_runtime_assertion_detect_tamper"], "旧锁信任根 → self_lock 手写信任根"),
    "loc.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_arch_gate.py::test_core_boundary_artifact_hash_and_delete_check_really_reject"], "旧行数统计 → arch_gate core-boundary 行数预算"),
    "p2e_numeric_golden.py": ("replaced-kernel", ["v2/core/interpreter.py"], ["RQ-SIXSLOT-PRIMITIVES-001"], ["v2/tests/unified/test_p1_interpreter.py::test_window_max_keeps_latest_three_and_emit_reads_state"], "旧数值黄金用例 → 声明式解释器行为测试"),
    "progress_archive.py": ("process-retired", ["v2/tools/review_packet.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_review_packet.py::test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates"], "旧进度归档 → 审核包/证据清单"),
    "progress_board.py": ("process-retired", ["v2/tools/review_packet.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_review_packet.py::test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates"], "旧进度板 → 审核包绑定提交与门禁"),
    "report_consistency.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_requirements_gate_rejects_missing_docs_and_fake_quote"], "旧报告一致性脚本 → arch_gate 证据哈希绑定"),
    "rollback_to_seed.py": ("replaced-kernel", ["v2/meta/config_transaction.py"], ["RQ-CONFIG-TRANSACTION-001"], ["v2/tests/unified/test_p4_config_transaction.py::test_candidate_isolation_validation_atomic_publish_and_rollback"], "旧回滚种子 → 配置事务原子发布/回滚"),
    "six_evidence.py": ("replaced-kernel", ["v2/meta/completion.py"], ["RQ-DOC-TXT-20261211-C3C7A3"], ["v2/tests/unified/test_p6_sync_and_completion.py::test_completion_six_checks_all_green_and_single_body_c6_red"], "旧六证据脚本 → 完成看六件事真实体检"),
    "stage34_evidence.py": ("replaced-kernel", ["v2/meta/completion.py"], ["RQ-DOC-TXT-20261211-C3C7A3"], ["v2/tests/unified/test_p6_sync_and_completion.py::test_completion_six_checks_all_green_and_single_body_c6_red"], "旧阶段验收证据 → 完成六件事与三层结界"),
    "stage3_live_deploy.py": ("replaced-kernel", ["v2/meta/config_transaction.py"], ["RQ-CONFIG-TRANSACTION-001"], ["v2/tests/unified/test_p4_config_transaction.py::test_invalid_candidate_rejected_without_touching_active_config"], "旧发布脚本 → 隔离候选原子发布"),
    "stage4_independent.py": ("process-retired", ["v2/tools/review_packet.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_review_packet.py::test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates"], "旧独立阶段脚本 → 未签审核包 + 独立审核工程师 VERDICT"),
    "static_audit.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_arch_gate.py::test_core_boundary_artifact_hash_and_delete_check_really_reject"], "旧静态审计 → arch_gate core-boundary/delete-check"),
    "stream_topology.py": ("replaced-kernel", ["v2/core/compiler.py"], ["RQ-NESTING-RULES-001"], ["v2/tests/unified/test_p2_compiler.py::test_bidirectional_subscription_cycle_without_delay_rejected"], "旧拓扑脚本 → 编译器拓扑/环检查"),
    "t28_behavior_compare.py": ("replaced-kernel", ["v2/meta/seed.py"], ["RQ-DOC-TXT-20261209-3723B4"], ["v2/tests/unified/test_p5_meta_bootstrap.py::test_b3_l1_vs_l1_prime_behavior_equal_on_20_configs"], "旧 L1 行为对比 → 自举等价测试"),
    "t28_compare.py": ("replaced-kernel", ["v2/meta/seed.py"], ["RQ-DOC-TXT-20261209-3723B4"], ["v2/tests/unified/test_p5_meta_bootstrap.py::test_b4_schema_self_describes_l1_validates_reconfig_and_reports_layers"], "旧 L1 对比 → 自举模式自描述测试"),
    "test_first_gate.py": ("process-retired", ["v2/tools/arch_gate.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_test_evidence_uses_real_pytest_and_rejects_static_only"], "旧测试先行门禁 → arch_gate test-evidence/behavior"),
    "test_layers_report.py": ("process-retired", ["v2/runtime/test_registry.py", "v2/runtime/test_body.py"], ["RQ-TESTBODY-L1-L5-001"], ["v2/tests/unified/test_p5_test_body.py::test_all_twelve_test_classes_have_declared_result_kinds"], "旧测试分层报告 → TestBody 分层与 12 类注册表"),
    "ui_e2e_browser.py": ("process-retired", ["v2/tools/program_workbench_app.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas"], "旧浏览器 E2E 脚本 → 真实 Chromium 工作台测试"),
    "v10_latency_probe.py": ("process-retired", ["v2/tools/program_workbench_app.py"], ["RQ-DOC-TXT-20261211-C3C7A3"], ["v2/tests/unified/test_p6_sync_and_completion.py::test_real_browser_sse_sync_under_100ms_and_completion_panel"], "旧延迟探针 → 真实浏览器 SSE <100ms 同步测试"),
    "verify_living_system.py": ("process-retired", ["v2/living_system/manual.py"], ["RQ-RETIRED-V2-REPLACEMENT-001"], ["v2/tests/unified/test_retired_v2_replacement.py::test_living_system_scan_auto_maps_callables_to_ten_rings_without_orphans"], "旧活生命系统校验脚本 → living_system.scan_root 十环完备映射"),
    "verify_staged.py": ("replaced-kernel", ["v2/meta/config_transaction.py"], ["RQ-CONFIG-TRANSACTION-001"], ["v2/tests/unified/test_p4_config_transaction.py::test_candidate_isolation_validation_atomic_publish_and_rollback"], "旧暂存验证 → 配置事务隔离候选校验"),
    "verify_trading_life.py": ("process-retired", ["v2/tests/unified/test_trading_life_declarative.py"], [TRADING_REQ], TRADING_TESTS, "旧交易系统校验脚本 → 声明式交易生命管线行为测试"),
}

OLD_TEST_GROUPS: list[tuple[re.Pattern[str], list[str], list[str], list[str], str]] = [
    (re.compile(r"^test_materializer$"), ["v2/tests/unified/test_entity_life_declarative.py"], [ENTITY_REQ], ENTITY_TESTS, "旧物化器测试 → entity-life 声明式 delta→snapshot→recorder 行为测试"),
    (re.compile(r"^test_signal_pool$"), ["v2/tests/unified/test_signal_pool_declarative.py"], [SP_REQ], SP_TESTS, "旧信号池测试 → signal-pool-life 声明式池生命周期行为测试"),
    (re.compile(r"^test_trading_life_system$"), ["v2/tests/unified/test_trading_life_declarative.py"], [TRADING_REQ], TRADING_TESTS, "旧交易生命系统测试 → 声明式交易生命管线行为测试"),
    (re.compile(r"^test_(materializer|signal_pool|stage1_vertical|stage2_delay_feedback)$"), ["v2/tests/unified/test_trading_life_declarative.py"], [TRADING_REQ], TRADING_TESTS, "旧交易管线环节测试 → 声明式交易生命管线行为测试"),
    (re.compile(r"^test_(backpressure_s9|state_machine|t28_bytes|determinism_strong_assertions|engine|stream_name_safety|stream_topology|env_rules|stress_stability)$"), ["v2/tests/unified/test_p2_bus_e1_e8.py", "v2/tests/unified/test_p2_snapshot_tree.py"], ["RQ-EVENT-BUS-E1-E8-001"], ["v2/tests/unified/test_p2_bus_e1_e8.py::test_e7_block_retains_bounded_pending_and_drains_without_loss", "v2/tests/unified/test_p2_snapshot_tree.py::test_restore_all_is_byte_bound_not_json_decoded"], "旧引擎/总线/背压/状态机/确定性测试 → 新总线 E1–E8、状态机与快照测试"),
    (re.compile(r"^test_(bodies|compile_elimination|module_switch|formation_block|port_linter|r102_role_derived|r103_bond_gate)$"), ["v2/tests/unified/test_p2_compiler.py", "v2/tests/unified/test_p3_modules.py"], ["RQ-NESTING-RULES-001"], ["v2/tests/unified/test_p2_compiler.py::test_pure_container_eliminated_with_explicit_full_contract_map", "v2/tests/unified/test_p3_modules.py::test_default_modules_all_on_and_disabled_omit_plan_entries"], "旧编译消除/模块开关/阵法/端口守卫测试 → 新编译器与模块零成本测试"),
    (re.compile(r"^test_(behavior_param_closure|resource_protocol|r100_protocol_properties|r101_property_provider|r104_validate_chemistry|r105_valence_ports|r106_nested_state_properties)$"), ["v2/tests/unified/test_p1_interpreter.py", "v2/tests/unified/test_p5_boundary_layers.py"], ["RQ-RES-PROTOCOL-8-METHODS-001"], ["v2/tests/unified/test_p1_effects.py::test_params_schema_type_required_and_range", "v2/tests/unified/test_p5_boundary_layers.py::test_properties_emerge_from_fields_without_role_label"], "旧资源协议/参数闭包/属性涌现测试 → 解释器与结界属性测试"),
    (re.compile(r"^test_(meta_generation|r107_artifact_hash|r108_generation_targets|r109_target_preview_hash|r110_target_hash_compare|r112_generation_all_targets|r22_role_bodies|pipeline_e2e|st2_six_names)$"), ["v2/tests/unified/test_p3_program_meta.py"], ["RQ-PROGRAM-META-G6-001"], ["v2/tests/unified/test_p3_program_meta.py::test_generate_hash_changes_with_config_and_publish_candidate_is_isolated", "v2/tests/unified/test_p3_program_meta.py::test_verify_artifact_detects_on_disk_tamper_and_stale"], "旧生成/产物哈希/目标测试 → ProgramMeta G1–G6 与产物防篡改测试"),
    (re.compile(r"^test_(lock_outside_files|lock_rework|lock_trust_root|r34_self_hardening)$"), ["v2/tests/unified/test_p5_self_lock.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_p5_self_lock.py::test_tampered_baseline_and_forbidden_meta_are_rejected"], "旧锁/自加固测试 → 自锁五层负向测试"),
    (re.compile(r"^test_(r23_t1_test_body|workbench_engine_test_body|unittest_protocol_bridge)$"), ["v2/tests/unified/test_p5_test_body.py"], ["RQ-TESTBODY-L1-L5-001"], ["v2/tests/unified/test_p5_test_body.py::test_l1_blackbox_and_l3_injection_and_whitebox_and_replay_and_deletion"], "旧 T1 测试体/unittest 桥测试 → 同构 TestBody L1–L5 行为测试"),
    (re.compile(r"^test_(dashboard_view|designer_api|r9_ui_backend|h_wb_backend_depth|r94_design_ui_gaps|r95_design_canvas_gaps|r96_control_and_history|pure_config_workbench|gate_switch_viz|protocol_visual|boundary_visual_sync|ui_interaction_completeness|ui_visualization|ui_e2e_browser|viz_template_check|r97_hot_update_and_timer|r98_meta_control_event|r99_h9_live_validation|terminal_contract)$"), ["v2/tests/unified/test_p6_workbench_ui.py", "v2/tests/unified/test_p6_human_interface.py", "v2/tests/unified/test_p5_visual_layers.py"], ["RQ-UI-REAL-WORKBENCH-001"], ["v2/tests/unified/test_p6_workbench_ui.py::test_real_chromium_workbench_run_edit_publish_rollback_and_canvas", "v2/tests/unified/test_p6_human_interface.py::test_real_browser_workflow_panels_search_ai_collab_and_layout", "v2/tests/unified/test_p5_visual_layers.py::test_workbench_exposes_same_ui_visual_three_stages_in_http_state"], "旧 UI/设计器/画布/可视化/E2E 测试 → 真实浏览器工作台与视觉三层测试"),
    (re.compile(r"^test_(governance|evolution_lifecycle|life_gate|r20_governance_gates|r114_features_and_governance|r114_six_slot_contract|stage2_fullspace|stage2_delete)$"), ["v2/tests/unified/test_p4_lifecycle.py", "v2/tests/unified/test_p5_four_entry.py", "v2/tests/unified/test_p2_compiler.py"], ["RQ-DOC-TXT-20261123-8C4C78"], ["v2/tests/unified/test_p4_lifecycle.py::test_six_state_sequence_persists_and_audits_each_transition", "v2/tests/unified/test_p5_four_entry.py::test_audit_timeline_persists_across_sessions_and_replays"], "旧治理/演化/生命周期测试 → 六态生命周期、审计与四入口测试"),
    (re.compile(r"^test_(r102_stability_gate|r111_host_scheduler|r113_life_resilience|r16_strict_gaps|r21_remaining_static|r24_static_gates|r33_delivery_packets|gate_operator_layer|anomaly_rules)$"), ["v2/tests/unified/test_arch_gate.py", "v2/tests/unified/test_p5_boundary_layers.py"], ["RQ-RES-DECLARATIVE-ONLY-001"], ["v2/tests/unified/test_arch_gate.py::test_requirements_gate_rejects_missing_docs_and_fake_quote", "v2/tests/unified/test_p5_boundary_layers.py::test_boundary_gate_serial_protocol_colorbody_life_all_pass_and_cannot_skip"], "旧稳定性/弹性/静态门禁测试 → arch_gate 门禁与结界负向测试"),
    (re.compile(r"^test_(h2_cli_exhaustive|layers_report|independence_policy|external_ref_bundle|progress_board_r19|p2e_numeric_golden|stage3_live_and_stage4_independent|stage3_stage4_growth)$"), ["v2/tests/unified/test_p5_four_entry.py", "v2/tests/unified/test_p5_review_packet.py", "v2/tests/unified/test_p4_lifecycle.py"], ["RQ-PROGRAM-META-G6-001"], ["v2/tests/unified/test_p5_four_entry.py::test_four_entries_independent_processes_same_hashes_and_lifecycle_source", "v2/tests/unified/test_p5_review_packet.py::test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates"], "旧阶段/入口/独立流程测试 → 四入口、审核包与生命周期测试"),
    (re.compile(r"^test_r(49|50|51|52|53|54|55|56|57|58|59|60|61)_"), ["v2/tests/unified/test_arch_gate.py"], ["RQ-LOCK-BASELINE-AUTO-001"], ["v2/tests/unified/test_arch_gate.py::test_requirements_gate_rejects_missing_docs_and_fake_quote"], "旧 R 轮次审核回归用例（绑定旧机制）→ 统一需求套件 + arch_gate 门禁承接"),
    (re.compile(r"^test_(living_system|constraint_table_count|constraint_static_r18|body_form|audit_concurrency_persistence|k5_soft_warning)$"), ["v2/tests/unified/test_retired_v2_replacement.py"], ["RQ-RETIRED-V2-REPLACEMENT-001"], ["v2/tests/unified/test_retired_v2_replacement.py::test_living_system_scan_auto_maps_callables_to_ten_rings_without_orphans", "v2/tests/unified/test_retired_v2_replacement.py::test_constraint_table_99_rows_12_groups_and_canvas_render_frame_incremental", "v2/tests/unified/test_retired_v2_replacement.py::test_body_form_derives_in_out_fn_state_timer_children_from_declarative_fields", "v2/tests/unified/test_retired_v2_replacement.py::test_audit_chain_persists_and_concurrent_appends_keep_hash_chain", "v2/tests/unified/test_retired_v2_replacement.py::test_k5_soft_warning_only_warns_and_never_fails_validation"], "旧缺口能力测试 → 新替代行为测试（活生命系统十环映射、约束总表核对、体表单派生等）"),
    (re.compile(r"^(stub|test-first-manifest\.json)$"), ["v2/migration/retired_v2_classification.yaml", "v2/tests/unified/requirements.yaml"], ["RQ-RETIRED-V2-REPLACEMENT-001"], ["v2/tests/unified/test_retired_v2_replacement.py::test_every_retired_v2_file_is_classified_with_existing_replacement"], "旧测试桩/旧 test-first 清单 → 唯一需求清单与分类台账"),
]


def retired_paths(root: Path = ROOT) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "diff", "--name-status", f"{BASE_COMMIT}..{RETIRED_COMMIT}", "--", "v2"],
                         capture_output=True, text=True, timeout=60, check=True)
    paths: list[str] = []
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].strip() == "D":
            paths.append(parts[1].strip())
    return sorted(paths)


def _body_name(rel: str) -> str | None:
    m = re.match(r"^(?:config|config-unfolded|systems/trading-life/config)/bodies/([^/]+)/body\.yaml$", rel)
    return m.group(1) if m else None


def _entry(path: str) -> dict[str, Any]:
    rel = path[len("v2/"):]
    bid = _body_name(rel)
    if bid is not None:
        if bid not in BODY_MAP and bid not in BODY_MAP:
            raise KeyError(f"未登记旧统一体: {bid}")
        files, reqs, tests, note = BODY_MAP[bid]
        disp = "replaced-config" if files else "open-gap"
        eq = "declarative-stage" if (files and bid in TRADING_STAGE_BODIES) else ("direct-config" if files else "open-gap")
        return {"path": path, "family": "old-body-config", "old_capability": f"旧统一体 {bid}", "disposition": disp, "equivalence": eq, "replaced_by": files, "requirements": reqs, "test_ids": tests, "note": note, **({"gap_note": note} if not files else {})}
    m = re.match(r"^(?:config|config-unfolded|systems/trading-life/config)/bodies/([^/]+)/tests/tests\.json$", rel)
    if m:
        bid = m.group(1)
        if bid in ("delta.gen", "materializer", "materializer.record"):
            return {"path": path, "family": "old-body-tests", "old_capability": f"旧统一体 {bid} 的 tests.json 场景", "disposition": "test-migrated", "equivalence": "test-capability", "replaced_by": ["v2/tests/unified/test_entity_life_declarative.py", "v2/resources/programs/entity_delta_source.yaml", "v2/resources/programs/entity_materializer.yaml", "v2/resources/programs/entity_snapshot_recorder.yaml"], "requirements": [ENTITY_REQ], "test_ids": ENTITY_TESTS, "note": f"旧 {bid} tests.json 场景 → entity-life 声明式 Program selfTest 字段 + 行为测试"}
        if bid in ("signal_pool", "pool.command.feed", "pool.drain"):
            return {"path": path, "family": "old-body-tests", "old_capability": f"旧统一体 {bid} 的 tests.json 场景", "disposition": "test-migrated", "equivalence": "test-capability", "replaced_by": ["v2/tests/unified/test_signal_pool_declarative.py", "v2/resources/programs/trade_signal_pool.yaml"], "requirements": [SP_REQ], "test_ids": SP_TESTS, "note": f"旧 {bid} tests.json 场景 → trade.signal_pool Program selfTest 字段 + signal-pool-life 行为测试"}
        return {"path": path, "family": "old-body-tests", "old_capability": f"旧统一体 {bid} 的 tests.json 场景", "disposition": "test-migrated", "equivalence": "test-capability", "replaced_by": ["v2/runtime/test_body.py", "v2/runtime/test_registry.py"], "requirements": ["RQ-TESTBODY-L1-L5-001"], "test_ids": ["v2/tests/unified/test_p5_test_body.py::test_l1_blackbox_and_l3_injection_and_whitebox_and_replay_and_deletion"], "note": "旧 body 级 tests.json → Program 资源 selfTest 字段 + 同构 TestBody L1–L5 行为测试"}
    m = re.match(r"^(?:config|config-unfolded|systems/trading-life/config)/streams/([^/]+)\.yaml$", rel)
    if m:
        name = m.group(1)
        if name not in STREAM_MAP:
            raise KeyError(f"未登记旧流契约: {name}")
        files, reqs, tests, note = STREAM_MAP[name]
        return {"path": path, "family": "old-stream-contract", "old_capability": f"旧流契约 {name}", "disposition": "replaced-config" if files else "open-gap", "equivalence": "direct-config" if files else "open-gap", "replaced_by": files, "requirements": reqs, "test_ids": tests, "note": note, **({"gap_note": note} if not files else {})}
    m = re.match(r"^(?:config|config-unfolded|systems/trading-life/config)/events/([^/]+)\.yaml$", rel)
    if m:
        name = m.group(1)
        if name not in EVENT_MAP:
            raise KeyError(f"未登记旧事件契约: {name}")
        files, reqs, tests, note = EVENT_MAP[name]
        return {"path": path, "family": "old-event-contract", "old_capability": f"旧事件契约 {name}", "disposition": "replaced-config" if files else "open-gap", "equivalence": "direct-config" if files else "open-gap", "replaced_by": files, "requirements": reqs, "test_ids": tests, "note": note, **({"gap_note": note} if not files else {})}
    if rel == "systems/trading-life/config/project.yaml":
        return {"path": path, "family": "old-project-config", "old_capability": "旧 trading-life 工程配置", "disposition": "replaced-config", "equivalence": "direct-config", "replaced_by": ["v2/configs/trading-life/project.yaml"], "requirements": [TRADING_REQ], "test_ids": TRADING_TESTS[:1], "note": "旧 trading-life 工程 → 新 v2/configs/trading-life/project.yaml"}
    if rel == "config-unfolded/project.yaml":
        return {"path": path, "family": "old-unfolded-config", "old_capability": "旧展开工程配置", "disposition": "replaced-config", "equivalence": "direct-config", "replaced_by": ["v2/config/project.yaml", "v2/meta/config_reuse.py"], "requirements": ["RQ-CONFIG-REUSE-001"], "test_ids": ["v2/tests/unified/test_p3_config_reuse.py::test_extends_mixin_include_and_fragment_merge_with_override"], "note": "旧手工展开工程 → config_reuse 纯数据合并/展开能力"}
    if rel == "config-unfolded/README.md":
        return {"path": path, "family": "old-unfolded-config", "old_capability": "旧展开目录说明", "disposition": "replaced-config", "equivalence": "direct-config", "replaced_by": ["v2/meta/config_reuse.py"], "requirements": ["RQ-CONFIG-REUSE-001"], "test_ids": ["v2/tests/unified/test_p3_config_reuse.py::test_template_macro_substitution_and_nested_children"], "note": "旧手工展开目录由 config_reuse 宏/模板展开替代"}
    if re.match(r"^artifacts/.+\.generated\.(py|txt)$", rel) or re.match(r"^systems/trading-life/artifacts/.+\.generated\.(py|txt)$", rel):
        return {"path": path, "family": "old-generated-artifact", "old_capability": "旧 Python 生成产物", "disposition": "banned-mechanism", "equivalence": "banned", "replaced_by": ["v2/meta/program_meta.py", "v2/artifacts/bf9aba3511ef9bbb.plan.json"], "requirements": ["RQ-PROGRAM-META-G6-001"], "test_ids": ["v2/tests/unified/test_p3_program_meta.py::test_g1_to_g6_pipeline_renders_deterministic_json_and_real_engine_test"], "note": "旧 .generated.py/.txt 业务代码产物属禁止项 → ProgramMeta 确定性 JSON 产物与 artifact-hash 门禁"}
    if path in EXACT_MAP:
        disp, files, reqs, tests, note = EXACT_MAP[path]
        return {"path": path, "family": "old-python-module", "old_capability": f"旧实现模块 {Path(path).name}", "disposition": disp, "equivalence": "kernel-capability" if disp.startswith("replaced") else ("banned" if disp == "banned-mechanism" else "process"), "replaced_by": files, "requirements": reqs, "test_ids": tests, "note": note}
    m = re.match(r"^tools/([^/]+)$", rel)
    if m and m.group(1) in OLD_TOOLS:
        disp, files, reqs, tests, note = OLD_TOOLS[m.group(1)]
        return {"path": path, "family": "old-tool", "old_capability": f"旧工具 {m.group(1)}", "disposition": disp, "equivalence": "process", "replaced_by": files, "requirements": reqs, "test_ids": tests, "note": note}
    m = re.match(r"^tests/(.+)$", rel)
    if m:
        name = m.group(1)
        stem = re.sub(r"\.py$", "", name)
        for pat, files, reqs, tests, note in OLD_TEST_GROUPS:
            if pat.search(stem):
                return {"path": path, "family": "old-test", "old_capability": f"旧测试 {name}", "disposition": "test-migrated", "equivalence": "test-capability", "replaced_by": files, "requirements": reqs, "test_ids": tests, "note": note}
        raise KeyError(f"未登记旧测试: {name}")
    raise KeyError(f"未分类旧文件: {path}")


def build_ledger(root: Path = ROOT) -> dict[str, Any]:
    paths = retired_paths(root)
    entries = [_entry(p) for p in paths]
    counts: dict[str, int] = {}
    for e in entries:
        counts[e["disposition"]] = counts.get(e["disposition"], 0) + 1
    return {
        "schema": "retired-v2-classification.v1",
        "source": "git diff --name-status fa4bf61425b04932d4059211a4271e52d1429350..d95783e8af1efcbfe048ed2a0766fcc969def153 -- v2 (status D)",
        "base_commit": BASE_COMMIT,
        "retired_commit": RETIRED_COMMIT,
        "total": len(entries),
        "disposition_counts": dict(sorted(counts.items())),
        "open_gaps": sorted(e["path"] for e in entries if e["disposition"] == "open-gap"),
        "boundary": "本台账逐项登记替代物/行为测试指针；旧池角色 signal_pool/pool.* 与实体物化器 delta.gen/materializer/materializer.record 已由 entity-life、signal-pool-life 纯声明式切片承接，open-gap 清零；非逐函数等价（等价等级见 equivalence 字段：direct-config/kernel-capability/declarative-stage/test-capability/process/banned/open-gap）；测试通过不等于设计达标，L5 人类审批仍 pending，未代签。",
        "entries": entries,
    }


def _ledger_data(root: Path) -> dict[str, Any]:
    raw = yaml.safe_load(LEDGER.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("台账不是对象")
    import copy
    return copy.deepcopy(raw)


def _check_test_ids(root: Path, rows: list[dict[str, Any]], req_ids: set[str]) -> list[str]:
    problems: list[str] = []
    for row in rows:
        tid_list = row.get("test_ids") or []
        if not isinstance(tid_list, list) or not tid_list:
            problems.append(f"{row.get('path')}: 缺 test_ids")
        for rid in row.get("requirements") or []:
            if rid not in req_ids:
                problems.append(f"{row.get('path')}: 需求不存在 {rid}")
        for tid in tid_list:
            if "::" not in str(tid):
                problems.append(f"{row.get('path')}: 非法 test_id {tid}")
                continue
            rel, fn = str(tid).split("::", 1)
            tp = root / rel
            if not tp.exists():
                problems.append(f"{row.get('path')}: 测试文件不存在 {rel}")
                continue
            if re.search(r"^def " + re.escape(fn) + r"\s*\(", tp.read_text(encoding="utf-8"), flags=re.M) is None:
                problems.append(f"{row.get('path')}: 测试函数不存在 {tid}")
    return problems


def _git_tracked_paths(root: Path) -> set[str]:
    """替代物必须已提交进 git（干净检出时仍在），磁盘存在但未跟踪的文件不算真实替代物。"""
    res = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
                         capture_output=True, timeout=60, check=True)
    return {p for p in res.stdout.decode("utf-8").split("\0") if p}


def validate_ledger(root: Path = ROOT, ledger: dict[str, Any] | None = None) -> list[str]:
    data = ledger if ledger is not None else _ledger_data(root)
    problems: list[str] = []
    if data.get("schema") != "retired-v2-classification.v1":
        problems.append("台账 schema 非法")
    entries = data.get("entries")
    if not isinstance(entries, list):
        return problems + ["台账缺 entries"]
    actual = retired_paths(root)
    if len(actual) != EXPECTED_TOTAL:
        problems.append(f"git 推出被清退清单数 {len(actual)} != {EXPECTED_TOTAL}")
    got = [e.get("path") for e in entries if isinstance(e, dict)]
    if data.get("total") != len(got) or len(got) != EXPECTED_TOTAL:
        problems.append(f"台账 total={data.get('total')} entries={len(got)} 期望 {EXPECTED_TOTAL}")
    if len(set(got)) != len(got):
        problems.append("台账存在重复 path")
    if set(got) != set(actual):
        problems.append(f"台账 path 集合与被清退清单不一致: 缺 {sorted(set(actual) - set(got))[:3]} 多 {sorted(set(got) - set(actual))[:3]}")
    req_rows = yaml.safe_load((root / "v2/tests/unified/requirements.yaml").read_text(encoding="utf-8"))["requirements"]
    req_ids = {r["requirement_id"] for r in req_rows}
    tracked = _git_tracked_paths(root)
    for e in entries:
        p = e.get("path") if isinstance(e, dict) else None
        if not p:
            problems.append("条目缺 path")
            continue
        if e.get("disposition") not in ALLOWED_DISPOSITIONS:
            problems.append(f"{p}: 非法 disposition {e.get('disposition')!r}")
        if e.get("equivalence") not in ALLOWED_EQUIVALENCE:
            problems.append(f"{p}: 非法 equivalence {e.get('equivalence')!r}")
        rep = e.get("replaced_by")
        is_gap = e.get("disposition") == "open-gap"
        if is_gap:
            if not str(e.get("gap_note") or "").strip():
                problems.append(f"{p}: open-gap 缺 gap_note")
            if rep:
                problems.append(f"{p}: open-gap 不应填写 replaced_by")
            if e.get("test_ids"):
                problems.append(f"{p}: open-gap 不应挂接测试占位")
        else:
            if not isinstance(rep, list) or not rep:
                problems.append(f"{p}: 缺 replaced_by")
            else:
                for ref in rep:
                    target = str(ref).split("::", 1)[0]
                    if not (root / target).exists():
                        problems.append(f"{p}: 替代物不存在 {target}")
                    elif target not in tracked:
                        problems.append(f"{p}: 替代物未被 git 跟踪 {target}")
            problems.extend(_check_test_ids(root, [e], req_ids))
        if not e.get("note"):
            problems.append(f"{p}: 缺 note")
        if (root / p).exists():
            problems.append(f"{p}: 被清退旧路径已复活")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="被清退旧 v2 401 文件分类台账生成/校验")
    ap.add_argument("cmd", choices=("build", "verify"), nargs="?", default="verify")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        ledger = build_ledger(ROOT)
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        LEDGER.write_text(yaml.safe_dump(ledger, allow_unicode=True, sort_keys=False), encoding="utf-8")
        print(json.dumps({"total": ledger["total"], "disposition_counts": ledger["disposition_counts"]}, ensure_ascii=False))
        return 0
    problems = validate_ledger(ROOT)
    print(json.dumps({"ok": not problems, "problems": problems}, ensure_ascii=False))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())