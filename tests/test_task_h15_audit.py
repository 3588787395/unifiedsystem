# -*- coding: utf-8 -*-
"""v3-7 任务 6（P6/H15）审计时间线筛选＋跳转——五判据回归。

判据映射（tasks.md Task 6；doc D:199-204，D:304 H15）：
1. 每维单独过滤 → 有序子集；多维护组合 → 交集（since/until 时间窗、actor、
   ai、definition_id、op；文件序保序）。
2. ai=true 仅返回 AI 来源条目（operator 以 ai_ 开头——既有唯一 AI 写路径
   operator=ai_gateway，tests/test_ai_gateway.py:422 同口径）。
3. 每条目载荷六要素恒在：谁/何时/改了什么/为什么/测试结果/发布状态——缺失
   字段显式空标记（null），不省略行。
4. 跳转目标可解析：定义版本（def_id＋rev）/生成产物（产物路径）/快照
   （快照 id）——存在时非空、无关联载荷如实 null。
5. UI string-level：底部审计页签五维筛选栏＋条目六要素渲染＋三类跳转
   （定义版本→检查器记录模式版本页；生成产物→生成产物页签；快照→快照
   差异页签）——锚 ops.js/run.py。

REST 面：GET /api/audit 扩参 since/until/actor/ai/definition_id/op（六参
流式过滤）；无参保持既有 audit_view 应答（向后兼容，判据 1 附带验证）。
种子行直写 audit.jsonl 属测试夹具（产品读路径只读流式；audit.jsonl 唯一
产品写者仍为 AuditBody——真实管线测试类走 definition_http 全链留痕）。
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest

import run
from tests.test_lifecycle import make_definition

OPS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "ui", "ops.js")
RUN_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "run.py")

T0 = 1790000000.0  # 种子基准时刻（unix 秒；行 i recordedAt=T0+i 严格递增）


# ==================== 种子夹具（20 条混合审计行，直写 audit.jsonl） ====================


def _seed_row(idx, operator, kind, subject="", payload=None):
    """行 i：recordedAt=T0+i（保序断言锚）；信封结构与 AuditBody 落盘行同构。"""
    return {
        "recordedAt": float(T0 + idx),
        "operator": operator,
        "event": {
            "id": "h15-seed-%02d" % idx,
            "ts": float(T0 + idx),
            "seq": idx,
            "cat": "Cmd" if kind.endswith("_definition") or kind in (
                "validate", "generate", "publish") else "Evt",
            "kind": kind,
            "subject": subject,
            "payload": payload if payload is not None else {},
            "meta": {"source": "workbench", "operator": operator},
        },
    }


def _seed_rows():
    """20 条混合行：操作者 4 人（含 ai_gateway）/统一体 4 个（subject、
    payload.id、payload.record.id 三种关联来源）/操作类型 6 种/时间严格递增；
    特化行——i=5（payload.id 关联）、i=8（全量 record：testResults/publish/
    artifacts/rev＋record.id 关联）、i=12（snapshot）、i=15（releaseMeta.note）、
    i=18（无关联：jump 三类全空）。"""
    operators = (["alice"] * 6 + ["bob"] * 6 + ["ai_gateway"] * 5 + ["wizard"] * 3)
    kinds = ["create_definition", "validate", "generate", "publish",
             "definition.changed", "collab.changed"]
    rows = []
    for i in range(20):
        subject = ("strategies.alpha" if i % 2 == 0 else "strategies.beta")
        if i in (5, 8, 18):
            subject = ""  # 定义关联改走 payload（或无关联）
        rows.append(_seed_row(i, operators[i], kinds[i % len(kinds)], subject=subject))
    rows[5]["event"]["payload"] = {"id": "strategies.gamma"}  # payload.id 关联源
    rows[8]["event"]["payload"] = {"record": {  # 全量 record 行（definition.changed 镜像）
        "id": "strategies.delta", "rev": 8,
        "testResults": {"passed": True, "total": 9, "failures": []},
        "publish": {"version": "1.2.3"},
        "artifacts": {"baseDir": "artifacts/strategies/delta", "targets": {
            "headless-script": {"path": "artifacts/strategies/delta/headless.py",
                                "sha256": "ab" * 32}}},
    }}
    rows[12]["event"]["payload"] = {"snapshot": "snap-h15-001", "id": "strategies.alpha"}
    rows[15]["event"]["payload"] = {"releaseMeta": {"note": "首发版本说明"},
                                    "id": "strategies.beta"}
    rows[18]["event"]["payload"] = {}  # 无关联行：jump 三类全空
    return rows


# ==================== REST 脚手架（tests/test_task_h13_wizard 同款） ====================


class _StubHandler:
    """只提供 _api 所需面的桩：system + _read_json + _json + path。"""

    _definitions_api = run.WorkbenchHandler._definitions_api

    def __init__(self, system, payload=None):
        self.system = system
        self._payload = payload if payload is not None else {}
        self.responses = []
        self.path = ""  # 完整 URL（含 query）——路由内 parse_qs 用

    def _read_json(self):
        return dict(self._payload)

    def _json(self, status, data):
        self.responses.append((status, data))


class H15Case(unittest.TestCase):
    """公共脚手架：临时目录 System + 种子/真实管线两态 + REST 调用。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task_h15_")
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
        self.def_id = "strategies.alpha"

    def seed(self):
        """种子态：20 条混合行直写 audit.jsonl（夹具；产品读路径只读）。"""
        with open(self.audit_path, "w", encoding="utf-8") as handle:
            for row in _seed_rows():
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    def api(self, method, path, payload=None):
        stub = _StubHandler(self.system, payload)
        stub.path = path
        from urllib.parse import unquote, urlsplit
        run.WorkbenchHandler._api(
            stub, method, unquote(urlsplit(path).path))
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def call(self, kind, payload=None, operator="alice"):
        return self.system.definition_http(kind, payload or {}, operator=operator)

    def timeline(self, query, method="GET"):
        status, body = self.api(method, "/api/audit" + query)
        self.assertEqual(200, status, body)
        return body

    def run_pipeline(self):
        """真实管线全链（create→validate→generate→run_tests→publish）留痕。"""
        self.call("create_definition", {"definition": make_definition()})
        self.call("validate", {"id": self.def_id})
        self.call("generate", {"id": self.def_id})
        self.call("run_tests", {"id": self.def_id})
        self.call("publish", {"id": self.def_id,
                              "releaseMeta": {"note": "管线发布"}})


