"""模式库：A–I 九类容器代表模板 + 11 功能域代表模板。

每个模板都是可直接 ``compile_graph`` 的 DSL，并能注入一条来源事件后运行。
模板只使用既有统一体类型（demo_mapper/demo_sink/clock_heartbeat/hotspot_scan/
materializer/pool/signal_threshold/composite/forwarder），不新增业务 Body。
"""

from __future__ import annotations

import copy

SEM_SNAPSHOT = "Snapshot"
SEM_DELTA = "Delta"
SEM_COMMAND = "Command"


def _stream(name, kinds, semantics=SEM_SNAPSHOT, capacity=64):
    """流六元组声明。"""
    return {
        "name": name,
        "schema": list(kinds),
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _container(category, name):
    """容器标注（纯组织性由统一体自身 forward_only 判据决定）。"""
    return {"category": category, "name": name}


def _mapper(body_id, subscribe, produce):
    return {
        "id": body_id,
        "type": "demo_mapper",
        "label": body_id,
        "role": "operator",
        "subscribe": [subscribe],
        "produce": [produce],
    }


def _sink(body_id, subscribe, container=None):
    node = {
        "id": body_id,
        "type": "demo_sink",
        "label": body_id,
        "role": "operator",
        "subscribe": [subscribe],
        "produce": [],
    }
    if container:
        node["container"] = container
    return node


# ---- A–I 容器分类模板 ----
def _build_a():
    """A 纯组织：forwarder 转发 + 下游映射/汇。"""
    return {
        "version": "pattern-A",
        "streams": [
            _stream("a.in", ["a.in"]),
            _stream("a.mid", ["a.in"]),
            _stream("a.out", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "a.group",
                "type": "forwarder",
                "label": "纯组织编组",
                "role": "container",
                "subscribe": ["a.in"],
                "produce": ["a.mid"],
                "container": _container("A", "分层编组"),
            },
            _mapper("a.map", "a.mid", "a.out"),
            _sink("a.sink", "a.out"),
        ],
    }


def _build_b():
    """B 路由：复合体按 kind 分流到映射与汇。"""
    return {
        "version": "pattern-B",
        "streams": [
            _stream("b.in", ["b.in"]),
            _stream("b.left", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "b.router",
                "type": "composite",
                "label": "分流路由",
                "role": "container",
                "folded": True,
                "container": _container("B", "分流路由"),
                "children": [
                    {
                        "id": "b.left.map",
                        "type": "demo_mapper",
                        "label": "左支映射",
                        "subscribe": ["b.in"],
                        "produce": ["b.left"],
                    },
                    {
                        "id": "b.right.sink",
                        "type": "demo_sink",
                        "label": "右支汇",
                        "subscribe": ["b.left"],
                        "produce": [],
                    },
                ],
                "dispatch": [
                    {"child": "b.left.map", "kinds": ["b.in"]},
                    {"child": "b.right.sink", "kinds": ["demo.mapped"]},
                ],
            }
        ],
    }


def _build_c():
    """C 状态缓冲：映射后接计数缓冲叶子。"""
    return {
        "version": "pattern-C",
        "streams": [
            _stream("c.in", ["c.in"]),
            _stream("c.mid", ["demo.mapped"]),
        ],
        "bodies": [
            _mapper("c.map", "c.in", "c.mid"),
            _sink("c.buffer", "c.mid", _container("C", "计数缓冲")),
        ],
    }


def _build_d():
    """D 批处理：Delta 流经物化体汇聚为 Snapshot。"""
    return {
        "version": "pattern-D",
        "streams": [
            _stream("d.in", ["d.in"]),
            _stream("d.delta", ["demo.delta"], SEM_DELTA),
            _stream("d.snapshot", ["demo.snapshot"], SEM_SNAPSHOT),
        ],
        "bodies": [
            {
                "id": "d.scan",
                "type": "hotspot_scan",
                "label": "扫描产 Delta",
                "subscribe": ["d.in"],
                "produce": ["d.delta"],
            },
            {
                "id": "d.materialize",
                "type": "materializer",
                "label": "物化批处理",
                "role": "operator",
                "container": _container("D", "物化批处理"),
                "subscribe": ["d.delta"],
                "produce": ["d.snapshot"],
                "params": {
                    "input_stream": "d.delta",
                    "output_stream": "d.snapshot",
                    "out_kind": "demo.snapshot",
                },
            },
            _sink("d.sink", "d.snapshot"),
        ],
    }


def _build_e():
    """E 控制流：折叠复合体带一条定时注册。"""
    return {
        "version": "pattern-E",
        "streams": [
            _stream("e.in", ["e.in"]),
            _stream("e.out", ["demo.mapped"]),
            _stream("timer.ticks", ["timer.tick"]),
        ],
        "bodies": [
            _mapper("e.map", "e.in", "e.out"),
            {
                "id": "e.control",
                "type": "composite",
                "label": "定时控制",
                "role": "container",
                "folded": True,
                "container": _container("E", "定时控制"),
                "children": [
                    {
                        "id": "e.leaf",
                        "type": "demo_sink",
                        "label": "定时叶子",
                        "subscribe": ["e.out"],
                        "produce": [],
                    }
                ],
                "dispatch": [{"child": "e.leaf"}],
                "timers": [{"child": "e.leaf", "kind": "e.tick", "interval": 1.0}],
            },
        ],
    }


def _build_f():
    """F 生命周期：阈值信号写池，池产出四条读接口。"""
    return {
        "version": "pattern-F",
        "streams": [
            _stream("f.in", ["f.in"]),
            _stream("f.delta", ["demo.delta"], SEM_DELTA),
            _stream("pool.command", ["pool.command"], SEM_COMMAND, 32),
            _stream("pool.snapshot", ["pool.snapshot"], SEM_SNAPSHOT, 32),
            _stream("pool.delta", ["pool.delta"], SEM_DELTA),
            _stream("pool.sorted", ["pool.sorted"], SEM_SNAPSHOT, 32),
            _stream("pool.alert", ["pool.alert"], SEM_SNAPSHOT, 32),
            _stream("timer.ticks", ["timer.tick"]),
        ],
        "bodies": [
            {
                "id": "f.scan",
                "type": "hotspot_scan",
                "label": "候选扫描",
                "subscribe": ["f.in"],
                "produce": ["f.delta"],
            },
            {
                "id": "f.signal",
                "type": "signal_threshold",
                "label": "阈值信号",
                "subscribe": ["f.delta"],
                "produce": ["pool.command"],
                "params": {"threshold": 2},
            },
            {
                "id": "f.pool",
                "type": "pool",
                "label": "候选池",
                "role": "pool",
                "container": _container("F", "候选池"),
                "subscribe": ["pool.command", "timer.ticks"],
                "produce": ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"],
                "params": {"capacity": 5, "expire_seconds": 4.0, "expire_interval": 2.0},
            },
            _sink("f.sink", "pool.snapshot"),
        ],
    }


def _build_composite_pipeline(prefix, category, title):
    """G/H 共用：折叠复合体内 stage 映射 + tail 汇。"""
    mid = "%s.mid" % prefix
    return {
        "version": "pattern-%s" % category,
        "streams": [
            _stream("%s.in" % prefix, ["%s.in" % prefix]),
            _stream(mid, ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "%s.pipeline" % prefix,
                "type": "composite",
                "label": title,
                "role": "container",
                "folded": True,
                "container": _container(category, title),
                "children": [
                    {
                        "id": "%s.stage" % prefix,
                        "type": "demo_mapper",
                        "label": "阶段",
                        "subscribe": ["%s.in" % prefix],
                        "produce": [mid],
                    },
                    {
                        "id": "%s.tail" % prefix,
                        "type": "demo_sink",
                        "label": "尾部",
                        "subscribe": [mid],
                        "produce": [],
                    },
                ],
                "dispatch": [
                    {"child": "%s.stage" % prefix, "kinds": ["%s.in" % prefix]},
                    {"child": "%s.tail" % prefix, "kinds": ["demo.mapped"]},
                ],
            }
        ],
    }


def _build_g():
    """G 组合编排：折叠内 stage → tail。"""
    return _build_composite_pipeline("g", "G", "组合编排")


def _build_h():
    """H 观测风控：折叠内 probe → audit。"""
    return _build_composite_pipeline("h", "H", "观测风控")


def _build_i():
    """I 类部署容器：声明双进程边界与跨进程流（══╳══），联动 E-PORT-17。

    顶层 ``processes`` 声明两个部署进程；i.cross 为跨进程流，i.deploy 持
    CrossProcess 出端口、i.map 持 CrossProcess 入端口，跨进程可见性由
    E-PORT-17 检查约束（缺 ``processes`` 边界即 error）。
    """
    return {
        "version": "pattern-I",
        "processes": [{"id": "proc_a"}, {"id": "proc_b"}],
        "streams": [
            _stream("i.in", ["i.in"]),
            _stream("i.cross", ["i.in"]),
            _stream("i.out", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "i.deploy",
                "type": "forwarder",
                "label": "部署边界",
                "role": "container",
                "process": "proc_a",
                "subscribe": ["i.in"],
                "produce": ["i.cross"],
                "ports": {"out": {"i.cross": {"family": "CrossProcess"}}},
                "container": _container("I", "部署边界"),
            },
            {
                **_mapper("i.map", "i.cross", "i.out"),
                "process": "proc_b",
                "ports": {"in": {"i.cross": {"family": "CrossProcess"}}},
            },
            {**_sink("i.sink", "i.out"), "process": "proc_b"},
        ],
    }


CATEGORY_PATTERNS = [
    {"category": "A", "name": "纯组织编组", "description": "纯组织转发，无本层 state/产出，编译期可消除", "build": _build_a},
    {"category": "B", "name": "分流路由", "description": "折叠复合体按 kind 分流到映射与汇", "build": _build_b},
    {"category": "C", "name": "计数缓冲", "description": "映射后接有状态计数缓冲叶子", "build": _build_c},
    {"category": "D", "name": "物化批处理", "description": "Delta 流经物化体汇聚为 Snapshot", "build": _build_d},
    {"category": "E", "name": "定时控制", "description": "折叠复合体带唯一定时注册", "build": _build_e},
    {"category": "F", "name": "生命周期池", "description": "阈值信号写池，池产出四条读接口", "build": _build_f},
    {"category": "G", "name": "组合流水线", "description": "折叠内 stage 映射后接 tail 汇", "build": _build_g},
    {"category": "H", "name": "观测风控", "description": "折叠内 probe 映射后接 audit 汇", "build": _build_h},
    {"category": "I", "name": "部署边界容器", "description": "声明进程边界与跨进程流（CrossProcess，E-PORT-17 联动）", "build": _build_i},
]


# ---- 11 功能域模板 ----
def _simple_domain(prefix, title):
    """通用域模板：输入 → 映射 → 汇。"""
    return {
        "version": "domain-%s" % prefix,
        "streams": [
            _stream("%s.in" % prefix, ["%s.in" % prefix]),
            _stream("%s.out" % prefix, ["demo.mapped"]),
        ],
        "bodies": [
            _mapper("%s.mapper" % prefix, "%s.in" % prefix, "%s.out" % prefix),
            _sink("%s.sink" % prefix, "%s.out" % prefix),
        ],
    }


def _build_clock():
    """时钟域：心跳体 + 输入映射链。"""
    dsl = _simple_domain("clock", "时钟")
    dsl["streams"].append(_stream("timer.ticks", ["timer.tick"]))
    dsl["bodies"].append(
        {
            "id": "clock.heartbeat",
            "type": "clock_heartbeat",
            "label": "心跳时钟",
            "role": "container",
            "subscribe": ["timer.ticks"],
            "produce": [],
        }
    )
    return dsl


def _build_signal():
    """信号域：扫描产 Delta → 阈值信号产 Command。"""
    return {
        "version": "domain-signal",
        "streams": [
            _stream("signal.in", ["signal.in"]),
            _stream("signal.delta", ["demo.delta"], SEM_DELTA),
            _stream("signal.command", ["pool.command"], SEM_COMMAND, 32),
        ],
        "bodies": [
            {
                "id": "signal.scan",
                "type": "hotspot_scan",
                "label": "信号扫描",
                "subscribe": ["signal.in"],
                "produce": ["signal.delta"],
            },
            {
                "id": "signal.threshold",
                "type": "signal_threshold",
                "label": "阈值信号",
                "subscribe": ["signal.delta"],
                "produce": ["signal.command"],
                "params": {"threshold": 2},
            },
            {
                "id": "signal.audit",
                "type": "demo_sink",
                "label": "信号汇",
                "subscribe": ["signal.command"],
                "produce": [],
            },
        ],
    }


def _build_position():
    """持仓域：池角色维护持仓簿并产出四条读接口。"""
    return {
        "version": "domain-position",
        "streams": [
            _stream("position.in", ["position.in"]),
            _stream("position.delta", ["demo.delta"], SEM_DELTA),
            _stream("pool.command", ["pool.command"], SEM_COMMAND, 32),
            _stream("pool.snapshot", ["pool.snapshot"], SEM_SNAPSHOT, 32),
            _stream("pool.delta", ["pool.delta"], SEM_DELTA),
            _stream("pool.sorted", ["pool.sorted"], SEM_SNAPSHOT, 32),
            _stream("pool.alert", ["pool.alert"], SEM_SNAPSHOT, 32),
            _stream("timer.ticks", ["timer.tick"]),
        ],
        "bodies": [
            {
                "id": "position.scan",
                "type": "hotspot_scan",
                "label": "持仓扫描",
                "subscribe": ["position.in"],
                "produce": ["position.delta"],
            },
            {
                "id": "position.signal",
                "type": "signal_threshold",
                "label": "持仓阈值",
                "subscribe": ["position.delta"],
                "produce": ["pool.command"],
                "params": {"threshold": 2},
            },
            {
                "id": "position.book",
                "type": "pool",
                "label": "持仓簿",
                "role": "pool",
                "subscribe": ["pool.command", "timer.ticks"],
                "produce": ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"],
                "params": {"capacity": 3, "expire_seconds": 6.0},
            },
            _sink("position.audit", "pool.snapshot"),
        ],
    }


DOMAIN_PATTERNS = [
    {"domain": "clock", "name": "时钟", "card_id": "clock.heartbeat", "build": _build_clock},
    {"domain": "data", "name": "数据", "card_id": "data.market_source", "build": lambda: _simple_domain("data", "数据")},
    {"domain": "clean", "name": "清洗", "card_id": "clean.bar_validator", "build": lambda: _simple_domain("clean", "清洗")},
    {"domain": "factor", "name": "因子", "card_id": "factor.momentum", "build": lambda: _simple_domain("factor", "因子")},
    {"domain": "signal", "name": "信号", "card_id": "signal.threshold", "build": _build_signal},
    {"domain": "portfolio", "name": "组合", "card_id": "portfolio.weights", "build": lambda: _simple_domain("portfolio", "组合")},
    {"domain": "risk", "name": "风控", "card_id": "risk.gate", "build": lambda: _simple_domain("risk", "风控")},
    {"domain": "order", "name": "订单", "card_id": "order.intent_gen", "build": lambda: _simple_domain("order", "订单")},
    {"domain": "exec", "name": "执行", "card_id": "exec.matcher", "build": lambda: _simple_domain("exec", "执行")},
    {"domain": "position", "name": "持仓", "card_id": "position.book", "build": _build_position},
    {"domain": "metrics", "name": "绩效", "card_id": "metrics.performance", "build": lambda: _simple_domain("metrics", "绩效")},
]


def build_category(category) -> dict:
    """按 A–I 分类返回 DSL 深拷贝。"""
    for item in CATEGORY_PATTERNS:
        if item["category"] == str(category):
            return copy.deepcopy(item["build"]())
    raise KeyError("未知容器分类: %r" % (category,))


def build_domain(domain) -> dict:
    """按 11 功能域返回 DSL 深拷贝。"""
    for item in DOMAIN_PATTERNS:
        if item["domain"] == str(domain):
            return copy.deepcopy(item["build"]())
    raise KeyError("未知功能域: %r" % (domain,))


def all_patterns() -> dict:
    """全部模板：键为 A–I 与 11 个域名，值为可直接编译的 DSL。"""
    out = {}
    for item in CATEGORY_PATTERNS:
        out[item["category"]] = copy.deepcopy(item["build"]())
    for item in DOMAIN_PATTERNS:
        out[item["domain"]] = copy.deepcopy(item["build"]())
    return out


def pattern_summary() -> dict:
    """给 API 的精简清单（不含构建函数）。"""
    return {
        "categories": [
            {
                "category": item["category"],
                "name": item["name"],
                "description": item["description"],
            }
            for item in CATEGORY_PATTERNS
        ],
        "domains": [
            {"domain": item["domain"], "name": item["name"], "card_id": item["card_id"]}
            for item in DOMAIN_PATTERNS
        ],
    }
