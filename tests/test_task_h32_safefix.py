# -*- coding: utf-8 -*-
"""v3-7 任务 4（P4/H32）通用一键修复＋规则筛选＋字段级定位——五判据回归。

判据映射（tasks.md Task 4；doc D:155-156）：
1. 每条注册修复闭环：validate(before) 含码 X → apply(dsl,[X]) → validate(after)
   不含 X；修复后全行为测试仍绿（fixture 修复后 validate→generate→run_tests
   全 200）；哈希变化记录（definition_digest 前后比对）。
2. preview 不落盘：rev 不变、expectedVersion 不消耗、审计无 definition.changed。
3. 语义类问题码请求修复 → 400「无安全修复」（语义类一律不出修复按钮）。
4. 规则筛选三维（编号/类别/统一体）过滤结果与 linter 输出交集一致
   （filter_issues 纯函数＋UI 同构 dsFilterIssues 的锚点在判据 5 锚点测试）。
5. 校验结果含字段级 path 且 UI 按路径标红（string-level 锚点）；环修复
   （DS-CYCLE-01＝既有 dsFixCycle 迁移复刻）后原环测试口径仍绿。

REST 面：GET/POST /api/definitions/{id}/safefix（POST preview/apply；apply 经
PATCH 管线＝definition_http("patch_definition")＋乐观锁＋definition.changed 审计）。
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
import unittest

import run
from config.definition_store import definition_digest
from config.designer import detect_cycles, validate_design
from config.linter import lint_graph
from config.safefixes import (
    SAFE_FIXES,
    apply_safefixes,
    filter_issues,
    rule_category,
    scan_safefixes,
)
from tests.test_lifecycle import make_definition


# ==================== REST 脚手架（tests/test_definitions_api 同款） ====================


class _StubHandler:
    """只提供 _api 所需面的桩：system + _read_json + _json。"""

    _definitions_api = run.WorkbenchHandler._definitions_api

    def __init__(self, system, payload=None):
        self.system = system
        self._payload = payload if payload is not None else {}
        self.responses = []

    def _read_json(self):
        return dict(self._payload)

    def _json(self, status, data):
        self.responses.append((status, data))


class SafefixApiCase(unittest.TestCase):
    """公共脚手架：临时目录 System + REST 调用 + 审计读取。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task_h32_")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.definitions_root = os.path.join(self.root, "definitions")
        self.artifacts_dir = os.path.join(self.root, "artifacts")
        self.audit_path = os.path.join(self.root, "audit.jsonl")
        self.system = run.System(
            interval=0.05,
            definitions_root=self.definitions_root,
            audit_path=self.audit_path,
            artifacts_dir=self.artifacts_dir,
        )

    def api(self, method, path, payload=None):
        stub = _StubHandler(self.system, payload)
        run.WorkbenchHandler._api(stub, method, path)
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def audit_kinds(self):
        if not os.path.isfile(self.audit_path):
            return []
        with open(self.audit_path, encoding="utf-8") as handle:
            return [json.loads(line)["event"]["kind"]
                    for line in handle if line.strip()]

    def changed_count(self):
        # definition.changed 计数（create 自身也产生一次——比较须用基线差值）
        return self.audit_kinds().count("definition.changed")

    def create(self, definition=None, def_id="strategies.alpha"):
        return self.api(
            "POST", "/api/definitions",
            {"definition": definition or make_definition(), "operator": "alice"})


# ==================== fixture 造形（五码各一） ====================


def version_fixture():
    """SF-VERSION-01：version/schemaVersion 双缺。"""
    definition = make_definition(def_id="strats.ver", version="1.0.0")
    definition.pop("version")
    return definition


def modules_fixture():
    """SF-MODULES-01：modules 只显式一开关（缺 M2-M11 十键）。"""
    definition = make_definition(def_id="strats.mod")
    definition["modules"] = {"subscribe": True}
    return definition


def signature_fixture():
    """SF-SIGNATURE-01：有图无 contract。"""
    return make_definition(def_id="strats.sig", with_contract=False)


def streams_fixture():
    """SF-STREAMS-01：demo.mapper 订阅未声明流 ghost.stream（L7 悬空流）。"""
    definition = make_definition(def_id="strats.streams")
    graph = definition["graph"]
    for body in graph["bodies"]:
        if body.get("id") == "demo.mapper":
            body["subscribe"] = ["demo.in", "ghost.stream"]
    return definition