# ==================== 判据 1：六维过滤——有序子集＋交集＋保序 ====================


class FilterDimensionTests(H15Case):
    """每维单独过滤 → 有序子集；多维组合 → 交集；文件序保序；向后兼容。"""

    def test_since_until_window_ordered_subset(self):
        """时间窗（闭区间）单独过滤 → 种子行的有序子集。"""
        self.seed()
        body = self.timeline("?since=%f&until=%f&limit=500" % (T0 + 5, T0 + 14))
        self.assertEqual(10, body["count"], "T0+5..T0+14 恰 10 行")
        self.assertEqual(20, body["total"], "total＝文件总行数")
        self.assertEqual(
            [T0 + i for i in range(5, 15)],
            [rec["when"] for rec in body["records"]],
            "时间窗子集按文件序（＝recordedAt 升序）保序返回",
        )

    def test_actor_filter_ordered_subset(self):
        """人（actor）单独过滤 → 该操作者行的有序子集。"""
        self.seed()
        body = self.timeline("?actor=alice&limit=500")
        self.assertEqual(6, body["count"], "种子 alice 恰 6 行")
        self.assertEqual(
            [T0 + i for i in range(6)],
            [rec["when"] for rec in body["records"]],
            "alice 行按文件序保序",
        )
        self.assertTrue(all(rec["who"] == "alice" for rec in body["records"]))

    def test_op_filter_ordered_subset(self):
        """操作类型（op）单独过滤 → 该 kind 行的有序子集。"""
        self.seed()
        body = self.timeline("?op=validate&limit=500")
        self.assertEqual([T0 + i for i in (1, 7, 13, 19)],
                         [rec["when"] for rec in body["records"]],
                         "validate 行（i%6==1）按文件序保序")
        self.assertTrue(all(rec["what"] == "validate" for rec in body["records"]))

    def test_definition_id_filter_multi_source(self):
        """统一体（definition_id）过滤——subject/payload.id/payload.record.id
        三种关联来源都命中。"""
        self.seed()
        body = self.timeline("?definition_id=strategies.alpha&limit=500")
        # 偶数行（subject=strategies.alpha）＋i=12（payload.id=alpha）
        self.assertEqual([T0 + i for i in (0, 2, 4, 6, 10, 12, 14, 16)],
                         [rec["when"] for rec in body["records"]],
                         "subject 源＋payload.id 源合并按文件序")
        gamma = self.timeline("?definition_id=strategies.gamma&limit=500")
        self.assertEqual([T0 + 5], [rec["when"] for rec in gamma["records"]],
                         "payload.id 关联源命中")
        delta = self.timeline("?definition_id=strategies.delta&limit=500")
        self.assertEqual([T0 + 8], [rec["when"] for rec in delta["records"]],
                         "payload.record.id 关联源命中")

    def test_combined_dimensions_intersect(self):
        """多维护组合 → 交集（时间窗∩操作者∩操作类型）。"""
        self.seed()
        body = self.timeline(
            "?since=%f&until=%f&actor=bob&op=publish&limit=500"
            % (T0 + 3, T0 + 16))
        # bob 行 i=6..11；其中 kind=publish（i%6==3）→ i=9；窗 [3,16] 含 9
        self.assertEqual([T0 + 9], [rec["when"] for rec in body["records"]],
                         "时间窗∩bob∩publish 交集恰 i=9")
        self.assertEqual(1, body["count"])

    def test_limit_keeps_newest_matches_in_file_order(self):
        """limit 截断保留最近 limit 条命中（写入序仍保序）。"""
        self.seed()
        body = self.timeline("?since=0&limit=3")  # since=0 走六参流式路径
        self.assertEqual(20, body["count"], "count＝命中总数（未截断口径）")
        self.assertEqual([T0 + 17, T0 + 18, T0 + 19],
                         [rec["when"] for rec in body["records"]],
                         "最近 3 条命中按文件序返回")

    def test_no_filter_keeps_legacy_view(self):
        """无过滤参数 → 既有 audit_view 应答（向后兼容：无 filters 键）。"""
        self.run_pipeline()  # 真实管线留痕（recent 走 AuditBody 内存尾）
        status, body = self.api("GET", "/api/audit?limit=50")
        self.assertEqual(200, status, body)
        self.assertNotIn("filters", body, "既有应答形状不带 filters")
        self.assertGreaterEqual(body["count"], 15, "五动作全链留痕 ≥15 行")
        self.assertTrue(body["records"], "recent 尾缓存照常返回")
        rec = body["records"][0]
        for key in ("id", "cat", "kind", "subject", "operator", "ts"):
            self.assertIn(key, rec, "既有摘要字段不变：%s" % key)


