# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 18/20）：ai_gateway——AI 工具网关体
（bodies/ai_gateway.py：sys.lifecycle 控制角色，白名单十一工具全只读/
提案，零产出体；五禁——无第 12 工具、零写、采纳走 PATCH，任务 12）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_ai_gateway）：sys.lifecycle 流＋ctl 流＋ai_gateway
  平台单例节点。走真实 compile_graph→TYPE_FACTORIES._factory_
  ai_gateway→build_system（编译实例 store=None 结构占位）。
- DefinitionStore 真实现绑定 tmp 目录（装配侧同款后绑定）：store 只读
  API 面（五禁⑤）——read/search/testDefinition/generatePreview 等全
  工具走真库真定义。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；生命周期事件计数经真实总线。

§5 自由功能（网关机制全集）
- 白名单十一工具全集（AI_TOOLS 闭包；tools_view count 恒 11）；
- 未知工具拒绝（UnknownAiToolError——无第 12 工具）；
- 编译实例占位：store 工具 RuntimeError（五禁⑤）＋免 store 工具照常
  （explainProblem/suggestFix 规则元数据确定性零推理）；
- 生命周期计数（排空链第六体——received 逐事件，零产出）；
- 装配面只读四工具（read/search 零写字节对照）；
- proposeDefinition create/update 提案（rationale 必填、applied 恒
  False、adopt=PATCH 人工采纳面）；
- generatePreview 纯算预览零落盘（五禁②）；
- testDefinition suites 守卫＋只读真跑；
- proposeMigration from/to 必填＋步词汇表草案；
- 固定 ts 双驱动一致（剥墙钟 last_at）；平台单例负例。

§7 r_specific 覆盖（2 条全文见 task4/b12-r-digest.md）
- R-F11-056（AI 网关白名单十一工具）——案例 1/2/3/4/5/6/8/9/12/13。
- R-F11-073（五禁：白名单外无工具、纯算不落盘、全工具零写、无发布/
  合并工具、store 只读 API 面）——案例 5/7/10/11。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bodies.ai_gateway import AI_TOOLS, UnknownAiToolError
from config.definition_store import DefinitionNotFound, DefinitionStore
from config.graph import ConfigError, LIFECYCLE_KINDS, compile_graph


def _stream(name, schema, key="subject", semantics="Snapshot", capacity=64):
    return {
        "name": name,
        "schema": list(schema),
        "key": key,
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _lifecycle_stream():
    """sys.lifecycle 流：镜像 run.py 装配规格（cap 512）。"""
    return _stream(
        "sys.lifecycle",
        sorted(LIFECYCLE_KINDS),
        key="id",
        semantics="Snapshot",
        capacity=512,
    )


def _ctl_stream():
    """定时控制流：装配加入的 sys.timer.control 订阅 ctl，故自建 DSL 必须声明。"""
    return _stream(
        "ctl",
        ["ctrl.timer.register", "ctrl.graph.switch"],
        semantics="Command",
        capacity=32,
    )


def _dsl_ai_gateway():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": [
            {
                "id": "ai_gateway",
                "type": "ai_gateway",
                "subscribe": ["sys.lifecycle"],
                "produce": [],
            }
        ],
    }


_MINI_GRAPH = {
    "version": "v1",
    "streams": [
        _ctl_stream(),
        _stream("a.in", ["tick"]),
        _stream("a.out", ["tick"]),
    ],
    "bodies": [
        {"id": "f1", "type": "forwarder", "subscribe": ["a.in"], "produce": ["a.out"]},
        {"id": "sink", "type": "demo_sink", "subscribe": ["a.out"], "produce": []},
    ],
}


def _definition(def_id="demo.alpha"):
    """最小合法定义（graph＋targets 全字段；契约端口表非空）。"""
    return {
        "id": def_id,
        "role": "演示角色",
        "version": "1.0.0",
        "schemaVersion": "3.0.0",
        "contract": {
            "signature": {
                "inputs": [{"stream": "a.in", "kind": "tick"}],
                "outputs": [{"stream": "a.out", "kind": "tick"}],
            }
        },
        "modules": {key: "on" for key in (
            "subscribe", "produce", "timers", "children", "snapshot", "migration",
            "observe", "view", "ui", "persist", "control",
        )},
        "graph": _MINI_GRAPH,
        "targets": ["execution-plan"],
    }