def cycle_fixture():
    """DS-CYCLE-01：fb.a ⇄ fb.b 无延迟反馈环（DEMO_DSL 基础上增两体两流）。

    fb 流 schema 含 demo.mapped（demo_mapper 的 out_kinds 硬编码——L10 匹配）。
    """
    definition = make_definition(def_id="strats.cycle")
    graph = definition["graph"]
    for name in ("fb.one", "fb.two"):
        graph["streams"].append(
            {
                "name": name,
                "schema": ["demo.mapped"],
                "key": "subject",
                "order": "FIFO",
                "buffer": "Bounded",
                "semantics": "Snapshot",
                "capacity": 64,
            }
        )
    graph["bodies"].extend(
        [
            {
                "id": "fb.a",
                "type": "demo_mapper",
                "label": "回环A",
                "role": "operator",
                "subscribe": ["fb.two"],
                "produce": ["fb.one"],
            },
            {
                "id": "fb.b",
                "type": "demo_mapper",
                "label": "回环B",
                "role": "operator",
                "subscribe": ["fb.one"],
                "produce": ["fb.two"],
            },
        ]
    )
    return definition


def l9_fixture():
    """判据 5 字段级路径样例：pool.resident 容量越界（L9 error，编译只拒非正数）。"""
    definition = make_definition(def_id="strats.l9")
    for body in definition["graph"]["bodies"]:
        if body.get("id") == "pool.resident":
            body["params"]["capacity"] = 200  # > MAX_POOL_CAPACITY → L9
    return definition


FIXTURES = {
    "SF-VERSION-01": version_fixture,
    "SF-MODULES-01": modules_fixture,
    "SF-SIGNATURE-01": signature_fixture,
    "SF-STREAMS-01": streams_fixture,
    "DS-CYCLE-01": cycle_fixture,
}


# ==================== 判据 1：注册修复闭环（逐码） ====================


