# -*- coding: utf-8 -*-
"""任务 12.7（P4'/R3-B3.3）：平台九体统一验收——五断言。

绑定文本（.trae/specs/close-audit-gaps-v3-6/tasks.md:130；spec.md:122 五断言）：
  ① 十类注册：九体类＋ReplayBody 全部在 config/graph.py TYPE_FACTORIES 注册
     （DSL 可编译）；
  ② 平台 DSL 编译后 /api/graph 含九 id
     （registry/validator/gate/audit/tester/generator/definition_browser/
      ai_gateway/problem_view；replay 另注册）；
  ③a 九体 DSL role 字面值与 doc C §9:340-348 括号内原文逐字一致
     （只比角色文本）；
  ③b 各体 subscribe/produce 与 spec §3 九体表自洽；
  ④ 六项骨架齐全（复用 tests/test_skeleton_fn.py 断言函数）；
  ⑤ 端到端链 DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser
     （state 计数断言）。

口径与诚实披露（测试内逐条落实）：
  - doc C §9:340-348 九行在运行时逐字解析（本模块不硬编码九体角色字面值，
    逐字比对装配体与编译产物两处 dsl_role）；replay 为数据管线体
    （spec.md:120，非 doc C §9 九体表行），role 字面值「数据管线体」按
    spec 另行断言；
  - ③b 断言装配体（run.py _mount 挂载、引擎运行的真实实例）的流面；
    spec §3 的 GateRequestEvent/GateResultEvent/AuditRecordEvent 等事件名
    在本装配内载体为 sys.lifecycle 单一通道——流面（流名清单）一致即自洽，
    事件 kind 面由 ⑤ 端到端与 tests.test_ai_gateway 覆盖；
  - ④ 对编译产物断言（六项骨架是 DSL 编译产物属性；装配体不经
    ensure_skeleton）；
  - ② /api/graph 的 bodies 列表来自装配体表（run.py graph()），九 id＋
    replay 为成员断言（不锁总数——107 为装配现状非契约）；
  - 辅助项（checklist 12.7「grep -rln "class RegistryBody" bodies/」→ ≥1）
    以 glob+read 实现：九体类声明逐一在 bodies/ 命中（grep 为辅助口径，
    非绑定断言；等价性在报告披露）。
"""

from __future__ import annotations

import glob
import os
import re
import unittest

import run
from config.designer import TYPE_META
from config.graph import (
    DESIGNER_KINDS,
    LIFECYCLE_KINDS,
    TYPE_FACTORIES,
    compile_graph,
)
from tests.test_lifecycle import LifecycleCase
from tests.test_skeleton_fn import _assert_six_items

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC_C_PATH = os.path.join(ROOT, "docs", "deepseek_txt_20261123_8c4c78.txt")

# ② 九 id（spec.md:108-116 九体表顺序）＋ replay 另册。
NINE_IDS = (
    "registry",
    "validator",
    "gate",
    "audit",
    "tester",
    "generator",
    "definition_browser",
    "ai_gateway",
    "problem_view",
)
# ① 十类注册＝九体类＋ReplayBody。
TEN_TYPES = NINE_IDS + ("replay",)
# doc C §9:340-348 行内类名 → 平台体 id（只比角色文本，不比组件名——
# 「问题面板 ProblemViewBody」等中文名不参与比对）。
CLASS_TO_ID = {
    "RegistryBody": "registry",
    "ValidatorBody": "validator",
    "TesterBody": "tester",
    "GeneratorBody": "generator",
    "GateBody": "gate",
    "AuditBody": "audit",
    "ProblemViewBody": "problem_view",
    "DefinitionBrowserBody": "definition_browser",
    "AiGatewayBody": "ai_gateway",
}
# ③b spec §3 九体表 → 装配体流面（subscribe/produce 流名清单）。
# generator 订阅 ctl 产出 sys.artifacts（GENERATOR_CONTROL_STREAM/
# GENERATOR_STREAM，bodies/generator.py:23-24）；replay 订阅 sys.metrics
# （bodies/replay.py:23）；validator/problem_view 走 sys.designer.bus
# （DESIGNER_BUS_STREAM，bodies/designer.py:634/:903）。
SUB_PRODUCE = {
    "registry": (["sys.lifecycle"], ["sys.lifecycle"]),
    "validator": (["sys.designer.bus"], ["sys.designer.bus"]),
    "gate": (["sys.lifecycle"], ["sys.lifecycle"]),
    "audit": (["sys.lifecycle"], ["sys.lifecycle"]),
    "tester": (["sys.lifecycle"], ["sys.lifecycle"]),
    "generator": (["ctl"], ["sys.artifacts"]),
    "definition_browser": (["sys.lifecycle"], ["sys.lifecycle"]),
    "ai_gateway": (["sys.lifecycle"], []),
    "problem_view": (["sys.designer.bus"], []),
    "replay": (["sys.metrics"], []),
}