# ==================== 判据 2：AI 来源（ai=true/false） ====================


class AiSourceTests(H15Case):
    """ai=true 仅 AI 来源条目；真实 AI 写路径（ai_gateway）可过滤。"""

    def test_ai_true_returns_only_ai_rows(self):
        """ai=true → 仅 operator 以 ai_ 开头的行（种子 ai_gateway 恰 5 行）。"""
        self.seed()
        body = self.timeline("?ai=true&limit=500")
        self.assertEqual(5, body["count"])
        self.assertEqual([T0 + i for i in range(12, 17)],
                         [rec["when"] for rec in body["records"]],
                         "ai_gateway 种子行（i=12..16）保序")
        self.assertTrue(all(rec["who"].startswith("ai_") for rec in body["records"]),
                        "每行都是 AI 来源（operator 前缀 ai_）")

    def test_ai_false_excludes_ai_rows(self):
        """ai=false → 排除 AI 来源（剩人工 15 行）。"""
        self.seed()
        body = self.timeline("?ai=false&limit=500")
        self.assertEqual(15, body["count"])
        self.assertTrue(all(not rec["who"].startswith("ai_")
                            for rec in body["records"]))

    def test_real_ai_patch_pipeline_filterable(self):
        """真实 AI 写路径：patch_definition（operator=ai_gateway）留痕后
        ai=true 可过滤出该操作（REST PATCH /api/definitions/{id} 默认同口径）。"""
        self.call("create_definition", {"definition": make_definition()})
        rev = self.system.definition_get(self.def_id)["rev"]
        status, body = self.call(
            "patch_definition",
            {"id": self.def_id, "patch": {"name": "alpha-2"},
             "expectedVersion": rev},
            operator="ai_gateway")
        self.assertEqual(200, status, body)
        result = self.timeline("?ai=true&limit=500")
        self.assertGreaterEqual(result["count"], 1, "AI 留痕可过滤出")
        self.assertTrue(all(rec["who"].startswith("ai_")
                            for rec in result["records"]))
        self.assertIn("patch_definition",
                      [rec["what"] for rec in result["records"]],
                      "含 AI 补丁操作行")

    def test_bad_params_rejected_400(self):
        """非法参数 400 validation：ai 非 true/false；since/until 非法时间。"""
        self.seed()
        status, body = self.api("GET", "/api/audit?ai=maybe")
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])
        status, body = self.api("GET", "/api/audit?since=not-a-time")
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])
        status, body = self.api("GET", "/api/audit?until=2026-13-45T99:00:00Z")
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])

    def test_iso_time_window_accepted(self):
        """since/until 支持 ISO 8601（含 Z 后缀；naive 视为 UTC）。"""
        self.seed()
        iso_mid = "2026-09-21T14:13:27Z"  # ＝T0+7（1790000007.0，UTC）
        result = self.timeline("?since=%s&limit=500" % iso_mid)
        self.assertEqual(13, result["count"],
                         "ISO since 闭窗：自 T0+7（含）起至末共 13 行")
        self.assertEqual(T0 + 7, result["records"][0]["when"],
                         "首行＝T0+7（ISO 解析为 unix 秒精确等值参与比较）")