class SafefixRegistryClosureTests(SafefixApiCase):
    """每条注册修复：scan/validate(before) 含码 X → apply → (after) 不含 X。

    哈希变化记录（definition_digest 前后）；纯函数性（入参定义不动）。
    """

    def test_registry_whitelist_is_exactly_five_mechanical_codes(self):
        # 白名单恰五码——语义类（L*/E-PORT*/DS-COMPILE-01）不在注册表
        self.assertEqual(
            {"SF-VERSION-01", "SF-MODULES-01", "SF-SIGNATURE-01",
             "SF-STREAMS-01", "DS-CYCLE-01"},
            set(SAFE_FIXES),
        )

    def test_per_code_scan_apply_closure_and_digest_change(self):
        for code, build in FIXTURES.items():
            with self.subTest(code=code):
                definition = build()
                hits = scan_safefixes(definition)
                self.assertIn(
                    code, [hit["code"] for hit in hits],
                    "%s：scan(before) 应含码" % code)
                before_digest = definition_digest(definition)

                result = apply_safefixes(definition, [code])
                self.assertIn(code, result["applied"], code)
                after = result["definition"]
                self.assertNotIn(
                    code, [hit["code"] for hit in scan_safefixes(after)],
                    "%s：scan(after) 应不含码（闭合）" % code)
                self.assertNotEqual(
                    before_digest, definition_digest(after),
                    "%s：修复应改变定义摘要（哈希变化记录）" % code)
                self.assertEqual(
                    before_digest, definition_digest(definition),
                    "%s：apply 纯函数——入参定义不动" % code)
                # 修复函数幂等：再跑同码（非命中态）不产变化
                again = apply_safefixes(after, [code])
                self.assertEqual([], again["applied"], code)

    def test_cycle_fix_delays_feedback_cycle_only(self):
        # DS-CYCLE-01 修复后：多体反馈环经延迟体 delayed；
        # 单体自环（pool.resident 订/产 pool.delta——chain_from_delta 体内反馈
        # 特性）**不修**（插延迟体会破坏体内语义、引入 L5），保持原样。
        definition = cycle_fixture()
        result = apply_safefixes(definition, ["DS-CYCLE-01"])
        dsl = result["definition"]["graph"]
        cycles = detect_cycles(dsl)
        self.assertTrue(cycles, "环仍在")
        by_members = {",".join(cycle["bodies"]): cycle for cycle in cycles}
        fb_cycle = by_members["fb.a,fb.a.delay1,fb.b"]
        self.assertTrue(fb_cycle["delayed"], fb_cycle)
        # 修复不触碰 pool 自环：不产生 pool.resident.delay1
        delay_ids = [b["id"] for b in dsl["bodies"] if b.get("type") == "delay"]
        self.assertEqual(["fb.a.delay1"], delay_ids, delay_ids)
        for body in dsl["bodies"]:
            if body.get("id") == "pool.resident":
                self.assertEqual(
                    ["pool.delta", "timer.ticks"], body.get("subscribe"),
                    "池自环保留原订阅（chain_from_delta 不被改写）")
        # 延迟体形态（复刻 dsFixCycle：首边 fb.a --fb.one--> fb.b 字典序确定性）
        by_id = {b["id"]: b for b in dsl["bodies"]}
        delay = by_id["fb.a.delay1"]
        self.assertEqual(["fb.one"], delay["subscribe"])
        self.assertEqual(["fb.one.delay"], delay["produce"])
        self.assertEqual({"frames": 1}, delay.get("params"))
        # 新流契约＝抄 fb.one 改名（schema/key/order/buffer/semantics/capacity）
        by_name = {s["name"]: s for s in dsl["streams"]}
        self.assertIn("fb.one.delay", by_name)
        self.assertEqual(["demo.mapped"], by_name["fb.one.delay"]["schema"])
        # 环内订阅者重接 fb.one → fb.one.delay；fb.a 订阅 fb.two 不在重接流范围
        self.assertEqual(["fb.one.delay"], by_id["fb.b"]["subscribe"])
        self.assertEqual(["fb.two"], by_id["fb.a"]["subscribe"])

    def test_cycle_fix_validate_design_ok_after_fix(self):
        # 修复后 validate_design：不引入新 error 且 fb 环 error 消失。
        # 注：pool.resident 自环的 DS-CYCLE-01 error 是 DEMO_DSL 基线在
        # designer 视角的既有展示（store validate 管线不据此阻断——基线
        # 全流程 200）；自环＝体内反馈特性，不属纯机械可修面，保留。
        before = validate_design(cycle_fixture()["graph"])
        before_errors = {
            (i["code"], tuple(i.get("body_ids") or []))
            for i in before["issues"] if i.get("level") == "error"
        }
        self.assertIn(("DS-CYCLE-01", ("fb.a", "fb.b")), before_errors)

        definition = cycle_fixture()
        result = apply_safefixes(definition, ["DS-CYCLE-01"])
        outcome = validate_design(result["definition"]["graph"])
        self.assertFalse(outcome["compile_error"], outcome["compile_error"])
        after_errors = {
            (i["code"], tuple(i.get("body_ids") or []))
            for i in outcome["issues"] if i.get("level") == "error"
        }
        self.assertTrue(
            after_errors <= before_errors,
            "修复不得引入新 error：%r → %r" % (before_errors, after_errors))
        self.assertNotIn(
            ("DS-CYCLE-01", ("fb.a", "fb.b")), after_errors,
            "fb 反馈环 error 应已消除（经延迟体）")
        error_lint = [
            issue for issue in outcome["lint"]["issues"]
            if issue.get("level") == "error"
        ]
        self.assertEqual([], error_lint, outcome["lint"]["issues"])


# ==================== 判据 2：preview 不落盘（rev 不动、版本不消耗） ====================