def _doc_c_role_pairs():
    """doc C §9:340-348 九行逐字解析：体 id → 括号内角色原文。

    行形如「  注册表          RegistryBody（注册角色）」；正则提取类名与
    全角括号内文本（[^（）]* 不跨括号）。缺行/坏行由调用方 len==9 兜底。
    """
    with open(DOC_C_PATH, "r", encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    pairs = {}
    for line in lines[339:348]:  # 0 基行号 339-347 == §9:340-348
        match = re.search(r"(\w+Body)（([^（）]*)）", line)
        if not match:
            continue
        class_name = match.group(1)
        if class_name in CLASS_TO_ID:
            pairs[CLASS_TO_ID[class_name]] = match.group(2)
    return pairs


def _platform_compile_dsl():
    """① 编译用平台 DSL：十体节点（十类注册→DSL 可编译的最小图）。

    流六元组齐全（assert_types T1）；体节点流面与 ③b 表逐字一致。
    sys.lifecycle schema=LIFECYCLE_KINDS（含 definition.changed/
    gate.result/audit.record/test.result/index.updated 全部产出 kind）；
    sys.designer.bus schema=DESIGNER_KINDS（含 problem.report）；
    sys.artifacts schema=生成器产出双 kind；ctl schema=生成器消费 kind；
    sys.metrics schema=Mtr（装配同形；replay 订阅）。
    """
    streams = [
        {
            "name": "sys.lifecycle",
            "schema": sorted(LIFECYCLE_KINDS),
            "semantics": "Snapshot",
            "order": "FIFO",
            "buffer": "Bounded",
            "capacity": 512,
        },
        {
            "name": "sys.designer.bus",
            "schema": sorted(DESIGNER_KINDS),
            "semantics": "Snapshot",
            "order": "FIFO",
            "buffer": "Bounded",
            "capacity": 512,
        },
        {
            "name": "sys.artifacts",
            "schema": ["artifact.generated", "artifact.error"],
            "semantics": "Snapshot",
            "order": "FIFO",
            "buffer": "Bounded",
            "capacity": 256,
        },
        {
            "name": "ctl",
            "schema": ["generate.request", "definition.changed"],
            "semantics": "Snapshot",
            "order": "FIFO",
            "buffer": "Bounded",
            "capacity": 256,
        },
        {
            "name": "sys.metrics",
            "schema": ["Mtr"],
            "semantics": "Snapshot",
            "order": "FIFO",
            "buffer": "Latest",
            "capacity": 64,
        },
    ]
    bodies = []
    for type_name in TEN_TYPES:
        subscribe, produce = SUB_PRODUCE[type_name]
        bodies.append({
            "id": type_name,
            "type": type_name,
            "subscribe": list(subscribe),
            "produce": list(produce),
        })
    return {
        "version": "v1",
        "name": "平台九体编译验证",
        "streams": streams,
        "bodies": bodies,
    }


class PlatformBodiesCase(LifecycleCase):
    """12.7 公共夹具：装配 System＋装配体/编译产物两套访问器。"""

    def mounted_bodies(self):
        """装配体（run.py _mount 挂载，引擎运行的实例）id → Body。"""
        system = self.system
        designer = {body.id: body for body in system._designer_bodies}
        return {
            "registry": system.registry_body,
            "validator": designer["validator"],
            "gate": system.gate_body,
            "audit": system.audit_body,
            "tester": system.tester_body,
            "generator": system.generator_body,
            "definition_browser": system.definition_browser_body,
            "ai_gateway": system.ai_gateway_body,
            "problem_view": designer["problem_view"],
            "replay": system.replay_body,
        }

    def compiled_bodies(self):
        """平台 DSL 编译产物 id → Body（compile_graph 十体）。"""
        compiled = compile_graph(_platform_compile_dsl())
        return {body.id: body for body in compiled.bodies}


class TenTypeRegistrationTests(PlatformBodiesCase):
    """① 十类注册：TYPE_FACTORIES/TYPE_META 在册＋平台 DSL 可编译。"""

    def test_ten_types_registered(self):
        for type_name in TEN_TYPES:
            self.assertIn(type_name, TYPE_FACTORIES, "TYPE_FACTORIES 缺 %s" % type_name)
            self.assertTrue(callable(TYPE_FACTORIES[type_name]))
            self.assertIn(type_name, TYPE_META, "TYPE_META 缺 %s" % type_name)

    def test_platform_dsl_with_ten_bodies_compiles(self):
        compiled = compile_graph(_platform_compile_dsl())
        ids = [body.id for body in compiled.bodies]
        self.assertEqual(sorted(TEN_TYPES), sorted(ids))
        for body in compiled.bodies:
            self.assertEqual(body.id, body.dsl_type)

    def test_aux_class_declarations_in_bodies(self):
        """辅助项（checklist 12.7：grep -rln "class RegistryBody" bodies/ ≥1）。

        以 glob+read 实现（等价 grep；本会话工具口径——报告披露）：
        九体类声明逐一在 bodies/ 命中；RegistryBody 明确点名 registry.py。
        """
        sources = {}
        for path in sorted(glob.glob(os.path.join(ROOT, "bodies", "*.py"))):
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
            for class_name in CLASS_TO_ID:
                if "class %s(" % class_name in text or "class %s:" % class_name in text:
                    sources.setdefault(class_name, []).append(
                        os.path.basename(path)
                    )
        for class_name in CLASS_TO_ID:
            self.assertTrue(
                sources.get(class_name),
                "bodies/ 缺少类声明 class %s" % class_name,
            )
        self.assertIn("registry.py", sources["RegistryBody"])


class ApiGraphNineIdsTests(PlatformBodiesCase):
    """② /api/graph 含九 id（replay 另注册；同一引擎运行）。"""

    def test_api_graph_contains_nine_ids_and_replay(self):
        graph = self.system.graph()
        self.assertIn("bodies", graph)
        ids = [body.get("id") for body in graph["bodies"]]
        for body_id in NINE_IDS:
            self.assertIn(body_id, ids, "/api/graph 缺九体 id %s" % body_id)
        self.assertIn("replay", ids, "/api/graph 缺 replay（另册注册）")


class RoleLiteralTests(PlatformBodiesCase):
    """③a DSL role 字面值（doc C §9:340-348 括号内原文逐字）＋replay 另册。"""

    def test_nine_role_literals_match_doc_c_verbatim(self):
        pairs = _doc_c_role_pairs()
        self.assertEqual(9, len(pairs), "doc C §9:340-348 应解析出九行")
        mounted = self.mounted_bodies()
        compiled = self.compiled_bodies()
        for body_id, role_text in pairs.items():
            self.assertEqual(
                role_text,
                mounted[body_id].dsl_role,
                "装配体 %s role 与 doc C 逐字不符" % body_id,
            )
            self.assertEqual(
                role_text,
                compiled[body_id].dsl_role,
                "编译产物 %s role 与 doc C 逐字不符" % body_id,
            )

    def test_replay_role_literal_spec_wording(self):
        """replay 非 doc C §9 表行（spec.md:120 数据管线体，另册注册）。"""
        mounted = self.mounted_bodies()
        compiled = self.compiled_bodies()
        self.assertEqual("数据管线体", mounted["replay"].dsl_role)
        self.assertEqual("数据管线体", compiled["replay"].dsl_role)


class SubscribeProduceTests(PlatformBodiesCase):
    """③b 各体 subscribe/produce 与 spec §3 九体表自洽（装配体流面）。"""

    def test_subscribe_produce_match_spec_table(self):
        mounted = self.mounted_bodies()
        for body_id, (subscribe, produce) in SUB_PRODUCE.items():
            body = mounted[body_id]
            self.assertEqual(
                subscribe,
                list(body.subscribe),
                "%s subscribe 与 spec §3 表不符" % body_id,
            )
            self.assertEqual(
                produce,
                list(body.produce),
                "%s produce 与 spec §3 表不符" % body_id,
            )


class SixItemSkeletonTests(PlatformBodiesCase):
    """④ 六项骨架齐全（复用 tests/test_skeleton_fn.py 断言函数；编译产物）。"""

    def test_compiled_bodies_have_six_item_skeleton(self):
        compiled = self.compiled_bodies()
        for type_name in TEN_TYPES:
            _assert_six_items(self, compiled[type_name])


class EndToEndChainTests(PlatformBodiesCase):
    """⑤ DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser。

    链（create_definition 一次请求，_drain_lifecycle 排空）：
      ① create_definition → registry（mutations+1）→ definition.changed；
      ② definition.changed → definition_browser（received/indexed+1，
        镜像入索引）→ index.updated；
      ③ audit 全程留痕（create_definition/definition.changed/index.updated
        三 kind 均入 audit.jsonl 与 state.count）；
      ④ ai_gateway 排空链第六体收讫计数增加（事件全集计数，不锁精确值）。
    """

    def test_create_definition_chain_state_counts(self):
        system = self.system
        registry = system.registry_body
        browser = system.definition_browser_body
        audit = system.audit_body
        gateway = system.ai_gateway_body
        before = {
            "mutations": registry.state["mutations"],
            "browser_received": browser.state["received"],
            "browser_indexed": browser.state["indexed"],
            "audit_count": audit.state["count"],
            "gateway_received": gateway.state["received"],
        }
        status, body = self.create()
        self.assertEqual(200, status, body)

        # ① Registry：唯一写者承接 create_definition（mutations+1）。
        self.assertEqual(
            before["mutations"] + 1,
            registry.state["mutations"],
            "registry.mutations 应 +1（定义库唯一写者）",
        )
        # ② IndexUpdated→DefinitionBrowser：镜像入索引＋index.updated 产出。
        self.assertEqual(
            before["browser_received"] + 1,
            browser.state["received"],
            "browser.received 应 +1（承接 definition.changed）",
        )
        self.assertEqual(
            before["browser_indexed"] + 1,
            browser.state["indexed"],
            "browser.indexed 应 +1（镜像更新＝index.updated 产出数）",
        )
        self.assertIn("strategies.alpha", browser.state["index"])
        self.assertEqual(
            "create_definition",
            browser.state["last"]["change"],
            "browser.last 应为本次变更摘要",
        )
        view = browser.index_view()
        self.assertEqual(1, view["count"])
        self.assertEqual("strategies.alpha", view["records"][0]["id"])

        # ③ 审计留痕：链上三类事件均入账（audit.jsonl＋state.count）。
        self.assertGreaterEqual(
            audit.state["count"],
            before["audit_count"] + 3,
            "audit.count 应至少 +3（请求/定义变更/索引更新）",
        )
        kinds = self.audit_kinds()
        for kind in ("create_definition", "definition.changed", "index.updated"):
            self.assertIn(kind, kinds, "audit.jsonl 缺链事件 %s" % kind)

        # ④ AI 工具网关（排空链第六体）：收讫计数增加（事件全集计数口径）。
        self.assertGreater(
            gateway.state["received"],
            before["gateway_received"],
            "ai_gateway.received 应增加（排空链收讫）",
        )


if __name__ == "__main__":
    unittest.main()