# ==================== 判据 3：六要素恒在（缺失显式空标记不省略行） ====================


class SixFieldTests(H15Case):
    """每条目六要素（谁/何时/改了什么/为什么/测试结果/发布状态）恒在。"""

    def test_every_record_has_six_fields(self):
        """全部条目（含轻量行）六键恒在；值缺失显式 None（行不省略）。"""
        self.seed()
        body = self.timeline("?since=0&limit=500")  # since=0 走六参流式路径（全量）
        self.assertEqual(20, body["count"], "20 行全部返回（无一被省略）")
        self.assertEqual(20, len(body["records"]))
        for rec in body["records"]:
            for key in ("who", "when", "what", "why", "test", "publish"):
                self.assertIn(key, rec, "六要素键恒在：%s" % key)

    def test_light_row_fields_null_not_dropped(self):
        """轻量行（无 record/testResults/publish/note）→ why/test/publish
        显式 None 且行仍在结果中（不省略）。"""
        self.seed()
        body = self.timeline("?op=validate&limit=500")
        self.assertEqual(4, body["count"], "轻量 validate 行不因缺字段被省略")
        for rec in body["records"]:
            self.assertIsNone(rec["why"], "无 note → why 显式 None")
            self.assertIsNone(rec["test"], "无 testResults → test 显式 None")
            self.assertIsNone(rec["publish"], "无 publish → publish 显式 None")
            self.assertTrue(rec["what"], "what（改了什么）恒有 kind 值")

    def test_six_fields_carry_values_when_present(self):
        """要素值在场如实：why=releaseMeta.note；test=passed；publish=version。"""
        self.seed()
        body = self.timeline("?since=0&limit=500")
        by_when = {rec["when"]: rec for rec in body["records"]}
        self.assertEqual("首发版本说明", by_when[T0 + 15]["why"], "why←note")
        full = by_when[T0 + 8]
        self.assertEqual({"passed": True}, full["test"], "test←testResults.passed")
        self.assertEqual({"version": "1.2.3"}, full["publish"], "publish←version")

    def test_real_pipeline_six_fields(self):
        """真实管线行六要素：run_tests 镜像行 test 在场；publish 后
        gate.result 镜像行 publish/why（发布说明）在场。"""
        self.run_pipeline()
        changed = self.timeline("?definition_id=%s&op=definition.changed&limit=500"
                                % self.def_id)
        tested = changed["records"][-1]  # run_tests 后 definition.changed 镜像
        self.assertEqual({"passed": True}, tested["test"], "测试结果要素在场")
        gate = self.timeline("?definition_id=%s&op=gate.result&limit=500"
                             % self.def_id)
        self.assertTrue(gate["records"], "publish 后 gate.result 留痕")
        published = gate["records"][-1]
        self.assertEqual({"version": "1.0.0"}, published["publish"], "发布状态要素")
        self.assertEqual("管线发布", published["why"], "why←发布说明")