class SafefixPreviewTests(SafefixApiCase):
    """preview：纯算 diff——零落盘零审计、rev 不变、expectedVersion 不消耗。"""

    def test_preview_returns_diff_without_persisting(self):
        status, _ = self.create(version_fixture())
        self.assertEqual(200, status)
        before_changed = self.changed_count()

        status, body = self.api(
            "POST", "/api/definitions/strats.ver/safefix",
            {"codes": ["SF-VERSION-01"], "preview": True,
             "expectedVersion": 1, "operator": "inspector"})
        self.assertEqual(200, status, body)
        self.assertTrue(body["preview"])
        self.assertTrue(body["diff"]["changed"], body["diff"])
        self.assertIn("version", body["diff"]["changed"])
        self.assertNotEqual(
            body["diff"]["before"], body["diff"]["after"], "前后摘要应不同")

        # rev 不变、定义未落盘、审计 definition.changed 计数不增（零落盘零审计）
        status, record = self.api("GET", "/api/definitions/strats.ver")
        self.assertEqual(200, status)
        self.assertEqual(1, record["rev"], "preview 后 rev 不动")
        self.assertNotIn("version", record["definition"])
        self.assertEqual(before_changed, self.changed_count())

        # expectedVersion 未消耗：同版本 PATCH 照常成功
        status, body = self.api(
            "PATCH", "/api/definitions/strats.ver",
            {"patch": {"name": "renamed-after-preview"},
             "expectedVersion": 1, "operator": "alice"})
        self.assertEqual(200, status, body)

    def test_get_safefix_candidates_readonly(self):
        self.create(streams_fixture())
        before_changed = self.changed_count()
        status, body = self.api("GET", "/api/definitions/strats.streams/safefix")
        self.assertEqual(200, status, body)
        self.assertTrue(body["ok"])
        codes = [hit["code"] for hit in body["hits"]]
        self.assertIn("SF-STREAMS-01", codes)
        hit = next(h for h in body["hits"] if h["code"] == "SF-STREAMS-01")
        self.assertEqual("graph.streams.ghost.stream", hit["path"])
        self.assertEqual("端口契约", hit["category"])
        # 只读：审计计数不增
        self.assertEqual(before_changed, self.changed_count())


# ==================== 判据 3：语义类码 → 400「无安全修复」 ====================


class SafefixSemanticRejectTests(SafefixApiCase):
    """语义类（L*/E-PORT*/DS-COMPILE-01/未知码）请求修复 → 400。"""

    def test_semantic_and_unknown_codes_rejected(self):
        self.create(make_definition())
        before_changed = self.changed_count()
        for codes in (
            ["L1"],
            ["L9"],
            ["E-PORT-01"],
            ["DS-COMPILE-01"],
            ["XX-99"],
            ["SF-VERSION-01", "L9"],  # 白名单混语义码：整单拒绝
        ):
            with self.subTest(codes=codes):
                status, body = self.api(
                    "POST", "/api/definitions/strategies.alpha/safefix",
                    {"codes": codes, "preview": False, "operator": "inspector"})
                self.assertEqual(400, status, body)
                self.assertEqual("no_safe_fix", body.get("error_kind"))
                self.assertIn("无安全修复", body.get("error", ""))
                self.assertEqual(before_changed, self.changed_count())

    def test_bad_payload_shape_rejected(self):
        self.create(make_definition())
        for codes in ([], "SF-VERSION-01", [None], [123]):
            with self.subTest(codes=codes):
                status, body = self.api(
                    "POST", "/api/definitions/strategies.alpha/safefix",
                    {"codes": codes, "preview": True, "operator": "inspector"})
                self.assertEqual(400, status, body)

    def test_missing_definition_404(self):
        status, body = self.api(
            "POST", "/api/definitions/strats.none/safefix",
            {"codes": ["SF-VERSION-01"], "preview": True, "operator": "inspector"})
        self.assertEqual(404, status)
        self.assertEqual("not_found", body.get("error_kind"))


# ==================== 判据 4：规则筛选三维与 linter 输出交集一致 ====================


