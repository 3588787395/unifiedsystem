# -*- coding: utf-8 -*-
"""任务 12（P1-12 AI 网关）：十一工具白名单＋五禁负向＋修改报告四项＋九机制
（tasks.md 12.1/12.2；checklist.md:81-82）。

12.1（doc C §7.1:267-278 白名单逐字枚举；§7.1:281-285 五禁负向边界）：
- 白名单十一工具：AI_TOOLS 与 doc C §7.1 逐字一致（doc 源文本直接解析）；
  GET /api/ai/tools count 恒 11＋调用计数只读投影；
- 五禁负向：①无第 12 工具（UnknownAiToolError / HTTP 404）；②不写生成物
  （全工具扫描前后 artifacts/ 与 definitions/ 字节集不变）；③不改快照库
  （提案 applied 恒 False 不落盘；记录 rev/status 不动）；④不绕校验发布
  （白名单无发布/推进工具；采纳后状态仍 Draft；发布仍须六态门禁 409）；
  ⑤不碰引擎与注册表内部——仅经 API 面（网关源 store 方法集 ⊆ 只读 API；
  run.py System.ai_tool 仅委托 call_tool）。

12.2（doc C §7.2:293 修改报告四项；§7.3:301-309 九机制全数——读法 C：
  「五」为计数笔误）：
- 修改报告四项：definitionDiff / generationDiff / testResults / risks；
- ①只能操作定义（提案零写）；②白名单工具（工具面结构化，无自由文本）；
  ③乐观锁（baseRev＋过期 expectedVersion 采纳 409）；④patch 而非整文件
  替换（顶层键覆盖合并；adopt.body 携带 patch 非全量）；⑤自动生成 diff
  （字段级自动比对——非 AI 自述）；⑥自动测试门禁（testDefinition 只读
  零写＋状态守卫 Generated/Tested）；⑦风险标记（diff_breaking 三类
  stream_contract/state_schema/timers）；⑧回滚基于定义版本
  （versions/<rev>-<version>.json 逐版全量存档，回滚＝切回上一版定义
  重新生成）；⑨审计记录（采纳 PATCH operator=ai_gateway → audit.jsonl
  谁/何时/改了什么）。

诚实披露（与任务报告一致）：本系统无 LLM——「AI」为确定性结构化工具面
（doc C §7.1 白名单十一工具；面板为模板/表单驱动）；§7.2 步 3 临时分支为
内存提案预览（applied False 不落盘），步 4 校验链由 schemaErrors＋报告四项
承载，采纳即人工 PATCH（步 6-7 合并/回滚走既有生命周期）。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unittest

import run
from bodies.ai_gateway import AI_TOOLS, UnknownAiToolError
from config.definition_store import DefinitionNotFound, TransitionError
from tests.test_lifecycle import LifecycleCase, make_definition

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def _doc_c_ai_tools():
    """doc C §7.1:267-278 工具清单源文本解析（白名单逐字枚举的权威源）。"""
    lines = _read(os.path.join(
        "docs", "deepseek_txt_20261123_8c4c78.txt")).splitlines()
    names = []
    for line in lines[266:278]:  # 0 基 :267-278
        match = re.match(r"\s*-\s+(\w+)\(", line)
        if match:
            names.append(match.group(1))
    return tuple(names)


class _StubHandler:
    """只提供 _api 所需面的桩（同 tests/test_definitions_api.py 口径）。"""

    _definitions_api = run.WorkbenchHandler._definitions_api

    def __init__(self, system, payload=None):
        self.system = system
        self._payload = payload if payload is not None else {}
        self.responses = []

    def _read_json(self):
        return dict(self._payload)

    def _json(self, status, data):
        self.responses.append((status, data))


def _tree_digest(root):
    """目录字节集指纹（relpath+sha256 排序串）——写否定的前后对照基础。"""
    rows = []
    for base, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace("\\", "/")
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            rows.append(rel + ":" + digest)
    return sorted(rows)


def _copy(value):
    return json.loads(json.dumps(value))


class AiGatewayCase(LifecycleCase):
    """公共脚手架：临时目录 System ＋ 工具直调/HTTP 调＋REST 采纳。"""

    def ai(self, name, payload=None, operator="ai_gateway"):
        return self.system.ai_tool(name, payload, operator=operator)["result"]

    def ai_http(self, name, payload=None, operator="ai_gateway"):
        return self.system.ai_tool_http(name, payload, operator=operator)

    def api(self, method, path, payload=None):
        stub = _StubHandler(self.system, payload)
        run.WorkbenchHandler._api(stub, method, path)
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def adopt(self, proposal):
        """人采纳提案：面板同款 PATCH /api/definitions/{id}（operator 随体）。"""
        return self.api(
            "PATCH", "/api/definitions/%s" % proposal["id"],
            dict(proposal["adopt"]["body"]))


def sweep_all_tools(case):
    """十一工具全扫描（12.1 五禁②③ 前后对照；全部真实回执）。"""
    def_id = "strategies.alpha"
    return {
        "readDefinition": case.ai("readDefinition", {"id": def_id}),
        "searchDefinitions": case.ai("searchDefinitions", {"query": "alpha"}),
        "proposeDefinition": case.ai("proposeDefinition", {
            "action": "update", "id": def_id,
            "patch": {"name": "beta"}, "rationale": "全工具扫描"}),
        "validateDefinition": case.ai("validateDefinition", {"id": def_id}),
        "testDefinition": case.ai("testDefinition", {"id": def_id}),
        "generatePreview": case.ai("generatePreview", {"id": def_id}),
        "diffDefinitions": case.ai("diffDefinitions", {"a": def_id, "b": def_id}),
        "explainProblem": case.ai("explainProblem", {"problemId": "DS-COMPILE-01"}),
        "suggestFix": case.ai("suggestFix", {"problemId": "DS-CYCLE-01"}),
        "createTestCase": case.ai("createTestCase", {
            "id": def_id,
            "case": {"name": "case1", "input": {}, "expected": {}}}),
        "proposeMigration": case.ai("proposeMigration", {
            "id": def_id, "from": "1.0.0", "to": "2.0.0"}),
    }


class WhitelistEnumerationTests(AiGatewayCase):
    """12.1 白名单十一工具枚举（doc C §7.1:267-278 逐字）。"""

    def test_whitelist_matches_doc_c_verbatim(self):
        self.assertEqual(11, len(AI_TOOLS), "白名单恰十一工具")
        self.assertEqual(_doc_c_ai_tools(), tuple(AI_TOOLS),
                         "AI_TOOLS 与 doc C §7.1:267-278 逐字一致（含序）")

    def test_tools_view_shape_and_http_route(self):
        status, body = self.api("GET", "/api/ai/tools")
        self.assertEqual(200, status)
        self.assertEqual(11, body["count"])
        self.assertEqual(list(AI_TOOLS), body["tools"])
        self.assertEqual("控制角色，白名单工具", body["role"])
        self.assertEqual(
            {"tool_calls", "proposals", "last_tool"}, set(body["calls"]))
        self.assertEqual(0, body["calls"]["tool_calls"])

    def test_call_counters_accounting(self):
        # 域错（不存在）不计调用——拒绝即未调用
        with self.assertRaises(DefinitionNotFound):
            self.ai("readDefinition", {"id": "missing.nowhere"})
        self.assertEqual(0, self.system.ai_gateway_view()["calls"]["tool_calls"])
        self.create()
        self.ai("readDefinition", {"id": "strategies.alpha"})
        view = self.system.ai_gateway_view()
        self.assertEqual(1, view["calls"]["tool_calls"])
        self.assertEqual(0, view["calls"]["proposals"])
        self.assertEqual("readDefinition", view["calls"]["last_tool"])
        self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "改名为 beta"})
        view = self.system.ai_gateway_view()
        self.assertEqual(2, view["calls"]["tool_calls"])
        self.assertEqual(1, view["calls"]["proposals"])
        self.assertEqual("proposeDefinition", view["calls"]["last_tool"])

    def test_http_tool_call_roundtrip(self):
        self.create()
        status, body = self.api(
            "POST", "/api/ai/tools/readDefinition",
            {"payload": {"id": "strategies.alpha"}, "operator": "ai_gateway"})
        self.assertEqual(200, status)
        self.assertTrue(body["ok"])
        self.assertEqual("readDefinition", body["tool"])
        self.assertEqual("ai_gateway", body["operator"])
        self.assertEqual("strategies.alpha", body["result"]["id"])


class FiveProhibitionsTests(AiGatewayCase):
    """12.1 五禁负向边界（doc C §7.1:281-285）。

    ①无第 12 工具；②不写生成物；③不改快照库；④不绕校验发布；
    ⑤不碰引擎与注册表内部——仅经 API 面。
    """

    def test_ban1_no_twelfth_tool(self):
        for name in ("deployDefinition", "publishDefinition", "deleteDefinition",
                     "editArtifact", "writeSnapshot", "patchEngine", ""):
            with self.assertRaises(UnknownAiToolError):
                self.system.ai_tool(name, {})
        status, body = self.ai_http("deployDefinition", {})
        self.assertEqual(404, status)
        self.assertFalse(body["ok"])
        self.assertEqual("not_found", body["error_kind"])
        # 白名单外名字不进调用计数（拒绝即未调用）
        self.assertEqual(0, self.system.ai_gateway_view()["calls"]["tool_calls"])

    def test_ban2_and_ban3_tools_write_nothing(self):
        """②不写生成物＋③不改快照库：全工具扫描前后目录字节集不变。"""
        self.run_pipeline(upto="test")  # Tested（含 testResults/产物/版本层）
        before_defs = _tree_digest(self.definitions_root)
        before_artifacts = _tree_digest(self.artifacts_dir)
        record_before = _copy(self.record())
        results = sweep_all_tools(self)
        # ③提案类回执 applied 恒 False（快照库/定义库零改）
        self.assertFalse(results["proposeDefinition"]["applied"])
        self.assertFalse(results["createTestCase"]["applied"])
        self.assertFalse(results["proposeMigration"]["applied"])
        self.assertEqual(before_defs, _tree_digest(self.definitions_root),
                         "全工具扫描后 definitions/ 字节集不变（五禁③）")
        self.assertEqual(before_artifacts, _tree_digest(self.artifacts_dir),
                         "全工具扫描后 artifacts/ 字节集不变（五禁②）")
        self.assertEqual(record_before, _copy(self.record()),
                         "记录全字段不变（rev/status/testResults 均不动）")

    def test_ban4_no_bypass_publish(self):
        """④不绕校验发布：白名单无发布/推进工具；采纳后仍 Draft；发布走门禁。"""
        lowered = {name.lower() for name in AI_TOOLS}
        for word in ("publish", "release", "approve"):
            self.assertFalse(
                any(word in name for name in lowered),
                "白名单不得含发布/状态推进工具：%r" % word)
        status, _body = self.ai_http("publishDefinition", {"id": "strategies.alpha"})
        self.assertEqual(404, status)
        # 采纳（人经 PATCH）后状态仍 Draft——六态不因 AI 而动
        self.create()
        proposal = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "改名"})
        status, body = self.adopt(proposal)
        self.assertEqual(200, status, body)
        self.assertEqual("beta", self.record()["definition"]["name"])
        self.assertEqual("Draft", self.record()["status"])
        # 发布仍须走六态门禁：Draft 直发 409（状态守卫——AI 采纳≠发布）
        status, body = self.call("publish", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        self.assertFalse(body.get("ok"))

    def test_ban5_gateway_touches_no_internals(self):
        """⑤不碰引擎与注册表内部——仅经 API 面（源扫描＋委托面核对）。"""
        source = _read(os.path.join("bodies", "ai_gateway.py"))
        used = set(re.findall(r"store\.(\w+)\(", source))
        self.assertLessEqual(
            used, {"get", "read_index", "run_test_suites", "has_migration",
                   "migration_names"},
            "网关 store 方法集必须 ⊆ 只读 API（五禁⑤）")
        for forbidden in ("write_artifact_tree(", "os.makedirs",
                          "apply_test_results(", "update_definition(",
                          "create_definition(", "write_migration(",
                          "snapshot(", "audit_path"):
            self.assertNotIn(forbidden, source)
        run_source = _read("run.py")
        segment = run_source.split("def ai_tool(")[1].split("def _drain_lifecycle")[0]
        self.assertIn("call_tool(", segment, "System.ai_tool 仅委托工具面")
        self.assertNotIn("store.", segment, "System 层不经网关触库")
        self.assertNotIn("engine.", segment)


class ModificationReportTests(AiGatewayCase):
    """12.2 修改报告四项（doc C §7.2:293）＋九机制（§7.3:301-309）。"""

    def test_report_four_items_shape(self):
        """修改报告四项：definitionDiff/generationDiff/testResults/risks。"""
        self.run_pipeline(upto="test")
        proposal = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "改名为 beta"})
        report = proposal["report"]
        self.assertEqual(
            {"definitionDiff", "generationDiff", "testResults", "risks"},
            set(report), "修改报告恰四项（doc C §7.2:293）")
        # ①只能操作定义：提案零写
        self.assertFalse(proposal["applied"])
        # ③乐观锁：baseRev 锚定提案时点
        self.assertEqual(self.rev(), proposal["baseRev"])
        # ⑤自动生成 diff：字段级自动比对（非 AI 自述）
        self.assertEqual(
            [{"field": "name", "kind": "changed",
              "base": "alpha", "head": "beta"}],
            report["definitionDiff"])
        # 测试结果：基线记录（提案不重跑——§7.3⑥ 门禁独立）
        self.assertTrue(report["testResults"]["passed"])
        # 风险标记：非破坏改名 → 空（§7.3⑦ 空即无高亮）
        self.assertEqual([], report["risks"])
        # 生成 diff：携带 graph 的定义逐目标哈希比对（§7.2:293 第二项）
        self.assertTrue(report["generationDiff"])
        self.assertTrue(proposal["rationale"])

    def test_mech3_optimistic_lock_conflict(self):
        """③乐观锁：AI 基于版本修改，冲突即失败（409）。"""
        self.create()
        proposal = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "改名"})
        adopt = proposal["adopt"]
        self.assertEqual("PATCH", adopt["method"])
        self.assertEqual("/api/definitions/strategies.alpha", adopt["api"])
        # 他人先改（rev 前移）→ AI 的 baseRev 过期 → 采纳 409 冲突
        status, _body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"name": "gamma"}, "expectedVersion": proposal["baseRev"],
             "operator": "bob"})
        self.assertEqual(200, status)
        status, body = self.adopt(proposal)
        self.assertEqual(409, status, body)
        self.assertEqual("conflict", body["error_kind"])
        self.assertIn("已被并发修改", body["error"])
        # 重跑提案取新 baseRev → 采纳成功（rev+1）
        fresh = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "重取 baseRev 再采纳"})
        status, body = self.adopt(fresh)
        self.assertEqual(200, status, body)
        self.assertEqual("beta", self.record()["definition"]["name"])
        self.assertEqual(proposal["baseRev"] + 2, self.rev())

    def test_mech4_patch_not_whole_file(self):
        """④patch 而非整文件替换：顶层键覆盖合并；adopt 携带 patch 非全量。"""
        self.create()
        base = _copy(self.record()["definition"])
        proposal = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "只改 name"})
        merged = proposal["merged"]
        self.assertEqual("beta", merged["name"])
        self.assertEqual(base["graph"], merged["graph"], "未 patch 的键原样保留")
        self.assertEqual(base["version"], merged["version"])
        self.assertEqual(
            {"patch", "expectedVersion", "operator"},
            set(proposal["adopt"]["body"]), "采纳体携带 patch 非全量定义")

    def test_mech6_test_gate_readonly_and_guard(self):
        """⑥自动测试门禁：testDefinition 只读零写＋状态守卫；写回走生命周期。"""
        self.create()
        # Draft 状态守卫（须先 generate——同 tester 体口径）
        with self.assertRaises(TransitionError):
            self.ai("testDefinition", {"id": "strategies.alpha"})
        self.call("validate", {"id": "strategies.alpha"})
        self.call("generate", {"id": "strategies.alpha"})
        before = _copy(self.record())
        result = self.ai("testDefinition", {"id": "strategies.alpha"})
        self.assertTrue(result["passed"], "五套件全过")
        self.assertTrue(result["counts"]["passed"] >= 1)
        self.assertEqual(before, _copy(self.record()),
                         "testDefinition 零写（状态/rev/testResults 不动）")
        # 白名单无「写回测试结果」工具——写回走既有 run_tests 生命周期
        self.call("run_tests", {"id": "strategies.alpha"})
        self.assertEqual("Tested", self.record()["status"])

    def test_mech7_risk_marks(self):
        """⑦风险标记：流契约变更 → stream_contract 高亮。"""
        self.run_pipeline(upto="test")
        proposal = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"contract": {"signature": {
                "inputs": [{"stream": "market.ticks", "kind": "Tick"}],
                "outputs": [{"stream": "strat.signals", "kind": "Order"}],
            }}},
            "rationale": "产出改 Order"})
        kinds = {row["kind"] for row in proposal["report"]["risks"]}
        self.assertIn("stream_contract", kinds, "流契约变更必须风险高亮")
        for row in proposal["report"]["risks"]:
            self.assertIn("detail", row)

    def test_mech8_rollback_by_definition_version(self):
        """⑧回滚基于定义版本：versions/ 逐版全量存档，可切回上一版。"""
        self.run_pipeline(upto="test")
        proposal = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "改名（回滚验证用）"})
        base_rev = proposal["baseRev"]
        status, _body = self.adopt(proposal)
        self.assertEqual(200, status)
        versions_dir = os.path.join(
            self.definitions_root, "strategies", "alpha", "versions")
        self.assertTrue(os.path.isdir(versions_dir))
        snapshots = sorted(
            name for name in os.listdir(versions_dir)
            if name.startswith("%d-" % base_rev) or
            name.startswith("%d-" % (base_rev + 1)))
        self.assertEqual(2, len(snapshots), "采纳前后各一版全量存档")
        with open(os.path.join(versions_dir, snapshots[0]),
                  encoding="utf-8") as handle:
            before_record = json.load(handle)
        self.assertEqual("alpha", before_record["definition"]["name"])
        # 回滚＝切回上一版定义（再 patch 回原名）＋重新生成
        status, body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"name": before_record["definition"]["name"]},
             "expectedVersion": self.rev(), "operator": "carol"})
        self.assertEqual(200, status, body)
        self.assertEqual("alpha", self.record()["definition"]["name"])

    def test_mech9_audit_records_adoption(self):
        """⑨审计记录：谁/何时/改了什么——采纳 PATCH operator=ai_gateway 留痕。"""
        self.run_pipeline(upto="test")
        proposal = self.ai("proposeDefinition", {
            "action": "update", "id": "strategies.alpha",
            "patch": {"name": "beta"}, "rationale": "审计验证"})
        status, _body = self.adopt(proposal)
        self.assertEqual(200, status)
        rows = [row for row in self.audit_records()
                if row["event"]["kind"] == "patch_definition"]
        self.assertTrue(rows, "采纳经唯一写路径必留审计")
        last = rows[-1]
        self.assertEqual("ai_gateway", last["operator"], "谁（operator）")
        self.assertTrue(last["recordedAt"], "何时（recordedAt）")
        self.assertEqual({"name": "beta"},
                         last["event"]["payload"]["patch"], "改了什么（patch）")
        changed = [row for row in self.audit_records()
                   if row["event"]["kind"] == "definition.changed"]
        self.assertTrue(changed, "definition.changed 产出事件同样入账")

    def test_proposal_create_flow(self):
        """create 提案：新定义全量 patch（id 必带）＋冲突标记。"""
        self.create()
        proposal = self.ai("proposeDefinition", {
            "action": "create",
            "patch": make_definition("strategies.beta2"), "rationale": "新策略"})
        self.assertEqual("create", proposal["action"])
        self.assertEqual("strategies.beta2", proposal["id"])
        self.assertFalse(proposal["applied"])
        self.assertEqual([], proposal["schemaErrors"])
        conflict = self.ai("proposeDefinition", {
            "action": "create", "patch": make_definition(),
            "rationale": "重复 id"})
        self.assertTrue(conflict["conflict"], "已存在 id 冲突标记")
        self.assertIn("conflictNote", conflict)

    def test_domain_errors_map_http(self):
        """域错 HTTP 映射：404 不存在 / 400 参数与校验 / 409 状态守卫。"""
        status, body = self.ai_http("readDefinition", {"id": "missing.x"})
        self.assertEqual(404, status)
        self.assertEqual("not_found", body["error_kind"])
        status, body = self.ai_http("proposeDefinition", {"action": "nope"})
        self.assertEqual(400, status)
        self.assertEqual("validation", body["error_kind"])
        status, body = self.ai_http("generatePreview", {"id": "missing.x"})
        self.assertEqual(404, status)
        # 状态守卫经 HTTP 面 409（Draft 未 generate 即测）
        self.create()
        status, body = self.ai_http("testDefinition", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        self.assertEqual("conflict", body["error_kind"])


if __name__ == "__main__":
    unittest.main()
