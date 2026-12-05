"""设计器资源目录（free-design-workbench-v2 任务 1/2/3/4/5）：类型元数据、事件字典、模板、聚合视图与免挂载校验。

- TYPE_META：TYPE_FACTORIES 全类型元数据（label/域/角色建议/示例参数/典型订阅/典型产出/描述）；
- events_of(dsl)：事件字典——流 schema 并集 kind → 所属流/类别（与给定 DSL 精确一致）；
- timer_kinds(dsl)：DSL 全部 timers 声明的定时 kind 集（排序去重）；
- template_dsl(name, params)：demo/business/real/csv 四模板 DSL 深拷贝；
- catalog_view(dsl)：资源库聚合视图（类型目录按域分组＋卡片＋端口族＋公式族＋模板＋事件字典＋定时 kind）；
- detect_cycles(dsl)：体级反馈环检测（自实现迭代 Tarjan SCC；composite 子体经父体边界，
  内部子体互连不构成顶层环；自环也算环；delay 体标 delayed 豁免）；
- validate_design(dsl)：免挂载校验管线（类型→编译→lint→环检测；失败降级返回，绝不抛异常）；
- compile_view(dsl, expand, eliminate_pure)：编译产物六表＋执行计划视图（只编译不挂载）；
- eval_expression(expr, sample)：表达式控制台安全求值——AST 白名单遍历（禁 eval/exec），
  仅 sample 名字/属性/下标、算术与比较、三元与 and/or、容器字面量及
  abs/min/max/round/floor/ceil/len/sum/any/all/sorted 白名单函数；
  危险输入（eval/exec/open/双下划线/方法调用/lambda/推导式/切片/裸名/超长）
  一律结构化 {ok: False, error}，绝不抛异常；value 保证 JSON 可序列化；
- publish_design/list_designs/rollback/publish_with_refactors 已删（任务 5
  MF-19 纯函数化：设计稿发布/版本/回滚唯一口径＝定义库 DefinitionStore，
  sys.lifecycle 唯一写者；本模块只保留纯函数）；
- record_refactor(kind, from_dsl, to_dsl, note, directory)/list_refactors(directory)：
  DSL 级重构日志（design-<UTC毫秒>-<kind>.json；semantic_diff/equivalence 只读引用
  sdk.refactor 常量；summary 对比前后顶层 bodies[id] 与 streams[name] 增删；
  list 仅认 design- 前缀，不动既有 refactor-expand-* 记录）。

run.py 经 GET /api/designer/catalog、GET /api/designer/template、
POST /api/designer/validate、POST /api/designer/compile、
POST /api/designer/expression、POST /api/designer/yaml、
GET /api/designer/designs、POST /api/designer/publish、
POST /api/designer/rollback、GET /api/designer/refactor、
POST /api/designer/apply 薄封装下发。
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import operator
import os
import re
import time

from config.business_graph import build_business_dsl
from config.catalog import CARDS, COLUMNS
from config.demo_graph import build_demo_dsl
from config.graph import (
    INTERNAL_STREAMS,
    TYPE_FACTORIES,
    compile_graph,
    normalize_dsl_modules,
)
from config.linter import enrich_issue_paths, lint_graph
from config.ports import FAMILIES, FAMILY_GROUPS, formula_registry_view
from config.real_graph import build_real_dsl
from config.slots import six_slot_view
from config.typesystem import validate_dsl_types
from sdk.refactor import EQUIVALENCE, SEMANTIC_DIFF

# ---- 域：11 业务域（与 config.catalog.COLUMNS 严格一致）＋通用域 ----
BUSINESS_DOMAINS = tuple(column["key"] for column in COLUMNS)
COMMON_DOMAIN = "common"
VALID_DOMAINS = BUSINESS_DOMAINS + (COMMON_DOMAIN,)
DOMAIN_TITLES = {column["key"]: column["title"] for column in COLUMNS}
DOMAIN_TITLES[COMMON_DOMAIN] = "通用"

# ---- 事件类别：kind 前缀 → 类别（events_of 聚合用） ----
_KIND_CATEGORIES = {
    "clock": "时钟",
    "timer": "定时",
    "score": "定时",
    "market": "行情",
    "data": "数据",
    "field": "数据字段",
    "clean": "清洗",
    "factor": "因子",
    "feature": "特征",
    "signal": "信号",
    "pool": "池",
    "portfolio": "组合",
    "risk": "风控",
    "order": "订单",
    "exec": "执行",
    "fill": "成交",
    "position": "持仓",
    "metrics": "指标",
    "perf": "绩效",
    "demo": "示例",
    "ctrl": "控制",
}

# ---- 类型元数据表：TYPE_FACTORIES 全类型（label/域/角色建议/示例参数/典型订阅/典型产出/描述） ----
TYPE_META = {
    # 通用（跨域基础设施）
    "composite": {
        "label": "复合体",
        "domain": "common",
        "role": "container",
        "params": {},
        "subscribe_hint": ["demo.in"],
        "produce_hint": ["demo.delta"],
        "desc": "容器型复合统一体：children+dispatch 折叠装配，订阅/产出由子体并集派生，timers 声明子体定时。",
    },
    "forwarder": {
        "label": "转发体",
        "domain": "common",
        "role": "operator",
        "params": {"in_stream": "demo.in", "out_stream": "demo.out"},
        "subscribe_hint": ["demo.in"],
        "produce_hint": ["demo.out"],
        "desc": "纯组织转发体：in_stream→out_stream 信封透传（S=∅ ∧ f=forward，编译期可被消除）。",
    },
    "delay": {
        "label": "延迟体",
        "domain": "common",
        "role": "operator",
        "params": {"frames": 1},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["market.bar.delayed"],
        "desc": "帧批延迟统一体：L 槽按帧批缓冲，把 frames 帧前的批次透传 emit 到产出流（保序保字段），"
                 "keep_kinds 可选 kind 过滤；反馈环必须经显式延迟统一体。",
    },
    "view": {
        "label": "界面视图",
        "domain": "common",
        "role": "operator",
        "params": {"layout": {}},
        "subscribe_hint": ["ui.command"],
        "produce_hint": ["ui.changed"],
        "desc": "界面统一体：动态图/画板的视图状态即引擎状态——订阅命令流的 view.layout/"
                 "view.deck/view.reset 入账（rev/ops/cards/deck），产出 view.changed 可被任意"
                 "统一体订阅（界面与业务同构）；params.layout 为种子布局（DSL 即种子）。",
    },
    "demo_mapper": {
        "label": "示例映射",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["demo.in"],
        "produce_hint": ["demo.out"],
        "desc": "示例映射体：事件计数与透传（demo 演示用）。",
    },
    "demo_sink": {
        "label": "示例汇",
        "domain": "common",
        "role": "sink",
        "params": {},
        "subscribe_hint": ["demo.out"],
        "produce_hint": [],
        "desc": "示例汇：终态计数与观察（demo 演示用）。",
    },
    # 时钟
    "clock_heartbeat": {
        "label": "心跳时钟",
        "domain": "clock",
        "role": "container",
        "params": {},
        "subscribe_hint": ["timer.ticks"],
        "produce_hint": [],
        "desc": "按固定节律产生到时事件并统计节拍，续订由定时器堆自己完成。",
    },
    "calendar": {
        "label": "交易日历",
        "domain": "clock",
        "role": "operator",
        "params": {"interval": 2.4},
        "subscribe_hint": ["timer.ticks"],
        "produce_hint": ["market.session"],
        "desc": "按交易日历判定开收盘与可用时段。",
    },
    "clock_source": {
        "label": "时间源",
        "domain": "clock",
        "role": "operator",
        "params": {"interval": 1.2, "mode": "backtest"},
        "subscribe_hint": ["timer.ticks"],
        "produce_hint": ["clock.time"],
        "desc": "时钟算子形态：backtest 取事件时间、live 取墙钟，每拍产出 clock.time。",
    },
    # 数据
    "market_source": {
        "label": "行情源",
        "domain": "data",
        "role": "entity",
        "params": {
            "seed": 7,
            "symbols": ["600000.SH"],
            "start": "2026-01-01",
            "end": "2026-10-31",
            "channels": ["bar"],
        },
        "subscribe_hint": ["market.session"],
        "produce_hint": ["market.bar"],
        "desc": "按标的产生确定性行情 Bar（种子可复现）；支持 tdx_dir/csv_path 真实数据源接入。",
    },
    "bar_router": {
        "label": "行情路由",
        "domain": "data",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["market.bar"],
        "produce_hint": ["market.bar.routed"],
        "desc": "按标的分区路由行情 Bar。",
    },
    "materializer": {
        "label": "物化器",
        "domain": "data",
        "role": "operator",
        "params": {
            "input_stream": "demo.delta",
            "output_stream": "demo.snapshot",
            "out_kind": "demo.snapshot",
            "subject": "demo",
        },
        "subscribe_hint": ["demo.delta"],
        "produce_hint": ["demo.snapshot"],
        "desc": "物化体：in 流（Delta 语义）→ out 流（Snapshot 语义）物化投影。",
    },
    "fundamental_source": {
        "label": "基本面源",
        "domain": "data",
        "role": "entity",
        "params": {"symbols": ["600000.SH"]},
        "subscribe_hint": ["market.session"],
        "produce_hint": ["data.fundamental"],
        "desc": "基本面数据源（财务/股本等）。",
    },
    "alt_source": {
        "label": "另类数据源",
        "domain": "data",
        "role": "entity",
        "params": {"symbols": ["600000.SH"], "version": "alt-v1", "confidence": 0.8},
        "subscribe_hint": ["market.session"],
        "produce_hint": ["data.alt"],
        "desc": "另类数据源（情绪/舆情等，带版本与置信度）。",
    },
    "macro_source": {
        "label": "宏观数据源",
        "domain": "data",
        "role": "entity",
        "params": {"indicators": [["gdp_yoy", 4.0, 6.5, "%"]]},
        "subscribe_hint": ["market.session"],
        "produce_hint": ["data.macro"],
        "desc": "宏观指标数据源（指标名/下限/上限/单位）。",
    },
    "corporate_action_source": {
        "label": "公司行动源",
        "domain": "data",
        "role": "entity",
        "params": {"symbols": ["600000.SH"], "period": 8, "horizon": 2},
        "subscribe_hint": ["market.session"],
        "produce_hint": ["data.corporate_action"],
        "desc": "公司行动事件源（分红/拆合等）。",
    },
    "index_constituent_source": {
        "label": "指数成分源",
        "domain": "data",
        "role": "entity",
        "params": {"symbols": ["600000.SH"], "period": 16},
        "subscribe_hint": ["market.session"],
        "produce_hint": ["data.index_membership"],
        "desc": "指数成分变动数据源。",
    },
    "snapshotter": {
        "label": "快照汇聚",
        "domain": "data",
        "role": "operator",
        "params": {},
        "subscribe_hint": [
            "data.fundamental",
            "data.alt",
            "data.macro",
            "data.corporate_action",
            "data.index_membership",
        ],
        "produce_hint": ["data.snapshot"],
        "desc": "多源数据快照汇聚为统一视图。",
    },
    # 清洗
    "time_aligner": {
        "label": "多源时间对齐",
        "domain": "clean",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["market.bar.routed"],
        "produce_hint": ["market.bar.aligned"],
        "desc": "多源 Bar 按时间键去重合并、定序成批放行。",
    },
    "bar_validator": {
        "label": "行情校验",
        "domain": "clean",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["market.bar.aligned"],
        "produce_hint": ["market.bar.clean"],
        "desc": "Bar 结构与数值合法性校验。",
    },
    "missing_value": {
        "label": "缺失值处理",
        "domain": "clean",
        "role": "operator",
        "params": {
            "fields": ["close"],
            "window": 20,
            "max_pending": 8,
            "strict_date": False,
            "strategy": "ffill",
        },
        "subscribe_hint": ["market.bar.aligned"],
        "produce_hint": ["market.bar.filled"],
        "desc": "缺失值检测与策略填充（ffill 等）。",
    },
    "outlier_detector": {
        "label": "离群值检测",
        "domain": "clean",
        "role": "operator",
        "params": {
            "fields": ["close"],
            "window": 20,
            "k": 3.0,
            "min_points": 5,
            "action": "mark",
        },
        "subscribe_hint": ["market.bar.aligned"],
        "produce_hint": ["market.bar.scored", "clean.outlier.alert"],
        "desc": "滚动统计离群检测（标记 mark / 告警）。",
    },
    "field_normalizer": {
        "label": "字段标准化",
        "domain": "clean",
        "role": "operator",
        "params": {
            "symbol_rule": "suffix",
            "symbol_map": {},
            "currency_map": {},
            "unit_map": {},
        },
        "subscribe_hint": ["market.bar"],
        "produce_hint": ["data.field.normalized"],
        "desc": "代码/币种/单位字段标准化。",
    },
    "deduplicator": {
        "label": "去重器",
        "domain": "clean",
        "role": "operator",
        "params": {"ttl": 300.0, "max_keys": 4096},
        "subscribe_hint": ["market.bar.routed"],
        "produce_hint": ["market.bar.dedup"],
        "desc": "事件幂等去重（TTL 键表）。",
    },
    "lookahead_checker": {
        "label": "未来函数检查",
        "domain": "clean",
        "role": "operator",
        "params": {"tolerance": 0.0, "action": "flag"},
        "subscribe_hint": ["clock.time", "market.bar.aligned"],
        "produce_hint": ["market.bar.checked", "clean.lookahead.alert"],
        "desc": "事件时间与数据可用性检查，防未来函数。",
    },
    "survivorship_adjuster": {
        "label": "退市调整",
        "domain": "clean",
        "role": "operator",
        "params": {"delisted": []},
        "subscribe_hint": ["market.bar.aligned"],
        "produce_hint": ["data.survivorship.view"],
        "desc": "退市/停牌标的视图过滤。",
    },
    "bar_adjuster": {
        "label": "复权调整",
        "domain": "clean",
        "role": "operator",
        "params": {"mode": "none", "factors": {}},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["market.bar.adjusted"],
        "desc": "行情复权调整（none/复权因子表）。",
    },
    "business_hotspot_scan": {
        "label": "业务热点扫描",
        "domain": "clean",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["field.update.delta"],
        "desc": "业务图热点扫描子体：Bar→增量字段更新。",
    },
    "business_hotspot_score": {
        "label": "业务热点打分",
        "domain": "clean",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["field.update.delta"],
        "produce_hint": ["field.update"],
        "desc": "业务图热点打分子体：增量→全量字段更新。",
    },
    "hotspot_scan": {
        "label": "热点扫描（demo）",
        "domain": "clean",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["demo.in"],
        "produce_hint": ["demo.delta"],
        "desc": "demo 热点扫描子体：demo.in→demo.delta。",
    },
    "hotspot_score": {
        "label": "热点打分（demo）",
        "domain": "clean",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["demo.delta"],
        "produce_hint": [],
        "desc": "demo 热点打分子体：增量观察。",
    },
    # 因子
    "turnover_factor": {
        "label": "换手率因子",
        "domain": "factor",
        "role": "operator",
        "params": {"window": 5},
        "subscribe_hint": ["market.bar.aligned", "data.fundamental", "data.index_membership"],
        "produce_hint": ["factor.turnover"],
        "desc": "换手率因子滚动计算。",
    },
    "factor_combiner": {
        "label": "因子合成",
        "domain": "factor",
        "role": "operator",
        "params": {"weights": {"momentum": 0.6, "volatility": 0.4}},
        "subscribe_hint": ["factor.value"],
        "produce_hint": ["factor.composite"],
        "desc": "多因子加权合成。",
    },
    "liquidity_estimator": {
        "label": "流动性估计",
        "domain": "factor",
        "role": "operator",
        "params": {"window": 5},
        "subscribe_hint": ["market.bar.aligned", "data.fundamental"],
        "produce_hint": ["factor.liquidity"],
        "desc": "Amihud/换手率/价差代理三指标滚动均值。",
    },
    "event_feature": {
        "label": "事件特征",
        "domain": "factor",
        "role": "operator",
        "params": {"history_window": 12},
        "subscribe_hint": ["data.corporate_action", "data.alt", "data.macro"],
        "produce_hint": ["feature.event"],
        "desc": "公告/另类/宏观事件→超预期、情绪与类型标签。",
    },
    "ml_inference": {
        "label": "模型推理",
        "domain": "factor",
        "role": "operator",
        "params": {"weights": {"factor.composite": 0.7}, "bias": 0.0, "version": "linear-v1"},
        "subscribe_hint": ["factor.composite", "feature.event"],
        "produce_hint": ["feature.prediction"],
        "desc": "线性打分模型推理，显式权重可回放，版本独立管理。",
    },
    "momentum": {
        "label": "动量因子",
        "domain": "factor",
        "role": "operator",
        "params": {"roc_period": 6},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["factor.value"],
        "desc": "ROC 动量因子。",
    },
    "volatility": {
        "label": "波动率因子",
        "domain": "factor",
        "role": "operator",
        "params": {"std_period": 5},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["factor.value"],
        "desc": "滚动标准差波动率因子。",
    },
    "ic_tracker": {
        "label": "IC 追踪",
        "domain": "factor",
        "role": "operator",
        "params": {"lags": [1, 2, 3], "factor": "momentum"},
        "subscribe_hint": ["factor.value", "market.bar.clean"],
        "produce_hint": ["factor.ic"],
        "desc": "因子 IC（多滞后）追踪。",
    },
    "cross_section_normalizer": {
        "label": "截面标准化",
        "domain": "factor",
        "role": "operator",
        "params": {"method": "zscore"},
        "subscribe_hint": ["factor.value"],
        "produce_hint": ["factor.normalized"],
        "desc": "截面 zscore/排名归一。",
    },
    # 信号
    "ranking_signal": {
        "label": "排序信号",
        "domain": "signal",
        "role": "operator",
        "params": {"top_n": 1, "bottom_n": 1},
        "subscribe_hint": ["factor.composite"],
        "produce_hint": ["signal.ranking"],
        "desc": "截面前 N 买入后 N 卖出（cross_rank 排名）。",
    },
    "timing_signal": {
        "label": "择时信号",
        "domain": "signal",
        "role": "operator",
        "params": {"window": 5},
        "subscribe_hint": ["data.macro", "market.bar.aligned"],
        "produce_hint": ["signal.timing"],
        "desc": "宏观/技术择时信号。",
    },
    "event_driven_signal": {
        "label": "事件驱动信号",
        "domain": "signal",
        "role": "operator",
        "params": {"sentiment_threshold": 0.3, "surprise_threshold": 1.0, "cooldown": 3.0},
        "subscribe_hint": ["feature.event"],
        "produce_hint": ["signal.event_driven"],
        "desc": "情绪/超阈值事件驱动信号（带冷却）。",
    },
    "mean_reversion_signal": {
        "label": "均值回归信号",
        "domain": "signal",
        "role": "operator",
        "params": {"window": 10, "entry_z": 1.5},
        "subscribe_hint": ["market.bar.aligned"],
        "produce_hint": ["signal.mean_reversion"],
        "desc": "z-score 均值回归信号。",
    },
    "signal_smoother": {
        "label": "信号平滑",
        "domain": "signal",
        "role": "operator",
        "params": {"window": 3},
        "subscribe_hint": ["signal.ranking"],
        "produce_hint": ["signal.smoothed"],
        "desc": "信号滚动平滑。",
    },
    "signal_conflict_resolver": {
        "label": "信号冲突消解",
        "domain": "signal",
        "role": "operator",
        "params": {"weights": {"signal.ranking": 0.5, "signal.timing": 0.5}},
        "subscribe_hint": ["signal.ranking", "signal.timing"],
        "produce_hint": ["signal.resolved"],
        "desc": "多信号加权冲突消解。",
    },
    "signal_decay": {
        "label": "信号衰减",
        "domain": "signal",
        "role": "operator",
        "params": {"half_life": 10.0, "min_strength": 0.1},
        "subscribe_hint": ["signal.smoothed"],
        "produce_hint": ["signal.decayed"],
        "desc": "半衰期信号衰减。",
    },
    "signal_threshold": {
        "label": "阈值信号",
        "domain": "signal",
        "role": "operator",
        "params": {"threshold": 1, "extra_streams": [], "out_stream": "pool.command"},
        "subscribe_hint": ["factor.value"],
        "produce_hint": ["signal.value"],
        "desc": "按阈值把因子值转为信号；池命令形态产出 pool.command。",
    },
    "dual_ma": {
        "label": "双均线策略",
        "domain": "signal",
        "role": "operator",
        "params": {"fast": 5, "slow": 20, "min_spread": 0.0, "extra_streams": []},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["pool.command"],
        "desc": "双均线金叉/死叉→池命令（fast/slow/min_spread 可配）。",
    },
    # 组合
    "constraint_handler": {
        "label": "组合约束",
        "domain": "portfolio",
        "role": "operator",
        "params": {"max_weight": 0.15},
        "subscribe_hint": ["portfolio.target"],
        "produce_hint": ["portfolio.constrained"],
        "desc": "单标的权重上限约束。",
    },
    "rebalance_scheduler": {
        "label": "再平衡调度",
        "domain": "portfolio",
        "role": "operator",
        "params": {"interval": 20.0, "drift_threshold": 0.05},
        "subscribe_hint": ["portfolio.target"],
        "produce_hint": ["portfolio.rebalance"],
        "desc": "漂移阈值＋间隔再平衡调度。",
    },
    "cash_manager": {
        "label": "现金管理",
        "domain": "portfolio",
        "role": "operator",
        "params": {"cash_ratio": 0.05},
        "subscribe_hint": ["portfolio.target"],
        "produce_hint": ["portfolio.cash_adjusted"],
        "desc": "保留现金比例调整。",
    },
    "strategy_allocator": {
        "label": "策略配置器",
        "domain": "portfolio",
        "role": "operator",
        "params": {"method": "risk_parity", "window": 12, "warmup": 3},
        "subscribe_hint": ["signal.resolved", "signal.decayed"],
        "produce_hint": ["portfolio.strategy_alloc"],
        "desc": "风险平价/等权策略权重分配。",
    },
    "target_position_generator": {
        "label": "目标仓位生成",
        "domain": "portfolio",
        "role": "operator",
        "params": {"board_lot": 100},
        "subscribe_hint": ["portfolio.target", "position.snapshot"],
        "produce_hint": ["portfolio.target_position"],
        "desc": "权重→手数取整的目标仓位。",
    },
    "weights": {
        "label": "权重计算",
        "domain": "portfolio",
        "role": "operator",
        "params": {"weight": 0.2, "source": "pool.resident"},
        "subscribe_hint": ["pool.delta", "market.bar.clean"],
        "produce_hint": ["portfolio.target"],
        "desc": "按信号与池状态计算目标权重。",
    },
    "portfolio_optimizer": {
        "label": "组合优化",
        "domain": "portfolio",
        "role": "operator",
        "params": {"method": "risk_parity", "optimize_period": 20, "optimize_window": 30},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["portfolio.optimized"],
        "desc": "独立优化算子：协方差收缩＋风险平价/最小方差/等权。",
    },
    "pool": {
        "label": "池（驻留/候选）",
        "domain": "portfolio",
        "role": "pool",
        "params": {
            "capacity": 8,
            "expire_seconds": 6.0,
            "admit_grace": 1.2,
            "leave_grace": 2.0,
            "reside_grace": 1.2,
            "alert_threshold": 2,
            "schema_name": "pool.v1",
            "chain_from_delta": False,
            "allow_reenter": False,
        },
        "subscribe_hint": ["pool.command", "timer.ticks"],
        "produce_hint": ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"],
        "desc": "池体：接纳/停留/到期/告警，四读 kind 全套的驻留池（可链式接续）。",
    },
    # 风控
    "concentration_limit": {
        "label": "集中度限制",
        "domain": "risk",
        "role": "operator",
        "params": {"hhi_limit": 0.30, "top_n": 2, "top_limit": 0.60},
        "subscribe_hint": ["portfolio.target"],
        "produce_hint": ["risk.concentration_check"],
        "desc": "HHI/top-n 集中度检查。",
    },
    "industry_limit": {
        "label": "行业限制",
        "domain": "risk",
        "role": "operator",
        "params": {"limit": 0.60, "industry_map": {}},
        "subscribe_hint": ["portfolio.target"],
        "produce_hint": ["risk.industry_check"],
        "desc": "行业权重上限检查（行业映射表）。",
    },
    "volatility_targeting": {
        "label": "波动率目标",
        "domain": "risk",
        "role": "operator",
        "params": {"target_vol": 0.15, "max_scale": 2.0, "min_scale": 0.1},
        "subscribe_hint": ["factor.value"],
        "produce_hint": ["risk.vol_target"],
        "desc": "目标波动率缩放（上下限钳制）。",
    },
    "liquidity_risk": {
        "label": "流动性风险",
        "domain": "risk",
        "role": "operator",
        "params": {"max_participation": 0.10},
        "subscribe_hint": ["portfolio.target_position", "market.bar.clean"],
        "produce_hint": ["risk.liquidity_check"],
        "desc": "最大成交量参与率检查。",
    },
    "correlation_risk": {
        "label": "相关性风险",
        "domain": "risk",
        "role": "operator",
        "params": {"window": 20, "threshold": 0.85},
        "subscribe_hint": ["market.bar.clean"],
        "produce_hint": ["risk.correlation_check"],
        "desc": "滚动相关性阈值检查。",
    },
    "compliance_check": {
        "label": "合规检查",
        "domain": "risk",
        "role": "operator",
        "params": {"restricted_list": [], "max_qty": 500, "disclosure_qty": 300},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["risk.compliance"],
        "desc": "限制名单/申报量合规检查。",
    },
    "circuit_breaker": {
        "label": "熔断器",
        "domain": "risk",
        "role": "operator",
        "params": {"vol_spike": 0.05, "cooldown": 60.0},
        "subscribe_hint": ["factor.value"],
        "produce_hint": ["risk.circuit_breaker"],
        "desc": "波动骤升熔断（冷却期）。",
    },
    "stress_tester": {
        "label": "压力测试",
        "domain": "risk",
        "role": "operator",
        "params": {"scenarios": [{"name": "crash", "shock": -0.10}]},
        "subscribe_hint": ["portfolio.target", "position.snapshot"],
        "produce_hint": ["risk.stress_report"],
        "desc": "情景冲击压力测试报告（scenarios 必填非空）。",
    },
    "risk_budget_allocator": {
        "label": "风险预算",
        "domain": "risk",
        "role": "operator",
        "params": {"risk_budget": 0.10},
        "subscribe_hint": ["factor.value"],
        "produce_hint": ["risk.risk_budget"],
        "desc": "风险预算分配。",
    },
    "risk_gate": {
        "label": "风控闸门",
        "domain": "risk",
        "role": "operator",
        "params": {"max_weight": 0.3, "max_total_weight": 1.0, "max_net_exposure": 1.0},
        "subscribe_hint": ["portfolio.target"],
        "produce_hint": ["order.risk_ok", "risk.rule_hit", "risk.block", "risk.alert"],
        "desc": "下单前风控闸门：权重/总敞口/净敞口校验，放行 order.risk_ok。",
    },
    "risk_drawdown": {
        "label": "回撤限制",
        "domain": "risk",
        "role": "operator",
        "params": {"limit": 200000.0},
        "subscribe_hint": ["position.update"],
        "produce_hint": ["risk.rule_hit", "risk.alert"],
        "desc": "回撤金额限制触发规则。",
    },
    "drawdown_ctrl": {
        "label": "回撤控制",
        "domain": "risk",
        "role": "operator",
        "params": {"reduce_threshold": 0.05, "clear_threshold": 0.10, "reduce_scale": 0.5},
        "subscribe_hint": ["position.snapshot"],
        "produce_hint": ["risk.drawdown_ctrl", "risk.alert"],
        "desc": "回撤分级降仓/清仓控制。",
    },
    # 订单
    "order_splitter": {
        "label": "订单拆分",
        "domain": "order",
        "role": "operator",
        "params": {"max_child_qty": 200},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["order.child"],
        "desc": "父单→子单拆分。",
    },
    "order_state_tracker": {
        "label": "订单状态追踪",
        "domain": "order",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["order.routed", "fill.report"],
        "produce_hint": ["order.state"],
        "desc": "订单状态机追踪。",
    },
    "order_retrier": {
        "label": "订单重试",
        "domain": "order",
        "role": "operator",
        "params": {"max_retries": 3, "backoff_base": 1.0},
        "subscribe_hint": ["order.state"],
        "produce_hint": ["order.retry"],
        "desc": "失败重试与退避。",
    },
    "order_amender": {
        "label": "订单改单",
        "domain": "order",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["order.state", "order.intent"],
        "produce_hint": ["order.amend"],
        "desc": "改单指令生成。",
    },
    "order_prioritizer": {
        "label": "订单优先级",
        "domain": "order",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["order.prioritized"],
        "desc": "订单优先级排序。",
    },
    "execution_algo_selector": {
        "label": "算法选择",
        "domain": "order",
        "role": "operator",
        "params": {"market_max_qty": 100, "vwap_min_qty": 500},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["order.algo"],
        "desc": "市价/VWAP 算法路由。",
    },
    "order_auditor": {
        "label": "订单审计",
        "domain": "order",
        "role": "operator",
        "params": {"audit_limit": 200},
        "subscribe_hint": ["order.intent", "order.child", "order.routed", "order.state", "fill.report"],
        "produce_hint": ["order.audit"],
        "desc": "全链路订单审计留痕（容量上限）。",
    },
    "order_intent": {
        "label": "下单意向",
        "domain": "order",
        "role": "operator",
        "params": {"notional": 2000.0},
        "subscribe_hint": ["order.risk_ok", "position.update"],
        "produce_hint": ["order.intent"],
        "desc": "目标仓位→下单意向（名义金额）。",
    },
    "order_router": {
        "label": "订单路由",
        "domain": "order",
        "role": "operator",
        "params": {"route": "SIM"},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["order.routed"],
        "desc": "订单路由（SIM/实盘通道）。",
    },
    # 执行
    "vwap_executor": {
        "label": "VWAP 执行",
        "domain": "exec",
        "role": "operator",
        "params": {"profile_window": 20, "slices": 6},
        "subscribe_hint": ["order.intent", "market.bar.clean"],
        "produce_hint": ["exec.vwap_slice"],
        "desc": "VWAP 切片执行。",
    },
    "twap_executor": {
        "label": "TWAP 执行",
        "domain": "exec",
        "role": "operator",
        "params": {"time_slices": 5, "interval": 1.2},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["exec.twap_slice"],
        "desc": "TWAP 时间切片执行。",
    },
    "pov_executor": {
        "label": "POV 执行",
        "domain": "exec",
        "role": "operator",
        "params": {"participation": 0.10},
        "subscribe_hint": ["order.intent", "market.bar.clean"],
        "produce_hint": ["exec.pov_slice"],
        "desc": "按成交量占比参与执行。",
    },
    "iceberg_executor": {
        "label": "冰山执行",
        "domain": "exec",
        "role": "operator",
        "params": {"display_qty": 100},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["exec.iceberg_slice"],
        "desc": "冰山委托隐藏量执行。",
    },
    "smart_order_router": {
        "label": "智能路由",
        "domain": "exec",
        "role": "operator",
        "params": {"venues": ["SSE", "SZSE"], "impact_coef": 0.5},
        "subscribe_hint": ["order.intent"],
        "produce_hint": ["exec.route_decision"],
        "desc": "多场所冲击成本智能路由。",
    },
    "slippage_estimator": {
        "label": "滑点估计",
        "domain": "exec",
        "role": "operator",
        "params": {"window": 20},
        "subscribe_hint": ["order.intent", "fill.report"],
        "produce_hint": ["exec.slippage"],
        "desc": "滚动滑点估计。",
    },
    "execution_analyzer": {
        "label": "执行分析",
        "domain": "exec",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["order.intent", "fill.report"],
        "produce_hint": ["exec.analysis"],
        "desc": "执行质量分析。",
    },
    "transaction_cost_model": {
        "label": "交易成本模型",
        "domain": "exec",
        "role": "operator",
        "params": {
            "commission_rate": 0.0002,
            "spread_bp": 2.0,
            "impact_coef": 0.0001,
            "impact_ref_qty": 1000,
        },
        "subscribe_hint": ["fill.report"],
        "produce_hint": ["exec.cost"],
        "desc": "佣金/价差/冲击成本模型。",
    },
    "matcher": {
        "label": "撮合器",
        "domain": "exec",
        "role": "operator",
        "params": {"fee_rate": 0.0003},
        "subscribe_hint": ["order.routed"],
        "produce_hint": ["fill.report"],
        "desc": "模拟撮合（费率可配）。",
    },
    "fill_handler": {
        "label": "成交处理",
        "domain": "exec",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["fill.report"],
        "produce_hint": ["position.update"],
        "desc": "成交回报→持仓更新。",
    },
    # 持仓
    "margin_calculator": {
        "label": "保证金计算",
        "domain": "position",
        "role": "operator",
        "params": {"margin_rate": 0.5},
        "subscribe_hint": ["position.snapshot"],
        "produce_hint": ["position.margin"],
        "desc": "保证金占用计算。",
    },
    "account_reconciler": {
        "label": "账户对账",
        "domain": "position",
        "role": "operator",
        "params": {"broker_book": {}},
        "subscribe_hint": ["position.snapshot"],
        "produce_hint": ["position.reconcile"],
        "desc": "与券商台账对账。",
    },
    "corporate_action_processor": {
        "label": "公司行动处理",
        "domain": "position",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["data.corporate_action", "position.snapshot"],
        "produce_hint": ["position.adjustment"],
        "desc": "分红/拆合持仓调整。",
    },
    "multi_account_manager": {
        "label": "多账户管理",
        "domain": "position",
        "role": "operator",
        "params": {"account_map": {}, "default_account": "main"},
        "subscribe_hint": ["position.snapshot"],
        "produce_hint": ["position.account_view"],
        "desc": "多账户视图与默认账户路由。",
    },
    "position_ledger": {
        "label": "持仓台账",
        "domain": "position",
        "role": "entity",
        "params": {"cash": 1000000.0, "cost_method": "avg"},
        "subscribe_hint": ["position.update", "market.bar.clean"],
        "produce_hint": ["position.snapshot"],
        "desc": "持仓/现金台账（均价/移动成本法）。",
    },
    # 绩效
    "attribution_analyzer": {
        "label": "归因分析",
        "domain": "metrics",
        "role": "operator",
        "params": {"portfolio": {"600000.SH": 0.5}, "benchmark": {"000300.SH": 1.0}},
        "subscribe_hint": ["metrics.report"],
        "produce_hint": ["perf.attribution"],
        "desc": "Brinson 配置/选股/交互三效应归因（portfolio/benchmark 必填）。",
    },
    "tca_analyzer": {
        "label": "交易成本分析",
        "domain": "metrics",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["order.intent", "fill.report"],
        "produce_hint": ["perf.tca"],
        "desc": "决策价对成交的累计成本 bp 报告。",
    },
    "realtime_monitor": {
        "label": "实时监控",
        "domain": "metrics",
        "role": "operator",
        "params": {"max_drawdown_threshold": -0.05, "var_threshold": -0.03},
        "subscribe_hint": ["metrics.report"],
        "produce_hint": ["perf.alert"],
        "desc": "回撤/VaR 阈值越限告警事件。",
    },
    "strategy_health_monitor": {
        "label": "策略健康度",
        "domain": "metrics",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["metrics.report"],
        "produce_hint": ["perf.health_report"],
        "desc": "回撤/收益折算健康评分与分级预警。",
    },
    "metrics_exporter": {
        "label": "指标导出",
        "domain": "metrics",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["metrics.report"],
        "produce_hint": ["perf.export"],
        "desc": "绩效指标转 Prometheus 外部监控格式。",
    },
    "attribution": {
        "label": "持仓归因",
        "domain": "metrics",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["position.snapshot"],
        "produce_hint": ["metrics.update"],
        "desc": "持仓快照→指标更新（盈亏/归因）。",
    },
    "performance": {
        "label": "绩效计算",
        "domain": "metrics",
        "role": "operator",
        "params": {"initial_equity": 1000000.0},
        "subscribe_hint": ["metrics.update", "position.snapshot"],
        "produce_hint": ["metrics.report"],
        "desc": "净值/回撤/夏普等绩效指标。",
    },
    "metrics_report": {
        "label": "指标上报",
        "domain": "metrics",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["metrics.report"],
        "produce_hint": [],
        "desc": "指标上报终态（观察面）。",
    },
    # 任务 5（P0-1 平台即统一体）：设计器六体元数据——TYPE_FACTORIES 全类型
    # 口径补齐（metrics_report 平台基础设施同先例入目录）；六体为平台单例体
    # （id 固定等于 type），DSL 编译入装配不改变六体挂载驻留语义。
    "input_source": {
        "label": "设计器输入源",
        "domain": "common",
        "role": "source",
        "params": {},
        "subscribe_hint": [],
        "produce_hint": ["sys.designer.bus"],
        "desc": "设计器输入源体（平台单例，源角色）：Cmd user.input 信封化入链"
                 "（{kind,target,payload,seq}），UI 编辑动作的唯一入口面。",
    },
    "designer": {
        "label": "设计器",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["sys.designer.bus", "timer.ticks"],
        "produce_hint": ["sys.designer.bus"],
        "desc": "设计器体（平台单例，设计角色）：state=model+view+history——"
                 "模型/撤销栈/选区唯一真相；订阅 user.input 与定时节拍"
                 "（autosave 30s/autovalidate 2s，唯一定时器注册）。",
    },
    "validator": {
        "label": "设计器校验",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["sys.designer.bus"],
        "produce_hint": ["sys.designer.bus"],
        "desc": "设计器校验体（平台单例，校验角色）：model.changed→纯函数校验"
                 "（schema+linter）→problem.report；无自有状态。",
    },
    "compiler": {
        "label": "设计器编译",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["sys.designer.bus"],
        "produce_hint": ["sys.designer.bus"],
        "desc": "设计器编译体（平台单例，编译角色）：compile.request→复用 compile"
                 " 机器→compile.result/execution.plan；无自有状态。",
    },
    "renderer": {
        "label": "设计器渲染",
        "domain": "common",
        "role": "view",
        "params": {},
        "subscribe_hint": ["sys.designer.bus"],
        "produce_hint": ["sys.designer.bus"],
        "desc": "设计器渲染体（平台单例，视图角色（物化））：物化模型/选区/视图/"
                 "问题/编译产物镜像（GET /api/designer/render 只读出口）→RenderSnapshot"
                 "（字面 kind，任务 10：快照摘要八键载荷）。",
    },
    "problem_view": {
        "label": "设计器问题面板",
        "domain": "common",
        "role": "view",
        "params": {},
        "subscribe_hint": ["sys.designer.bus"],
        "produce_hint": [],
        "desc": "设计器问题面板体（平台单例，视图角色）：problem.report→计数与"
                 "最近问题清单；无产出。",
    },
    # 任务 10（P1-10 测试面板）：测试器体元数据——TYPE_FACTORIES 全类型口径
    # 补齐（doc C §5.3:211-216；spec 九体表：测试角色）；平台单例体
    # （id 固定等于 type），装配实例由 run.py _mount 绑定定义库驻留。
    "tester": {
        "label": "测试器",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["sys.lifecycle"],
        "produce_hint": ["sys.lifecycle"],
        "desc": "测试器体（平台单例，测试角色）：run_tests 请求→只读跑八层测试"
                 "套件（DefinitionStore.run_test_suites）→test.result 事件；"
                 "结果写回归注册体（apply_test_results）作发布门禁输入。",
    },
    # 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体元数据——TYPE_FACTORIES
    # 全类型口径补齐（doc C §9:347「定义浏览器 DefinitionBrowserBody（视图角色）」；
    # spec.md:114 definition_browser 行）；平台单例体（id 固定等于 type），
    # 装配实例由 run.py _mount 驻留（audit 后位；订阅注册表事件）。
    "definition_browser": {
        "label": "定义浏览器",
        "domain": "common",
        "role": "view",
        "params": {},
        "subscribe_hint": ["sys.lifecycle"],
        "produce_hint": ["sys.lifecycle"],
        "desc": "定义浏览器体（平台单例，视图角色）：订阅注册表事件"
                 "（definition.changed）→维护定义索引镜像→index.updated 事件；"
                 "审查视图的定义列表数据面（零写；任务 12.7 ⑤ 端到端链终点体）。",
    },
    # 任务 12（P1-12＋12.7 平台九体统一验收）：平台体五行＋回放体元数据——
    # TYPE_FACTORIES 全类型口径补齐（set(TYPE_FACTORIES)==set(TYPE_META) 等式
    # 测试口径）；平台单例体（id 固定等于 type），装配实例由 run.py _mount 驻留。
    "registry": {
        "label": "注册表",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["sys.lifecycle"],
        "produce_hint": ["sys.lifecycle"],
        "desc": "定义库注册表体（平台单例，注册角色）：生命周期请求→"
                 "DefinitionStore 七函数→definition.changed 事件；definitions/ "
                 "唯一写者（经注册体，旁路禁令）。",
    },
    "gate": {
        "label": "发布门禁",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["sys.lifecycle"],
        "produce_hint": ["sys.lifecycle"],
        "desc": "发布门禁体（平台单例，控制角色）：publish 请求→四门禁裁定"
                 "（schema/测试/风险迁移/回放）→gate.result 事件；批准≠发布。",
    },
    "audit": {
        "label": "审计",
        "domain": "common",
        "role": "view",
        "params": {},
        "subscribe_hint": ["sys.lifecycle"],
        "produce_hint": ["sys.lifecycle"],
        "desc": "审计体（平台单例，视图角色，订阅所有变更事件）：生命周期事件"
                 "→audit.jsonl 落盘（唯一写者）＋audit.record 事件＋状态尾部摘要。",
    },
    "generator": {
        "label": "生成器",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["ctl"],
        "produce_hint": ["sys.artifacts"],
        "desc": "生成器体（平台单例，生成角色）：generate.request/definition."
                 "changed→确定性产物生成（config.generate 同一管线）→"
                 "artifact.generated/artifact.error 事件（含哈希）。",
    },
    "ai_gateway": {
        "label": "AI 工具网关",
        "domain": "common",
        "role": "operator",
        "params": {},
        "subscribe_hint": ["sys.lifecycle"],
        "produce_hint": [],
        "desc": "AI 工具网关体（平台单例，控制角色，白名单工具）：doc C §7.1 "
                 "十一工具白名单（readDefinition…proposeMigration）；全只读/"
                 "提案，采纳走既有 PATCH 定义 API（operator=ai_gateway）。",
    },
    "replay": {
        "label": "回放归档",
        "domain": "common",
        "role": "view",
        "params": {},
        "subscribe_hint": ["sys.metrics"],
        "produce_hint": [],
        "desc": "回放归档体（数据管线体，spec.md:120；另册注册非 doc C §9 九体"
                 "表行）：只消费引擎级指标事件，按日归档精简帧遥测。",
    },
}

# ---- 模板声明（demo/business/real/csv 四图） ----
_TEMPLATES = (
    {
        "name": "demo",
        "title": "示例图",
        "desc": "11 流 8 体的最小示例图：心跳/映射/复合体/物化器/驻留池。",
        "requires": [],
    },
    {
        "name": "business",
        "title": "业务图",
        "desc": "99 流 91 体的全业务装配：数据→清洗→因子→信号→组合→风控→订单→执行→持仓→绩效。",
        "requires": [],
    },
    {
        "name": "real",
        "title": "实盘数据图",
        "desc": "通达信本地日线的双均线策略回测图（build_real_dsl）。",
        "requires": ["tdx_dir（缺省用默认目录，可用 TDX_VIPDOC 覆盖）"],
    },
    {
        "name": "csv",
        "title": "CSV 数据图",
        "desc": "外部 CSV 行情接入的回测图（build_real_dsl＋csv_path）。",
        "requires": ["csv_path（必填）"],
    },
)


def _kind_category(kind: str) -> str:
    """kind 前缀 → 事件类别（未知前缀归「通用」）。"""
    prefix = str(kind).split(".", 1)[0].lower()
    return _KIND_CATEGORIES.get(prefix, "通用")


def events_of(dsl) -> list:
    """事件字典：流 schema 并集 kind → 所属流/类别（与给定 DSL 流 schema 精确一致）。

    返回按 kind 排序的条目列表：{"kind", "streams"（声明该 kind 的流，按声明序）, "category"}。
    """
    if not isinstance(dsl, dict):
        return []
    by_kind: dict = {}
    for spec in dsl.get("streams") or []:
        if not isinstance(spec, dict):
            continue
        name = str(spec.get("name") or "")
        for kind in spec.get("schema") or []:
            kind = str(kind)
            entry = by_kind.setdefault(kind, {"kind": kind, "streams": [], "category": ""})
            if name and name not in entry["streams"]:
                entry["streams"].append(name)
    events = []
    for kind in sorted(by_kind):
        entry = by_kind[kind]
        entry["category"] = _kind_category(kind)
        events.append(entry)
    return events


def timer_kinds(dsl) -> list:
    """定时 kind 集：DSL 全部节点（含复合体子体）timers 声明的 kind 并集（排序）。"""
    if not isinstance(dsl, dict):
        return []
    kinds: set = set()

    def _collect(node) -> None:
        if not isinstance(node, dict):
            return
        for spec in node.get("timers") or []:
            kind = str((spec or {}).get("kind") or "")
            if kind:
                kinds.add(kind)
        for child in node.get("children") or []:
            _collect(child)

    for node in dsl.get("bodies") or []:
        _collect(node)
    return sorted(kinds)


def template_dsl(name, params=None) -> dict:
    """模板 DSL 深拷贝：demo/business 内置；real/csv 走 build_real_dsl（csv 需 csv_path）。"""
    params = dict(params or {})
    key = str(name or "").lower()
    if key == "demo":
        return build_demo_dsl()
    if key == "business":
        return build_business_dsl()
    if key in ("real", "csv"):
        csv_path = params.get("csv_path") or None
        if key == "csv" and not csv_path:
            raise ValueError("csv 模板需要 csv_path")
        return build_real_dsl(
            tdx_dir=params.get("tdx_dir"),
            symbols=params.get("symbols"),
            start=params.get("start"),
            end=params.get("end"),
            fast=int(params.get("fast", 5)),
            slow=int(params.get("slow", 20)),
            min_spread=float(params.get("min_spread", 0.0)),
            notional=float(params.get("notional", 1000000.0)),
            cash=float(params.get("cash", 1000000.0)),
            loop_groups=bool(params.get("loop_groups", False)),
            csv_path=csv_path,
            day_interval=float(params.get("day_interval", 24.0)),
        )
    raise ValueError("未知模板: %r（可用: demo/business/real/csv）" % (name,))


def template_summaries() -> list:
    """四模板摘要：名称/标题/描述/依赖＋可构建时的 bodies/streams 计数。"""
    out = []
    for spec in _TEMPLATES:
        entry = dict(spec)
        try:
            dsl = template_dsl(spec["name"])
            entry["bodies"] = len(dsl.get("bodies") or [])
            entry["streams"] = len(dsl.get("streams") or [])
        except Exception:
            entry["bodies"] = None
            entry["streams"] = None
        out.append(entry)
    return out


def catalog_view(dsl=None) -> dict:
    """资源库聚合视图（GET /api/designer/catalog 的数据面；输出确定性）。

    顶层键：types（按域分组的类型目录）/type_count/domains/columns/cards/
    port_families/port_family_groups/formulas/events/timer_kinds/templates。
    """
    dsl = dsl if isinstance(dsl, dict) else None
    types: dict = {domain: [] for domain in VALID_DOMAINS}
    for type_name, meta in TYPE_META.items():
        entry = dict(meta)
        entry["type"] = type_name
        types.setdefault(meta["domain"], []).append(entry)
    for domain in types:
        types[domain].sort(key=lambda entry: entry["type"])
    return {
        "types": types,
        "type_count": len(TYPE_FACTORIES),
        "domains": [{"key": key, "title": DOMAIN_TITLES[key]} for key in VALID_DOMAINS],
        "columns": [dict(column) for column in COLUMNS],
        "cards": [dict(card) for card in CARDS],
        "port_families": {name: family.to_dict() for name, family in FAMILIES.items()},
        "port_family_groups": {title: list(names) for title, names in FAMILY_GROUPS},
        "formulas": formula_registry_view(),
        "events": events_of(dsl),
        "timer_kinds": timer_kinds(dsl),
        "templates": template_summaries(),
    }


# ==================== 任务 3：免挂载校验与编译产物视图 ====================


def _walk_nodes(nodes) -> list:
    """递归收集全部体节点（含 composite 子体）；非 dict 节点跳过。"""
    out = []
    for node in nodes or []:
        if not isinstance(node, dict):
            continue
        out.append(node)
        out.extend(_walk_nodes(node.get("children")))
    return out


def _declared_flows(node) -> tuple:
    """声明面（订阅, 产出）：仅收字符串项，缺省为空列表。"""
    subs = [name for name in node.get("subscribe") or [] if isinstance(name, str)]
    prods = [name for name in node.get("produce") or [] if isinstance(name, str)]
    return subs, prods


def _boundary_flows(node) -> tuple:
    """体边界（订阅, 产出）。

    叶子体取声明面；复合体与编译同口径——CompositeBody 的订阅/产出由子体
    并集递归派生（忽略节点级 subscribe/produce），产出保留全并集（外部订阅
    者可见），订阅侧剔除体内自产流：子体互连是内部接线，「composite 内部
    子体互连不构成顶层环」（DEMO/BUSINESS 的 clean.hotspot 扫描→打分内部
    交接即此类，不得报告为父体自环）。
    """
    children = node.get("children")
    if not isinstance(children, list) or not children:
        return _declared_flows(node)
    subs: list = []
    prods: list = []
    for child in children:
        child_subs, child_prods = _boundary_flows(child if isinstance(child, dict) else {})
        for name in child_subs:
            if name not in subs:
                subs.append(name)
        for name in child_prods:
            if name not in prods:
                prods.append(name)
    internal = set(prods)
    return [name for name in subs if name not in internal], prods


def _tarjan_scc(order, adjacency) -> list:
    """迭代式 Tarjan 强连通分量（自实现，无第三方依赖，不受递归深度限制）。

    order 为体 id 遍历序，adjacency 为 id → [(邻点, 流名), …]；返回各 SCC
    的成员 id 列表（成员按图发现顺序），整体为 Tarjan 完成序。
    """
    index: dict = {}
    low: dict = {}
    on_stack: set = set()
    stack: list = []
    sccs: list = []
    counter = 0
    for root in order:
        if root in index:
            continue
        work = [[root, 0]]
        while work:
            frame = work[-1]
            node, ptr = frame
            if ptr == 0:
                index[node] = counter
                low[node] = counter
                counter += 1
                stack.append(node)
                on_stack.add(node)
            neighbors = adjacency.get(node) or []
            descended = False
            while ptr < len(neighbors):
                nxt = neighbors[ptr][0]
                ptr += 1
                frame[1] = ptr
                if nxt not in index:
                    work.append([nxt, 0])
                    descended = True
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            if descended:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                members = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    members.append(member)
                    if member == node:
                        break
                sccs.append(members)
    return sccs


def _cycle_order(members, inner_adjacency) -> list:
    """环序：从字典序最小成员沿环内边贪心走（下一跳取最小未访成员），
    走不通时回退成员字典序（保证确定性）。"""
    pending = sorted(set(members))
    pending_set = set(pending)
    current = pending.pop(0)
    pending_set.discard(current)
    order = [current]
    while pending:
        nexts = sorted(
            {
                neighbour
                for neighbour in inner_adjacency.get(current) or []
                if neighbour in pending_set
            }
        )
        if not nexts:
            return sorted(members)
        current = nexts[0]
        pending.remove(current)
        pending_set.discard(current)
        order.append(current)
    return order


def _cycle_record(members, member_set, edges, node_map) -> dict:
    """单环结果：环序成员＋环内全部边（含自环）＋ delayed 标记。"""
    inner_adjacency: dict = {}
    for edge in edges:
        if edge["from"] in member_set and edge["to"] in member_set:
            inner_adjacency.setdefault(edge["from"], []).append(edge["to"])
    bodies = _cycle_order(members, inner_adjacency)
    delayed = any(
        isinstance(node_map.get(body_id), dict)
        and node_map[body_id].get("type") == "delay"
        for body_id in bodies
    )
    return {
        "bodies": bodies,
        "edges": [
            dict(edge)
            for edge in edges
            if edge["from"] in member_set and edge["to"] in member_set
        ],
        "delayed": delayed,
    }


def detect_cycles(dsl) -> list:
    """体级反馈环检测（任务 3；validate_design 的环检测面）。

    图口径：节点＝DSL bodies 顶层体（composite 子体不单列——子体对外经父体
    边界，复合体内部子体互连不构成顶层环）；有向边＝A 产出流 s 且 B 订阅流
    s ⇒ A→B（复合体边界经 _boundary_flows 派生，与编译口径一致）；自环
    （体订阅自己产出的流）也是环；timer.ticks 为引擎注入流，无体产出，不构
    成边。自实现迭代 Tarjan SCC：SCC 尺寸 ≥2 即环，单点 SCC 仅在带自环时
    算环；纯 DAG 返回空列表。

    每个环：{bodies: [成员 id 按环序], edges: [{from, to, stream}, …]（环内
    全部边，含自环），delayed: bool}——delayed 表示环上含 dsl_type=="delay"
    的统一体（反馈已显式延迟，豁免 DS-CYCLE-01；严格口径：只看顶层体自身类
    型，composite 包 delay 子体不豁免）。结果按 bodies 字典序确定性排序。
    """
    nodes = (
        [node for node in dsl.get("bodies") or [] if isinstance(node, dict)]
        if isinstance(dsl, dict)
        else []
    )
    ids: list = []
    node_map: dict = {}
    for node in nodes:
        body_id = node.get("id")
        if not isinstance(body_id, str) or not body_id or body_id in node_map:
            continue  # 无效/重复 id 不入图（typesystem/编译阶段负责报错）
        ids.append(body_id)
        node_map[body_id] = node
    boundaries = {body_id: _boundary_flows(node_map[body_id]) for body_id in ids}
    subscribers: dict = {}
    for body_id in ids:
        for stream in boundaries[body_id][0]:
            subscribers.setdefault(stream, []).append(body_id)
    edges: list = []
    adjacency: dict = {}
    for producer in ids:
        for stream in boundaries[producer][1]:
            for consumer in subscribers.get(stream) or []:
                edges.append({"from": producer, "to": consumer, "stream": stream})
                adjacency.setdefault(producer, []).append((consumer, stream))
    cycles: list = []
    for members in _tarjan_scc(ids, adjacency):
        member_set = set(members)
        has_self_loop = any(
            neighbour == members[0] for neighbour, _ in adjacency.get(members[0], [])
        )
        if len(members) < 2 and not has_self_loop:
            continue
        cycles.append(_cycle_record(members, member_set, edges, node_map))
    cycles.sort(key=lambda cycle: cycle["bodies"])
    return cycles


def _designer_issue(code, level, body_ids, message) -> dict:
    """设计器级 issue（字段形状固定：code/level/body_ids/message）。"""
    return {
        "code": code,
        "level": level,
        "body_ids": list(body_ids),
        "message": message,
    }


def validate_design(dsl) -> dict:
    """免挂载设计校验管线（任务 3；POST /api/designer/validate）。

    流程＝类型检查（validate_dsl_types）→ 编译（compile_graph，内部先
    assert_types）→ lint（lint_graph）→ 环检测（detect_cycles）。纯函数：
    入参全程深拷贝（绝不改动调用方数据）、不挂载统一体、不触碰运行系统、
    不落盘。ok ＝ lint 无 error 级问题且无非延迟环。

    成功返回：{ok, compile_error: None, lint, cycles, issues}；类型/编译失败
    降级返回：{ok: False, compile_error: "…", type_errors: […（仅类型阶段失
    败时非空）], lint: {}, cycles: [], issues: [DS-COMPILE-01]}——绝不抛异常。

    issues（设计器级问题清单）：每个非延迟环一条 {code: "DS-CYCLE-01",
    level: "error", body_ids, message}；延迟环一条 level="info"（豁免）；编
    译失败一条 {code: "DS-COMPILE-01", level: "error"}。
    """
    dsl_copy = copy.deepcopy(dsl) if isinstance(dsl, dict) else {}
    type_errors: list = []
    try:
        type_errors = [
            item
            for item in validate_dsl_types(dsl_copy)
            if item.get("level") == "error"
        ]
        compiled = compile_graph(dsl_copy)
    except Exception as exc:  # ConfigError 及意外内部错误一律降级，绝不抛出
        message = "%s: %s" % (type(exc).__name__, exc)
        return {
            "ok": False,
            "compile_error": message,
            "type_errors": type_errors,
            "lint": {},
            "cycles": [],
            "issues": [
                _designer_issue("DS-COMPILE-01", "error", [], "编译失败: %s" % message)
            ],
        }
    # v3-7 任务 4（P4-H32）：lint 富化字段级 path（判据 5）——enrich_issue_paths
    # 副本收口（lint_graph 原始 6 键输出不动；三处既有形状断言保持绿）
    lint = enrich_issue_paths(lint_graph(compiled, dsl_copy))
    cycles = detect_cycles(dsl_copy)
    issues: list = []
    for cycle in cycles:
        chain = " → ".join(list(cycle["bodies"]) + [cycle["bodies"][0]])
        if cycle["delayed"]:
            issues.append(
                _designer_issue(
                    "DS-CYCLE-01",
                    "info",
                    cycle["bodies"],
                    "反馈环已含延迟统一体（豁免）: %s" % chain,
                )
            )
        else:
            issues.append(
                _designer_issue(
                    "DS-CYCLE-01",
                    "error",
                    cycle["bodies"],
                    "反馈环未插入延迟统一体: %s" % chain,
                )
            )
    pending = [cycle for cycle in cycles if not cycle["delayed"]]
    ok = lint["summary"]["errors"] == 0 and not pending
    return {
        "ok": ok,
        "compile_error": None,
        "lint": lint,
        "cycles": cycles,
        "issues": issues,
    }


def _timer_registry(compiled, dsl, expand) -> tuple:
    """定时注册表：DSL 各体 timers 声明（含 composite 子体声明与叶子自注册）
    ＋展开时子体 timer_specs 拆分预览（只读）。返回 (注册表, DSL 声明条数)。"""
    registry: list = []
    for node in _walk_nodes(dsl.get("bodies")):
        body_id = node.get("id")
        if not isinstance(body_id, str) or not body_id:
            continue
        for spec in node.get("timers") or []:
            if not isinstance(spec, dict):
                continue
            registry.append(
                {
                    "body": body_id,
                    "kind": str(spec.get("kind") or ""),
                    "interval": spec.get("interval", 1.0),
                    "end_time": spec.get("end_time"),
                    "child": str(spec.get("child") or spec.get("body_id") or ""),
                }
            )
    declared = len(registry)
    if expand:
        for body in compiled.bodies:
            for spec in getattr(body, "timer_specs", None) or []:
                if not isinstance(spec, dict):
                    continue
                registry.append(
                    {
                        "body": body.id,
                        "kind": str(spec.get("kind") or ""),
                        "interval": spec.get("interval", 1.0),
                        "end_time": spec.get("end_time"),
                        "child": "",
                    }
                )
    return registry, declared


def compile_view(dsl, expand=False, eliminate_pure=False) -> dict:
    """编译产物六表＋执行计划视图（任务 3；POST /api/designer/compile）。

    纯函数：只编译不挂载（不构建 System、不触碰运行系统、不落盘），入参深
    拷贝；expand/eliminate_pure 直通 compile_graph（展开复合体/消除纯转发
    体）。编译失败抛 ConfigError，由路由层按既有惯例转 400 {"error": …}（测
    试钉住）。

    顶层键：ok/counts ＋ 七视图——body_table（体表）/subscription_table（订
    阅表）/timer_registry（定时注册表）/stream_contracts（流契约表）/
    eliminations（纯转发消除记录）/snapshot_slots（六槽快照，编译不落
    seed_states，取统一体初始 state 如实反映）/execution_plan（执行计划）。
    counts.timers 与 execution_plan.timers 为 DSL 声明条数（编译/展开不改变
    定时注册数）。
    """
    dsl_copy = normalize_dsl_modules(copy.deepcopy(dsl)) if isinstance(dsl, dict) else {}
    compiled = compile_graph(dsl_copy, expand=expand, eliminate_pure=eliminate_pure)
    params_map: dict = {}
    for node in _walk_nodes(dsl_copy.get("bodies")):
        body_id = node.get("id")
        if isinstance(body_id, str) and body_id and body_id not in params_map:
            params = node.get("params")
            params_map[body_id] = params if isinstance(params, dict) else {}
    body_table = [
        {
            "id": body.id,
            "type": str(getattr(body, "dsl_type", "")),
            "role": str(getattr(body, "dsl_role", "")),
            "label": str(body.label),
            "subscribe": [str(name) for name in body.subscribe],
            "produce": [str(name) for name in body.produce],
            "params": copy.deepcopy(params_map.get(body.id) or {}),
        }
        for body in compiled.bodies
    ]
    subscription_table = [
        {
            "stream": spec.name,
            "producers": [
                body.id for body in compiled.bodies if spec.name in body.produce
            ],
            "subscribers": [
                body.id for body in compiled.bodies if spec.name in body.subscribe
            ],
            "kinds": sorted(spec.schema),
            "semantics": spec.semantics,
            "capacity": spec.capacity,
            "key": spec.key,
            "order": spec.order,
            "buffer": spec.buffer,
        }
        # 任务 6（R1）：内部指标流（compile_graph 尾部缺省补注册）不进设计器
        # 订阅表视图。
        for spec in compiled.streams
        if spec.name not in INTERNAL_STREAMS
    ]
    timer_registry, declared_timers = _timer_registry(compiled, dsl_copy, expand)
    stream_contracts = [
        {
            "name": spec.name,
            "schema": sorted(spec.schema),
            "key": spec.key,
            "order": spec.order,
            "buffer": spec.buffer,
            "semantics": spec.semantics,
            "capacity": spec.capacity,
        }
        # 任务 6（R1）：流契约表同口径剔除内部指标流。
        for spec in compiled.streams
        if spec.name not in INTERNAL_STREAMS
    ]
    eliminations = [copy.deepcopy(record) for record in compiled.eliminations]
    snapshot_slots = []
    for body in compiled.bodies:
        state = (
            compiled.seed_states[body.id]
            if body.id in compiled.seed_states
            else body.state
        )
        view = six_slot_view(state)
        snapshot_slots.append(
            {
                "id": body.id,
                "slots": {
                    slot["key"]: {
                        "present": not slot["empty"],
                        "summary": slot["summary"],
                    }
                    for slot in view["slots"]
                },
            }
        )
    execution_plan = {
        "order": [body.id for body in compiled.bodies],
        "timers": declared_timers,
        # 任务 6（R1）：执行计划流计数剔除内部指标流（与视图口径一致）。
        "streams": sum(
            1 for spec in compiled.streams if spec.name not in INTERNAL_STREAMS
        ),
        "expanded": bool(compiled.expanded),
        "eliminated": len(eliminations),
    }
    return {
        "ok": True,
        "counts": {
            "bodies": len(compiled.bodies),
            "streams": sum(
                1
                for spec in compiled.streams
                if spec.name not in INTERNAL_STREAMS
            ),
            "timers": declared_timers,
        },
        "body_table": body_table,
        "subscription_table": subscription_table,
        "timer_registry": timer_registry,
        "stream_contracts": stream_contracts,
        "eliminations": eliminations,
        "snapshot_slots": snapshot_slots,
        "execution_plan": execution_plan,
    }


# ==================== 任务 4：表达式控制台安全求值（eval_expression） ====================

# 输入上限与嵌套深度上限（防超长表达式/超深嵌套拖垮求值器）
_EXPRESSION_MAX_CHARS = 2000
_EXPRESSION_MAX_DEPTH = 64

# 白名单函数（floor/ceil 来自 math；其余为内置）
_EVAL_FUNCTIONS = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,
    "floor": math.floor,
    "ceil": math.ceil,
    "len": len,
    "sum": sum,
    "any": any,
    "all": all,
    "sorted": sorted,
}

# 二元/一元/比较运算符白名单（operator 派发，全程无 eval/exec）
_EVAL_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
}
_EVAL_UNARY_OPS = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Not: operator.not_,
}
_EVAL_COMPARE_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
    ast.In: lambda left, right: left in right,
    ast.NotIn: lambda left, right: left not in right,
}


class _ExpressionReject(Exception):
    """白名单外/危险输入的结构化拒绝信号（eval_expression 转为 {ok: False, error}）。"""


def _friendly_runtime_error(exc: BaseException) -> str:
    """求值期运行异常 → 友好中文错误消息。"""
    if isinstance(exc, ZeroDivisionError):
        return "除零错误: %s" % exc
    if isinstance(exc, KeyError):
        return "缺少键 %s" % (exc.args[0] if exc.args else exc)
    if isinstance(exc, AttributeError):
        return "属性不存在: %s" % exc
    if isinstance(exc, IndexError):
        return "索引越界: %s" % exc
    if isinstance(exc, TypeError):
        return "类型错误: %s" % exc
    return "%s: %s" % (type(exc).__name__, exc)


def _eval_node(node, sample, depth: int):
    """AST 节点白名单递归求值；越权节点与运行异常一律抛 _ExpressionReject。"""
    if depth > _EXPRESSION_MAX_DEPTH:
        raise _ExpressionReject("表达式嵌套过深（上限 %d 层）" % _EXPRESSION_MAX_DEPTH)
    if isinstance(node, ast.Constant):
        if node.value is None or isinstance(node.value, (bool, int, float, str)):
            return node.value
        raise _ExpressionReject("不支持的常量类型: %s" % type(node.value).__name__)
    if isinstance(node, ast.Name):
        if node.id != "sample":
            raise _ExpressionReject("未知名字 %r（仅允许 sample）" % node.id)
        return sample
    if isinstance(node, ast.Attribute):
        if "__" in node.attr:
            raise _ExpressionReject("属性名不允许包含双下划线: %r" % node.attr)
        value = _eval_node(node.value, sample, depth + 1)
        if isinstance(value, dict):
            # JSON 语义：点号取对象字段（sample.a == sample["a"]）
            try:
                return value[node.attr]
            except KeyError as exc:
                raise _ExpressionReject(_friendly_runtime_error(exc)) from None
        raise _ExpressionReject(
            "属性不存在: %r 类型的值不支持 .%s 字段访问（仅对象/字典支持点号取字段）"
            % (type(value).__name__, node.attr)
        )
    if isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Slice):
            raise _ExpressionReject("不允许切片")
        value = _eval_node(node.value, sample, depth + 1)
        index = _eval_node(node.slice, sample, depth + 1)
        try:
            return value[index]
        except Exception as exc:  # 运行异常统一转友好消息
            raise _ExpressionReject(_friendly_runtime_error(exc)) from None
    if isinstance(node, ast.BinOp):
        op = _EVAL_BIN_OPS.get(type(node.op))
        if op is None:
            raise _ExpressionReject("不支持的运算符: %s" % type(node.op).__name__)
        left = _eval_node(node.left, sample, depth + 1)
        right = _eval_node(node.right, sample, depth + 1)
        try:
            return op(left, right)
        except Exception as exc:
            raise _ExpressionReject(_friendly_runtime_error(exc)) from None
    if isinstance(node, ast.UnaryOp):
        op = _EVAL_UNARY_OPS.get(type(node.op))
        if op is None:
            raise _ExpressionReject("不支持的一元运算符: %s" % type(node.op).__name__)
        value = _eval_node(node.operand, sample, depth + 1)
        try:
            return op(value)
        except Exception as exc:
            raise _ExpressionReject(_friendly_runtime_error(exc)) from None
    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, sample, depth + 1)
        for op_node, comparator in zip(node.ops, node.comparators):
            op = _EVAL_COMPARE_OPS.get(type(op_node))
            if op is None:
                raise _ExpressionReject(
                    "不支持的比较运算符: %s" % type(op_node).__name__
                )
            right = _eval_node(comparator, sample, depth + 1)
            try:
                matched = op(left, right)
            except Exception as exc:
                raise _ExpressionReject(_friendly_runtime_error(exc)) from None
            if not matched:
                return False
            left = right
        return True
    if isinstance(node, ast.BoolOp):
        if not isinstance(node.op, (ast.And, ast.Or)):
            raise _ExpressionReject("不支持的逻辑运算符: %s" % type(node.op).__name__)
        is_and = isinstance(node.op, ast.And)
        result = _eval_node(node.values[0], sample, depth + 1)
        for value_node in node.values[1:]:
            if is_and and not result:
                return result
            if not is_and and result:
                return result
            result = _eval_node(value_node, sample, depth + 1)
        return result
    if isinstance(node, ast.IfExp):
        if _eval_node(node.test, sample, depth + 1):
            return _eval_node(node.body, sample, depth + 1)
        return _eval_node(node.orelse, sample, depth + 1)
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval_node(item, sample, depth + 1) for item in node.elts]
    if isinstance(node, ast.Dict):
        result = {}
        for key_node, value_node in zip(node.keys, node.values):
            if key_node is None:
                raise _ExpressionReject("不允许 ** 展开")
            key = _eval_node(key_node, sample, depth + 1)
            value = _eval_node(value_node, sample, depth + 1)
            try:
                result[key] = value
            except TypeError as exc:
                raise _ExpressionReject(_friendly_runtime_error(exc)) from None
        return result
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise _ExpressionReject("仅允许调用白名单函数（不允许方法调用）")
        func = _EVAL_FUNCTIONS.get(node.func.id)
        if func is None:
            raise _ExpressionReject(
                "不允许调用 %r（白名单函数: %s）"
                % (node.func.id, "、".join(_EVAL_FUNCTIONS))
            )
        if node.keywords:
            raise _ExpressionReject("不允许关键字参数")
        args = [_eval_node(arg, sample, depth + 1) for arg in node.args]
        try:
            return func(*args)
        except Exception as exc:
            raise _ExpressionReject(_friendly_runtime_error(exc)) from None
    # 其余节点（lambda/生成器/推导式/星号/命名表达式/await…）一律拒绝
    raise _ExpressionReject("不支持的表达式节点: %s" % type(node).__name__)


def eval_expression(expr, sample):
    """表达式控制台安全求值：AST 白名单遍历（禁 eval/exec；永不抛异常）。

    允许：数字/字符串/布尔/None 常量；名字 sample；sample 属性与下标访问（可嵌套
    sample.a.b[0]）；+ - * / % ** //；一元 - + not；链式比较；and/or（短路）；
    三元 x if c else y；list/tuple/dict 字面量；白名单函数
    abs/min/max/round/floor/ceil/len/sum/any/all/sorted。
    拒绝（结构化 {ok: False, error: "…原因…"}，非异常）：白名单外名字（含
    eval/exec/import/open）与方法调用、双下划线属性、lambda/生成器/推导式/星号/
    切片/关键字参数/赋值与语句节点、超长（>2000 字符）、语法错误、嵌套过深、
    运行期异常（除零/缺键/越界/类型等转友好消息）。
    返回 {ok: True, value}（value 保证 JSON 可序列化，否则转 repr 字符串并注明）
    或 {ok: False, error}。
    """
    if not isinstance(expr, str):
        return {
            "ok": False,
            "error": "表达式必须是字符串（got %s）" % type(expr).__name__,
        }
    if len(expr) > _EXPRESSION_MAX_CHARS:
        return {
            "ok": False,
            "error": "表达式过长（%d 字符，上限 %d）"
            % (len(expr), _EXPRESSION_MAX_CHARS),
        }
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        return {"ok": False, "error": "表达式语法错误: %s" % (exc.msg or exc)}
    except (ValueError, MemoryError, RecursionError) as exc:
        # ValueError：源含 NUL 等；MemoryError/RecursionError：超深括号
        return {"ok": False, "error": "表达式解析失败: %s" % exc}
    try:
        value = _eval_node(tree.body, sample, 0)
    except _ExpressionReject as exc:
        return {"ok": False, "error": str(exc)}
    except RecursionError:
        return {"ok": False, "error": "表达式嵌套过深"}
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        # 不可 JSON 序列化（非字符串键 dict/NaN 等）→ 转 repr 字符串并注明
        return {
            "ok": True,
            "value": repr(value),
            "note": "结果不可 JSON 序列化，已转为 repr 字符串",
        }
    return {"ok": True, "value": value}


# ==================== 任务 5：重构日志（发布/版本/回滚已收口定义库，MF-19） ====================

DEFAULT_REFACTOR_DIR = "artifacts/refactor"

_REFACTOR_KIND_UNSAFE_RE = re.compile(r"[^0-9A-Za-z_.\-]+")


def _canonical_design_text(dsl) -> str:
    """DSL 规范化 JSON 文本（digest 基准：键排序＋紧凑分隔符＋非 ASCII 原样）。"""
    return json.dumps(dsl, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _design_digest(dsl) -> str:
    """DSL 摘要：规范化 JSON 文本的 UTF-8 sha256（hex）。"""
    return hashlib.sha256(_canonical_design_text(dsl).encode("utf-8")).hexdigest()


def _write_json(path: str, payload) -> None:
    """确定性 JSON 落盘（sort_keys＋indent=2＋非 ASCII 原样；临时文件＋原子替换）。"""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    text = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp_path, path)


def _top_names(dsl, key: str) -> set:
    """DSL 顶层 bodies[id] / streams[name] 名称集合（非 dict 项与缺名项跳过）。"""
    if not isinstance(dsl, dict):
        return set()
    items = dsl.get(key)
    if not isinstance(items, list):
        return set()
    field = "id" if key == "bodies" else "name"
    names = set()
    for item in items:
        if isinstance(item, dict) and isinstance(item.get(field), str):
            names.add(item[field])
    return names


def record_refactor(kind, from_dsl, to_dsl, note="", directory=DEFAULT_REFACTOR_DIR):
    """记录一次 DSL 级重构 → design-<UTC毫秒>-<kind>.json；返回记录。

    记录字段：kind/note/ts/from_digest/to_digest/semantic_diff（sdk.refactor 的
    SEMANTIC_DIFF 文案，只读引用）/equivalence（"折叠/展开外部事件序列等价（I11）"）/
    summary（前后顶层 bodies[id] 与 streams[name] 的 added/removed 对比）。kind 仅
    用于文件名时做净化（非法字符转 _），记录内保留原样。
    """
    record = {
        "kind": str(kind),
        "note": str(note or ""),
        "ts": time.time(),
        "from_digest": _design_digest(from_dsl),
        "to_digest": _design_digest(to_dsl),
        "semantic_diff": list(SEMANTIC_DIFF),
        "equivalence": EQUIVALENCE,
        "summary": {
            "bodies": {
                "added": sorted(
                    _top_names(to_dsl, "bodies") - _top_names(from_dsl, "bodies")
                ),
                "removed": sorted(
                    _top_names(from_dsl, "bodies") - _top_names(to_dsl, "bodies")
                ),
            },
            "streams": {
                "added": sorted(
                    _top_names(to_dsl, "streams") - _top_names(from_dsl, "streams")
                ),
                "removed": sorted(
                    _top_names(from_dsl, "streams") - _top_names(to_dsl, "streams")
                ),
            },
        },
    }
    safe_kind = _REFACTOR_KIND_UNSAFE_RE.sub("_", record["kind"]) or "refactor"
    os.makedirs(directory, exist_ok=True)
    _write_json(
        os.path.join(
            directory, "design-%d-%s.json" % (int(record["ts"] * 1000), safe_kind)
        ),
        record,
    )
    return record


def list_refactors(directory=DEFAULT_REFACTOR_DIR):
    """重构日志列表（仅 design-*.json；按 ts 降序；不动既有 refactor-expand-* 等）。"""
    if not os.path.isdir(directory):
        return []
    records = []
    for name in os.listdir(directory):
        if not (name.startswith("design-") and name.endswith(".json")):
            continue
        try:
            with open(os.path.join(directory, name), encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(payload, dict):
            records.append(payload)
    records.sort(key=lambda item: -(float(item.get("ts") or 0.0)))
    return records