# ==================== 判据 4：三类跳转目标可解析 ====================


class JumpTargetTests(H15Case):
    """跳转目标：定义版本（id＋rev）/生成产物（路径）/快照（id）。"""

    def test_jump_definition_with_rev(self):
        """定义版本目标：def_id＋rev 存在时非空。"""
        self.seed()
        body = self.timeline("?definition_id=strategies.delta&limit=500")
        jump = body["records"][0]["jump"]
        self.assertEqual({"id": "strategies.delta", "rev": 8},
                         jump["definition"], "def_id＋rev 解析自 payload.record")

    def test_jump_artifact_targets_resolvable(self):
        """生成产物目标：baseDir＋targets 路径非空。"""
        self.seed()
        body = self.timeline("?definition_id=strategies.delta&limit=500")
        artifact = body["records"][0]["jump"]["artifact"]
        self.assertEqual("artifacts/strategies/delta", artifact["baseDir"])
        self.assertEqual(
            "artifacts/strategies/delta/headless.py",
            artifact["targets"]["headless-script"], "产物路径可解析")

    def test_jump_snapshot_id(self):
        """快照目标：payload.snapshot → 快照 id 非空；无载荷行如实 null。"""
        self.seed()
        body = self.timeline("?since=0&limit=500")
        by_when = {rec["when"]: rec for rec in body["records"]}
        self.assertEqual("snap-h15-001", by_when[T0 + 12]["jump"]["snapshot"],
                         "快照 id 解析自 payload.snapshot")
        self.assertIsNone(by_when[T0 + 11]["jump"]["snapshot"],
                          "无 snapshot 载荷行如实空")

    def test_jump_absent_is_null(self):
        """无关联行（无 subject/record/artifacts/snapshot）三类目标全 null。"""
        self.seed()
        body = self.timeline("?since=0&limit=500")
        by_when = {rec["when"]: rec for rec in body["records"]}
        bare = by_when[T0 + 18]["jump"]
        self.assertIsNone(bare["definition"], "无定义关联 → null")
        self.assertIsNone(bare["artifact"], "无产物载荷 → null")
        self.assertIsNone(bare["snapshot"], "无快照载荷 → null")

    def test_real_pipeline_jump_targets(self):
        """真实管线：publish 后 gate.result 镜像行三类目标与要素一致可解析。"""
        self.run_pipeline()
        gate = self.timeline("?definition_id=%s&op=gate.result&limit=500"
                             % self.def_id)
        self.assertTrue(gate["records"], "gate.result 留痕可过滤")
        rec = gate["records"][-1]
        jump = rec["jump"]
        self.assertEqual(self.def_id, jump["definition"]["id"], "def_id 目标")
        self.assertTrue(jump["definition"]["rev"], "rev 目标在场")
        self.assertTrue(jump["artifact"]["baseDir"], "产物基目录目标")
        self.assertEqual(["headless-script"], list(jump["artifact"]["targets"]),
                         "产物目标名集（generate 锁产物；真实摘要可无 path 键）")
        self.assertIsNone(jump["snapshot"], "无快照载荷行如实 null")


# ==================== 判据 5：UI string-level 锚（过滤栏＋六要素＋三类跳转） ====================