class RuleFilterTests(unittest.TestCase):
    """filter_issues 三维（编号/类别/统一体）过滤结果 == 手工推导交集。"""

    @classmethod
    def setUpClass(cls):
        # 多规则图：L9 池容量越界（pool.resident）＋DS-CYCLE-01 反馈环（fb.a⇄fb.b）
        # ——真实 linter 输出（lint 源＋designer 源两形态全覆盖）
        cls.definition = cycle_fixture()
        for body in cls.definition["graph"]["bodies"]:
            if body.get("id") == "pool.resident":
                body["params"]["capacity"] = 200
        outcome = validate_design(cls.definition["graph"])
        cls.lint_issues = outcome["lint"]["issues"]
        designer_issues = outcome["issues"]
        cls.all_issues = cls.lint_issues + [
            {"rule": issue["code"], "level": issue["level"],
             "body": ",".join(issue["body_ids"]), "body_ids": issue["body_ids"],
             "message": issue["message"]}
            for issue in designer_issues
        ]
        codes = {issue.get("rule") or issue.get("code") for issue in cls.all_issues}
        assert "L9" in codes and "DS-CYCLE-01" in codes, codes  # 双源命中前置断言

    def test_filter_by_rule_matches_manual_intersection(self):
        rules = {issue.get("rule") or issue.get("code")
                 for issue in self.all_issues}
        self.assertTrue(rules)
        for rule in sorted(rules):
            with self.subTest(rule=rule):
                self.assertEqual(
                    [i for i in self.all_issues
                     if (i.get("rule") or i.get("code")) == rule],
                    filter_issues(self.all_issues, rule=rule))

    def test_filter_by_category_matches_manual_intersection(self):
        for category in ("结构", "端口契约", "设计", "补全", "其他"):
            with self.subTest(category=category):
                self.assertEqual(
                    [i for i in self.all_issues
                     if rule_category(i.get("rule") or i.get("code")) == category],
                    filter_issues(self.all_issues, category=category))

    def test_filter_by_body_matches_manual_intersection(self):
        bodies = set()
        for issue in self.all_issues:
            for name in (issue.get("body_ids") or str(issue.get("body") or "").split(",")):
                name = str(name).strip()
                if name:
                    bodies.add(name)
        self.assertTrue(bodies)
        for body in sorted(bodies):
            with self.subTest(body=body):
                manual = [
                    i for i in self.all_issues
                    if body == str(i.get("body") or "")
                    or body in [str(x) for x in (i.get("body_ids") or [])]
                    or body in str(i.get("body") or "").split(",")
                ]
                self.assertEqual(manual, filter_issues(self.all_issues, body=body))

    def test_three_dimension_intersection(self):
        # 三维交集 == 各维手工交集的复合（编号 × 类别 × 统一体）
        rules = sorted({i.get("rule") or i.get("code") for i in self.all_issues})
        bodies = set()
        for issue in self.all_issues:
            for name in (issue.get("body_ids") or str(issue.get("body") or "").split(",")):
                if str(name).strip():
                    bodies.add(str(name).strip())
        for rule in rules:
            for body in sorted(bodies):
                manual = [
                    i for i in self.all_issues
                    if (i.get("rule") or i.get("code")) == rule
                    and rule_category(i.get("rule") or i.get("code")) == "结构"
                    and (body == str(i.get("body") or "")
                         or body in [str(x) for x in (i.get("body_ids") or [])]
                         or body in str(i.get("body") or "").split(","))
                ]
                self.assertEqual(
                    manual,
                    filter_issues(self.all_issues, rule=rule,
                                  category="结构", body=body))

    def test_rule_category_mapping(self):
        self.assertEqual("端口契约", rule_category("E-PORT-01"))
        self.assertEqual("端口契约", rule_category("E-PORT-17"))
        self.assertEqual("设计", rule_category("DS-CYCLE-01"))
        self.assertEqual("设计", rule_category("DS-COMPILE-01"))
        self.assertEqual("补全", rule_category("SF-VERSION-01"))
        for rule in ("L1", "L5", "L9", "17.3", "4.4"):
            self.assertEqual("结构", rule_category(rule), rule)
        self.assertEqual("其他", rule_category("XX-99"))


# ==================== 判据 5：字段级 path＋UI 锚点＋环迁移后原测试绿 ====================