def _generated_store(tmp_path):
    """真实 DefinitionStore：定义推进到 Generated（testDefinition 守卫面）。"""
    store = DefinitionStore(
        root=str(tmp_path / "definitions"),
        artifacts_dir=str(tmp_path / "artifacts"),
    )
    store.create_definition(_definition())
    store.validate_definition("demo.alpha")
    store.generate_artifacts("demo.alpha")
    return store


def _tree_bytes(root):
    """目录树字节指纹：逐文件相对路径→内容字节（零写对照实证）。"""
    root = Path(root)
    return {
        str(path.relative_to(root)).replace("\\", "/"): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


# ---- §1/§2 接线（真实装配） ----


def test_wiring_zero_produce_and_snapshot_exempt(make_graph):
    """【ai_gateway｜用例｜正｜R-F11-056】控制角色接线：零产出＋快照分片空投递。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    body = graph.body("ai_gateway")
    assert body.label == "AI 工具网关"
    assert body.dsl_type == "ai_gateway"
    assert body.dsl_role == "控制角色，白名单工具"
    assert body.subscribe == ["sys.lifecycle"]
    assert body.produce == []
    assert body.out_kinds == []
    assert body.state == {
        "received": 0,
        "tool_calls": 0,
        "proposals": 0,
        "last_tool": "",
        "last_at": 0.0,
    }
    # state.last_at 为墙钟浮点：快照分片空投递（M5 同机制，run.py 双保险）
    assert body.snapshot_parts({"received": 3}) == {}
    assert body.store is None
    assert graph.engine.subscription_table["sys.lifecycle"] == ["ai_gateway"]


def test_platform_singleton_config_negative():
    """【ai_gateway｜用例｜反｜R-F11-056】单例负例：非 ai_gateway id 编译拒绝。"""
    dsl = _dsl_ai_gateway()
    dsl["bodies"][0]["id"] = "ai_gw"
    with pytest.raises(ConfigError) as err:
        compile_graph(dsl)
    assert (
        "设计器六体是平台单例体（任务 5）：type=ai_gateway 必须 id=ai_gateway"
        in str(err.value)
    )


# ---- §5 白名单（十一工具闭包） ----


def test_ai_tools_whitelist_exact(make_graph):
    """【ai_gateway｜用例｜正｜R-F11-056】白名单十一工具逐名闭包＋枚举视图。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    body = graph.body("ai_gateway")
    # 十一名闭包（无第 12 工具；提案四件单列 AI_PROPOSAL_TOOLS）
    assert AI_TOOLS == (
        "readDefinition", "searchDefinitions", "proposeDefinition",
        "validateDefinition", "testDefinition", "generatePreview",
        "diffDefinitions", "explainProblem", "suggestFix",
        "createTestCase", "proposeMigration",
    )
    assert len(AI_TOOLS) == 11
    view = body.tools_view()
    assert view == {
        "count": 11,
        "tools": list(AI_TOOLS),
        "role": "控制角色，白名单工具",
    }


def test_unknown_tool_rejected_before_counting(make_graph):
    """【ai_gateway｜用例｜反｜R-F11-056】未知工具拒绝且计数零触碰。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    body = graph.body("ai_gateway")
    with pytest.raises(UnknownAiToolError) as err:
        body.call_tool("deployEverything", {"id": "demo.alpha"})
    # 拒绝信息带白名单全集提示（可用十一工具）
    assert "未知 AI 工具 'deployEverything'" in str(err.value)
    assert "无第 12 工具" in str(err.value)
    assert ", ".join(AI_TOOLS) in str(err.value)
    # 分发前拒绝：tool_calls/last_tool 零触碰
    assert body.state["tool_calls"] == 0
    assert body.state["last_tool"] == ""


# ---- §5 编译实例占位（五禁⑤）与免 store 工具 ----


def test_dsl_placeholder_store_required(make_graph):
    """【ai_gateway｜用例｜反｜R-F11-073】编译实例占位：store 工具拒绝，免 store 工具照常。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    body = graph.body("ai_gateway")
    # store 只读面（五禁⑤）：DSL 工厂实例无 store
    with pytest.raises(RuntimeError) as err:
        body.call_tool("readDefinition", {"id": "demo.alpha"})
    assert "AI 网关未装配定义库（DSL 工厂实例无 store" in str(err.value)
    assert "五禁⑤：工具面只经 store 只读 API" in str(err.value)
    # 免 store 工具照常：explainProblem/suggestFix 为规则元数据（确定性零推理）
    explained = body.call_tool("explainProblem", {"problemId": "DS-COMPILE-01"})
    assert explained["tool"] == "explainProblem"
    assert explained["ok"] is True
    assert explained["result"]["problemId"] == "DS-COMPILE-01"
    assert explained["result"]["source"] == "designer"
    assert explained["result"]["level"] == "error"
    suggested = body.call_tool("suggestFix", {"problemId": "DS-CYCLE-01"})
    assert suggested["result"]["suggestion"]  # fix→suggestion 键名换装
    assert "采纳仍须走 proposeDefinition" in suggested["result"]["note"]
    assert body.state["tool_calls"] == 2  # 拒绝不计，成功两次
    with pytest.raises(ValueError) as unknown:
        body.call_tool("explainProblem", {"problemId": "DS-NOPE-99"})
    assert "未知问题 id" in str(unknown.value)


# ---- §5 生命周期计数（排空链第六体） ----


def test_lifecycle_counting_zero_output(make_graph):
    """【ai_gateway｜用例｜正｜R-F11-056】排空链第六体：received 逐事件计数＋零产出。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    graph.submit("sys.lifecycle", "Cmd", "create_definition",
                 "demo.alpha", {"definition": {}}, ts=1.0)
    graph.submit("sys.lifecycle", "Evt", "test.result",
                 "demo.alpha", {"passed": True}, ts=1.5)
    graph.submit("sys.lifecycle", "Evt", "gate.result",
                 "demo.alpha", {"decision": "block"}, ts=2.0)
    graph.run(1)
    body = graph.body("ai_gateway")
    assert body.state["received"] == 3  # 逐事件计数（不筛选 kind）
    # 零产出：三注入恰三推入，无网关产出事件
    assert graph.pushed("sys.lifecycle") == 3
    assert graph.trace_events(kind="index.updated") == []
    assert graph.engine.subscription_table["sys.lifecycle"] == ["ai_gateway"]


# ---- §5 装配面（真库只读工具） ----


def test_read_and_search_zero_write(make_graph, tmp_path):
    """【ai_gateway｜用例｜正｜R-F11-073】装配面读检索：零写字节对照实证。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    store = _generated_store(tmp_path)
    body = graph.body("ai_gateway")
    body.store = store
    before = _tree_bytes(tmp_path)
    # readDefinition：记录全字段＝store.get 同源
    read = body.call_tool("readDefinition", {"id": "demo.alpha"})
    assert read["ok"] is True
    assert read["operator"] == "ai_gateway"
    assert read["result"] == store.get("demo.alpha")
    assert read["result"]["status"] == "Generated"
    # searchDefinitions：空 query 全量、子串过滤、无匹配零
    search_all = body.call_tool("searchDefinitions", {"query": ""})
    assert search_all["result"]["count"] == 1
    assert search_all["result"]["records"][0]["id"] == "demo.alpha"
    search_hit = body.call_tool("searchDefinitions", {"query": "demo"})
    assert search_hit["result"]["count"] == 1
    assert search_hit["result"]["records"][0]["id"] == "demo.alpha"
    search_miss = body.call_tool("searchDefinitions", {"query": "zzz"})
    assert search_miss["result"]["count"] == 0
    assert search_miss["result"]["records"] == []
    # 五禁③零写：目录树字节逐文件一致
    assert _tree_bytes(tmp_path) == before
    assert body.state["tool_calls"] == 4
    assert body.state["last_tool"] == "searchDefinitions"


def test_propose_definition_create(make_graph, tmp_path):
    """【ai_gateway｜用例｜合｜R-F11-056】create 提案：rationale 必填＋零写不落盘。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    store = _generated_store(tmp_path)
    body = graph.body("ai_gateway")
    body.store = store
    before = _tree_bytes(tmp_path)
    # 反：rationale 缺失拒绝
    with pytest.raises(ValueError) as err:
        body.call_tool("proposeDefinition", {
            "action": "create", "patch": _definition("demo.beta"),
        })
    assert "proposeDefinition 必须携带非空 rationale（理由，doc C §7.1:271）" in str(err.value)
    # 反：action 词汇表外拒绝
    with pytest.raises(ValueError) as bad_action:
        body.call_tool("proposeDefinition", {
            "action": "force", "patch": _definition("demo.beta"), "rationale": "x",
        })
    assert "proposeDefinition 的 action 必须为 create|update（doc C §7.1:271）" in str(bad_action.value)
    # 正：create 提案（全字段预检过——schemaErrors 空）
    proposal = body.call_tool("proposeDefinition", {
        "action": "create",
        "patch": _definition("demo.beta"),
        "rationale": "新增演示角色提案",
    })
    result = proposal["result"]
    assert result["action"] == "create"
    assert result["id"] == "demo.beta"
    assert result["rationale"] == "新增演示角色提案"
    assert result["conflict"] is False
    assert result["conflictNote"] == ""
    assert result["schemaErrors"] == []
    assert result["applied"] is False
    assert result["adopt"] is None  # create 无基线无采纳面（走 create 接口）
    assert result["baseRev"] is None
    assert result["merged"] == _definition("demo.beta")
    # 修改报告四项（doc C §7.2:293）：对空基线全字段 added＋生成预览
    assert sorted(result["report"]) == [
        "definitionDiff", "generationDiff", "risks", "testResults",
    ]
    assert result["report"]["risks"] == []
    assert result["report"]["generationDiff"][0]["target"] == "execution-plan"
    assert result["report"]["generationDiff"][0]["kind"] == "added"
    # 五禁②③：提案不落盘（store 不见 demo.beta）＋目录树零写
    with pytest.raises(DefinitionNotFound):
        store.get("demo.beta")
    assert _tree_bytes(tmp_path) == before
    assert body.state["proposals"] == 1
    assert body.state["tool_calls"] == 1


def test_propose_definition_update_adopt_patch(make_graph, tmp_path):
    """【ai_gateway｜用例｜合｜R-F11-056】update 提案：合并预览＋采纳=PATCH 人工面。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    store = _generated_store(tmp_path)
    body = graph.body("ai_gateway")
    body.store = store
    before = _tree_bytes(tmp_path)
    base = store.get("demo.alpha")
    proposal = body.call_tool("proposeDefinition", {
        "action": "update",
        "id": "demo.alpha",
        "patch": {"role": "网关提案角色"},
        "rationale": "角色改名提案",
    })
    result = proposal["result"]
    assert result["action"] == "update"
    assert result["id"] == "demo.alpha"
    assert result["baseStatus"] == "Generated"
    assert result["baseRev"] == base["rev"]
    assert result["baseVersion"] == "1.0.0"
    assert result["merged"]["role"] == "网关提案角色"
    assert result["merged"]["id"] == "demo.alpha"  # 其余字段全量承接
    assert result["merged"]["targets"] == ["execution-plan"]
    assert result["applied"] is False
    # 采纳面：PATCH 既有唯一写路径（五禁④——无发布/合并工具，人工经 API）
    adopt = result["adopt"]
    assert adopt["method"] == "PATCH"
    assert adopt["api"] == "/api/definitions/demo.alpha"
    assert adopt["body"] == {
        "patch": {"role": "网关提案角色"},
        "expectedVersion": base["rev"],
        "operator": "ai_gateway",
    }
    # 零写：库记录原样（role 未被提案改写）
    assert store.get("demo.alpha")["definition"]["role"] == "演示角色"
    assert _tree_bytes(tmp_path) == before


def test_generate_preview_zero_write(make_graph, tmp_path):
    """【ai_gateway｜用例｜正｜R-F11-073】generatePreview 纯算预览：sha256 同源零落盘。"""
    graph = make_graph(dsl=_dsl_ai_gateway())
    store = _generated_store(tmp_path)
    body = graph.body("ai_gateway")
    body.store = store
    before = _tree_bytes(tmp_path)
    preview = body.call_tool("generatePreview", {"id": "demo.alpha"})
    result = preview["result"]
    assert result["id"] == "demo.alpha"
    assert result["status"] == "Generated"
    assert result["preview"] is True
    assert result["written"] is False
    assert "零写——五禁②" in result["note"]
    # 摘要与 generate 落盘产物同源（sha256 纯函数确定性）
    locked = store.get("demo.alpha")["artifacts"]["targets"]["execution-plan"]
    assert result["targets"][0]["sha256"] == locked["sha256"]
    assert result["targets"][0] == {
        "target": "execution-plan",
        "sha256": locked["sha256"],
        "hash": locked["hash"],
        "bytes": locked["bytes"],
    }
    # 反：未知生成目标 400
    with pytest.raises(ValueError) as err:
        body.call_tool("generatePreview", {"id": "demo.alpha", "targets": ["no-such"]})
    assert "未知生成目标 no-such" in str(err.value)
    # 零落盘：生成物目录树字节一致（五禁②——不调 write_artifact_tree）
    assert _tree_bytes(tmp_path) == before


def test_test_definition_suites_guard_and_readonly(make_graph, tmp_path):
    """【ai_gateway｜用例｜合｜R-F11-056】testDefinition：suites 守卫＋只读真跑零写。"""
    from config.testing import TEST_SUITES

    graph = make_graph(dsl=_dsl_ai_gateway())
    store = _generated_store(tmp_path)
    body = graph.body("ai_gateway")
    body.store = store
    before = _tree_bytes(tmp_path)
    # 反：suites 非列表拒绝
    with pytest.raises(ValueError) as err:
        body.call_tool("testDefinition", {"id": "demo.alpha", "suites": "contract"})
    assert "suites 必须是套件名列表（doc C §5.1 八层表子集）" in str(err.value)
    # 正：只读真跑（Generated 守卫过；七套件全绿）
    tested = body.call_tool("testDefinition", {"id": "demo.alpha"})
    results = tested["result"]
    assert results["passed"] is True
    assert list(results["suitesRun"]) == list(TEST_SUITES)
    assert results["counts"] == {"passed": len(TEST_SUITES), "failed": 0}
    # 零写：record 不推进、testResults 不回写（两段式第一段只读）
    record = store.get("demo.alpha")
    assert record["status"] == "Generated"
    assert record["testResults"] is None
    assert _tree_bytes(tmp_path) == before


def test_propose_migration_shape(make_graph, tmp_path):
    """【ai_gateway｜用例｜合｜R-F11-056】proposeMigration：from/to 必填＋步词汇表草案。"""
    from config.migration import MIGRATION_MAX_STEPS, STEP_OPS

    graph = make_graph(dsl=_dsl_ai_gateway())
    store = _generated_store(tmp_path)
    body = graph.body("ai_gateway")
    body.store = store
    before = _tree_bytes(tmp_path)
    # 反：缺 from/to 版本拒绝
    with pytest.raises(ValueError) as err:
        body.call_tool("proposeMigration", {"id": "demo.alpha"})
    assert "proposeMigration 必须携带 from/to 版本（doc C §7.1:277）" in str(err.value)
    # 正：迁移提案（不存在→草案；写入走既有 write_migration 生命周期通道）
    proposal = body.call_tool("proposeMigration", {
        "id": "demo.alpha", "from": "1.0.0", "to": "2.0.0",
    })
    result = proposal["result"]
    assert result == {
        "id": "demo.alpha",
        "from": "1.0.0",
        "to": "2.0.0",
        "exists": False,
        "existing": [],
        "stepOps": list(STEP_OPS),
        "maxSteps": int(MIGRATION_MAX_STEPS),
        "draft": [],
        "applied": False,
        "note": (
            "迁移步骤须人工起草（步词汇表 stepOps；写入走既有 "
            "write_migration 生命周期通道）"
        ),
    }
    assert _tree_bytes(tmp_path) == before  # 零写：migrations/ 不落盘


# ---- §5 复跑等价 ----


def test_double_drive_determinism(make_graph, tmp_path):
    """【ai_gateway｜用例｜合｜R-F11-056】固定输入双驱动：提案载荷与计数一致（剥墙钟）。"""
    states = []
    payloads = []
    for drive in range(2):
        graph = make_graph(dsl=_dsl_ai_gateway())
        store = _generated_store(tmp_path / ("drive%d" % drive))
        body = graph.body("ai_gateway")
        body.store = store
        proposal = body.call_tool("proposeDefinition", {
            "action": "create",
            "patch": _definition("demo.beta"),
            "rationale": "双驱动提案",
        })
        payloads.append(proposal)
        state = dict(body.state)
        state.pop("last_at")  # 墙钟面剥除（快照分片已空投递）
        states.append(state)
    assert states[0] == states[1]
    assert payloads[0] == payloads[1]