class UiAnchorTests(unittest.TestCase):
    """UI 锚：ops.js 五维筛选栏＋六要素渲染＋三类跳转函数；run.py 六参路由。"""

    @classmethod
    def setUpClass(cls):
        with open(OPS_PATH, encoding="utf-8") as handle:
            cls.ops = handle.read()
        with open(RUN_PATH, encoding="utf-8") as handle:
            cls.runpy = handle.read()

    def test_ui_filter_bar_five_dimensions(self):
        """五维筛选栏（doc D:202 时间/人/AI/统一体/操作类型）＋筛选/清除按钮。"""
        for control in ("since", "until", "actor", "ai", "definition_id", "op"):
            self.assertIn('data-ds-audit-filter="%s"' % control, self.ops,
                          "筛选控件 %s 在场" % control)
        self.assertIn('data-ds-bottom-btn="audit-filter-apply"', self.ops, "筛选按钮")
        self.assertIn('data-ds-bottom-btn="audit-filter-clear"', self.ops, "清除按钮")
        self.assertIn("dsAuditFilterHarvest", self.ops, "重渲染前抢救控件值")

    def test_ui_three_jump_handlers(self):
        """三类跳转处理函数（doc D:204）＋委托绑定＋落点。"""
        self.assertIn("function dsAuditJumpDefinition(", self.ops,
                      "定义版本跳转：检查器记录模式版本页")
        self.assertIn("dsInspOpenRecord(", self.ops, "定义跳转落点检查器")
        self.assertIn("function dsAuditJumpArtifact(", self.ops,
                      "生成产物跳转：生成产物页签")
        self.assertIn('dsBottomSetTab("artifacts")', self.ops, "产物跳转落点页签")
        self.assertIn("function dsAuditJumpSnapshot(", self.ops, "快照跳转")
        self.assertIn('dsBottomSetTab("snapshots")', self.ops, "快照跳转落点页签")
        self.assertIn('closest("[data-ds-audit-jump]")', self.ops, "跳转点击委托")
        for act in ("definition", "artifact", "snapshot"):
            self.assertIn('data-ds-audit-jump="%s"' % act, self.ops,
                          "跳转按钮 %s 渲染" % act)

    def test_ui_six_field_labels(self):
        """六要素渲染锚（doc D:203：谁/何时/改了什么/为什么/测试结果/发布状态）。"""
        for label in ("谁 ", "为什么 ", "测试结果 ", "发布状态 "):
            self.assertIn(label, self.ops, "要素标签「%s」渲染在场" % label)
        self.assertIn("entry.when", self.ops, "何时要素（when 字段）")
        self.assertIn("entry.what", self.ops, "改了什么要素（what/kind 字段）")
        self.assertIn("entry.when || entry.ts", self.ops,
                      "何时要素两路径回退（timeline when／legacy ts）")

    def test_ui_query_builder_six_params(self):
        """查询构造六参（非空才拼；无参保持既有全量应答）。"""
        for param in ("since", "until", "actor",
                      "definition_id", "op"):
            self.assertIn('"&' + param + '="', self.ops,
                          "查询参数 %s 拼接在场" % param)
        self.assertIn('"&ai=true"', self.ops, "AI 开关参数拼接在场")
        self.assertIn("encodeURIComponent", self.ops, "参数 URL 编码")

    def test_runpy_six_params_route_and_stream(self):
        """后端锚：六参解析＋audit_timeline 流式过滤＋_audit_ts 归一。"""
        for param in ("since", "until", "actor", "ai", "definition_id", "op"):
            self.assertIn('_audit_param("%s")' % param, self.runpy,
                          "REST 参数 %s 解析" % param)
        self.assertIn("def audit_timeline(", self.runpy, "流式过滤方法")
        self.assertIn("def _audit_ts(", self.runpy, "时间参数归一")
        self.assertIn("fromisoformat", self.runpy, "ISO 8601 解析")
        self.assertIn('_AUDIT_AI_PREFIX = "ai_"', self.runpy, "AI 来源口径常量")
        self.assertIn("audit_timeline(", self.runpy, "REST 分派到时间线过滤")


if __name__ == "__main__":
    unittest.main()