class IssuePathTests(unittest.TestCase):
    """校验结果含字段级 path：validate_design/REST validate 两出口。"""

    def test_validate_design_lint_issues_carry_field_paths(self):
        definition = l9_fixture()
        outcome = validate_design(definition["graph"])
        self.assertFalse(outcome["compile_error"], outcome["compile_error"])
        self.assertTrue(outcome["lint"]["issues"], "L9 构造图应有 lint 命中")
        for issue in outcome["lint"]["issues"]:
            self.assertTrue(
                str(issue.get("path") or "").strip(),
                "lint issue 应含非空字段级 path：%r" % (issue,))
        # L9 池容量越界：参数级精确路径（doc D:150-156 字段级定位样例）
        l9 = [i for i in outcome["lint"]["issues"] if i["rule"] == "L9"]
        self.assertTrue(l9, "应含 L9 池容量命中")
        self.assertEqual(
            {"bodies.pool.resident.params.capacity"}, {i["path"] for i in l9})

    def test_lint_graph_raw_shape_unchanged_six_keys(self):
        # 外层富化不破 lint_graph 原始 6 键输出（三处既有形状断言口径保持）
        definition = l9_fixture()
        graph = copy.deepcopy(definition["graph"])
        from config.graph import compile_graph
        compiled = compile_graph(graph)
        raw = lint_graph(compiled, dsl=graph)
        self.assertTrue(raw["issues"])
        for issue in raw["issues"]:
            self.assertEqual(
                {"rule", "level", "body", "stream", "message", "fix"},
                set(issue))
        outcome = validate_design(definition["graph"])  # 富化出口
        # 富化后的 validate_design lint 命中 ⊇ 原始集（path 为追加键）
        raw_keys = {(i["rule"], i["body"], i["message"]) for i in raw["issues"]}
        enriched = {
            (i["rule"], i["body"], i["message"]): i
            for i in outcome["lint"]["issues"]
        }
        for key in raw_keys:
            self.assertIn(key, enriched, "富化不丢原始命中")

    def test_enrichment_is_pure_copy(self):
        definition = l9_fixture()
        graph = copy.deepcopy(definition["graph"])
        from config.graph import compile_graph
        from config.linter import enrich_issue_paths
        raw = lint_graph(compile_graph(copy.deepcopy(graph)), dsl=graph)
        snapshot = json.dumps(raw, sort_keys=True)
        enriched = enrich_issue_paths(raw)
        self.assertEqual(snapshot, json.dumps(raw, sort_keys=True), "入参不动")
        self.assertTrue(enriched["issues"])
        for issue in enriched["issues"]:
            self.assertIn("path", issue)
        for issue in raw["issues"]:
            self.assertNotIn("path", issue, "原始输出不被就地富化")


class ValidationRecordPathTests(SafefixApiCase):
    """REST validate：record.validation 的 lint issues 含 path、safefix 含码 X。"""

    def test_validate_record_carries_paths_and_safefix_codes(self):
        # validate(before)：400（L9 error 级阻断）但 record.validation 已回写
        status, _ = self.create(l9_fixture())
        self.assertEqual(200, status)
        status, body = self.api(
            "POST", "/api/definitions/strats.l9/validate",
            {"operator": "alice"})
        self.assertEqual(400, status, body)  # L9 池容量越界阻断
        status, record = self.api("GET", "/api/definitions/strats.l9")
        validation = record["validation"]
        self.assertIsNotNone(validation)
        # lint issues（error 级行）含字段级 path
        issues = validation["lint"]["issues"]
        self.assertTrue(issues, "validate 应回写 error 级 lint 行")
        for issue in issues:
            self.assertTrue(str(issue.get("path") or "").strip(), issue)
        self.assertIn(
            "bodies.pool.resident.params.capacity",
            {issue["path"] for issue in issues},
            "L9 行应带参数级精确路径")
        # 判据 1 字面：validation.safefix 含码 X（validate(before)）
        codes = [hit["code"] for hit in validation["safefix"]]
        self.assertIn("SF-VERSION-01", codes, "schemaVersion 缺省命中")

    def test_safefix_apply_then_revalidate_lacks_code(self):
        # apply（经 PATCH 管线）→ 修复后 validate(after) 不含码 X（判据 1 闭环）
        status, _ = self.create(streams_fixture())
        self.assertEqual(200, status)
        before_changed = self.changed_count()
        status, body = self.api(
            "POST", "/api/definitions/strats.streams/safefix",
            {"codes": ["SF-STREAMS-01"], "preview": False,
             "expectedVersion": 1, "operator": "inspector"})
        self.assertEqual(200, status, body)
        self.assertIn("SF-STREAMS-01", body["safefix"]["applied"])
        remaining_codes = [h["code"] for h in body["safefix"]["remaining"]]
        self.assertNotIn("SF-STREAMS-01", remaining_codes)
        self.assertEqual(before_changed + 1, self.changed_count(),
                         "apply 经 PATCH 管线留 definition.changed 审计")

        # 修复后 validate 200（L7 消失——修复后行为仍绿）且 safefix 不含码
        status, body = self.api(
            "POST", "/api/definitions/strats.streams/validate",
            {"operator": "alice"})
        self.assertEqual(200, status, body)
        status, record = self.api("GET", "/api/definitions/strats.streams")
        codes = [hit["code"] for hit in record["validation"]["safefix"]]
        self.assertNotIn("SF-STREAMS-01", codes)
        # 修复后的定义全行为仍绿：generate → run_tests 全 200
        status, body = self.api(
            "POST", "/api/definitions/strats.streams/generate",
            {"operator": "alice"})
        self.assertEqual(200, status, body)
        status, body = self.api(
            "POST", "/api/definitions/strats.streams/test",
            {"operator": "alice"})
        self.assertEqual(200, status, body)

    def test_apply_requires_expected_version(self):
        self.create(make_definition())
        status, body = self.api(
            "POST", "/api/definitions/strategies.alpha/safefix",
            {"codes": ["SF-MODULES-01"], "preview": False,
             "operator": "inspector"})
        self.assertEqual(400, status, body)
        self.assertIn("expectedVersion", body.get("error", ""))

    def test_apply_bumps_rev_and_audits_definition_changed(self):
        status, _ = self.create(version_fixture())
        self.assertEqual(200, status)
        before_changed = self.changed_count()
        status, body = self.api(
            "POST", "/api/definitions/strats.ver/safefix",
            {"codes": ["SF-VERSION-01"], "preview": False,
             "expectedVersion": 1, "operator": "inspector"})
        self.assertEqual(200, status, body)
        status, record = self.api("GET", "/api/definitions/strats.ver")
        self.assertEqual(2, record["rev"], "apply 经 PATCH 管线应 rev+1")
        self.assertEqual("0.1.0", record["definition"]["version"])
        self.assertEqual("1.0.0", record["definition"]["schemaVersion"])
        # 审计：definition.changed 留痕（PATCH 管线）
        self.assertEqual(before_changed + 1, self.changed_count())

    def test_apply_idempotent_empty_when_code_not_hit(self):
        self.create(make_definition())  # 无 SF-STREAMS-01 命中
        before_rev = self.api("GET", "/api/definitions/strategies.alpha")[1]["rev"]
        before_changed = self.changed_count()
        status, body = self.api(
            "POST", "/api/definitions/strategies.alpha/safefix",
            {"codes": ["SF-STREAMS-01"], "preview": False,
             "expectedVersion": before_rev, "operator": "inspector"})
        self.assertEqual(200, status, body)
        self.assertEqual([], body["applied"], "非命中码幂等空应答")
        after_rev = self.api("GET", "/api/definitions/strategies.alpha")[1]["rev"]
        self.assertEqual(before_rev, after_rev, "空应答不落盘、rev 不动")
        self.assertEqual(before_changed, self.changed_count(),
                         "空应答零审计")


# ==================== 判据 5（续）：UI string-level 锚点 ====================


class UiAnchorTests(unittest.TestCase):
    """UI 锚点（string-level）：三维筛选/字段级标红/修复按钮/REST 接线。"""

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _read(self, *parts):
        path = os.path.join(self.ROOT, *parts)
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_ops_js_has_filter_path_mark_and_safefix_anchors(self):
        source = self._read("ui", "ops.js")
        # 三维筛选（判据 4 UI 同构）
        self.assertIn("dsFilterIssues", source)
        self.assertIn("dsIssueCategory", source)
        self.assertIn("data-ds-issue-filter", source)
        self.assertIn('dsIssueFilter', source)
        self.assertIn("issueFilter", source)
        # 字段级标红（判据 5）
        self.assertIn("dsMarkFieldError", source)
        self.assertIn("ds-issue-path", source)
        self.assertIn("ds-field-error", source)
        self.assertIn("data-ds-issue-path", source)
        self.assertIn('data-ds-insp-field="', source)
        # 一键安全修复（预览→应用→即时重校验）
        self.assertIn("safefix-preview", source)
        self.assertIn("safefix-apply", source)
        self.assertIn("safefix-cancel", source)
        self.assertIn("/safefix", source)
        self.assertIn("dsBottomSafefixRun", source)
        self.assertIn("preview", source)
        self.assertIn("expectedVersion", source)

    def test_run_py_has_safefix_routes_and_semantic_reject(self):
        source = self._read("run.py")
        self.assertIn('action == "safefix"', source)
        self.assertIn("def safefix_http", source)
        self.assertIn("无安全修复", source)
        self.assertIn("no_safe_fix", source)
        self.assertIn("from config.safefixes import", source)

    def test_safefixes_module_registered_codes(self):
        source = self._read("config", "safefixes.py")
        for code in SAFE_FIXES:
            self.assertIn('"%s"' % code, source, code)
        self.assertIn("白名单", source)


if __name__ == "__main__":
    unittest.main()
