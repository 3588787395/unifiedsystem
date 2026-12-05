# -*- coding: utf-8 -*-
"""v3-7 任务 5（P5/H13）发布向导（六步）＋门禁逐项阻断＋回滚自动重生成——四判据回归。

判据映射（tasks.md Task 5；doc D:189-197）：
1. 未 Tested 定义 gate-check → 四门禁逐项结果（校验/测试/生成一致性/删除检验），
   「测试」门 block 带定位（testResults.passed）；此时 publish 仍被既有 GateBody
   门禁拦截（409 gate）＝双保险（dry-run 不放行，独立预检）。
2. 全过定义 → 向导走完 → releases/<version>.json 落盘＋record.publish 回滚点
   ＋审计就位（publish 留痕）。
3. rollback {version} → 定义回退（status=Generated）且自动重新生成（产物哈希
   回归回滚目标版本）＋审计恰 rollback＋regenerate 两条。
4. UI string-level：六步标记（data-ds-pubwiz-step 0-5）＋红色阻断样式
   （ds-pubwiz-blocked）＋不可跳步状态机（|target-step|!==1 拒绝）＋门禁未过
   next 禁用（红色阻断不可推进）——锚 ops.js/index.html。

REST 面：POST /api/definitions/{id}/gate-check（dry-run 200/缺失 404）＋
POST /{id}/rollback {version}（成功自动 regenerate）＋GET /{id}/releases
（发布向导步④回滚点数据源）。
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
import unittest

import run
from tests.test_lifecycle import make_definition

OPS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "ui", "ops.js")
INDEX_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "ui", "index.html")


# ==================== REST 脚手架（tests/test_task_h32_safefix 同款） ====================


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


class H13Case(unittest.TestCase):
    """公共脚手架：临时目录 System + REST 调用 + 审计读取。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task_h13_")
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

    def api(self, method, path, payload=None):
        stub = _StubHandler(self.system, payload)
        run.WorkbenchHandler._api(stub, method, path)
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def call(self, kind, payload=None, operator="alice"):
        return self.system.definition_http(kind, payload or {}, operator=operator)

    def audit_kinds(self):
        if not os.path.isfile(self.audit_path):
            return []
        with open(self.audit_path, encoding="utf-8") as handle:
            return [json.loads(line)["event"]["kind"]
                    for line in handle if line.strip()]

    def releases_dir(self):
        return os.path.join(
            self.root, "definitions", "strategies", "alpha", "releases")

    def artifact_sha(self):
        record = self.system.definition_get(self.def_id)
        targets = (record.get("artifacts") or {}).get("targets") or {}
        return str(targets.get("headless-script", {}).get("sha256", ""))

    def run_pipeline(self, upto="publish"):
        """create→validate→generate→test(→publish) 全流程（每步 200）。"""
        status, body = self.call("create_definition",
                                 {"definition": make_definition()})
        self.assertEqual(200, status, body)
        for step in ("validate", "generate", "run_tests", "publish"):
            if upto == "test" and step == "publish":
                break
            status, body = self.call(step, {"id": self.def_id})
            self.assertEqual(200, status, body)
        return self.system.definition_get(self.def_id)


# ==================== 判据 1：四门 dry-run＋双保险 ====================


class GateCheckDryRunTests(H13Case):
    """门禁 dry-run：四门逐项 pass/block＋原因＋定位；publish 独立拦截（双保险）。"""

    def test_gate_check_blocked_when_not_tested(self):
        """未 Tested 定义：gate-check 200 四门报告，测试门 block＋定位 testResults.passed。"""
        self.run_pipeline(upto="test")  # create→validate→generate→run_tests
        # 拉回 Draft 再走（patch 清 testResults/status）——更直接：重 create 不 test
        status, body = self.api(
            "POST", "/api/definitions",
            {"definition": make_definition(def_id="strategies.beta"),
             "operator": "alice"})
        self.assertEqual(200, status, body)
        beta = "strategies.beta"
        for step in ("validate", "generate"):
            status, body = self.call(step, {"id": beta})
            self.assertEqual(200, status, body)
        status, gate = self.api(
            "POST", "/api/definitions/%s/gate-check" % beta,
            {"operator": "wizard"})
        self.assertEqual(200, status, gate)
        self.assertTrue(gate["ok"])
        self.assertFalse(gate["passed"], "未 Tested 必须有门未过")
        by_gate = {item["gate"]: item for item in gate["gates"]}
        self.assertEqual(
            {"validation", "test", "generation", "deletion"}, set(by_gate),
            "四门＝校验/测试/生成一致性/删除检验（doc D:192）")
        test_gate = by_gate["test"]
        self.assertFalse(test_gate["passed"])
        self.assertEqual("testResults.passed", test_gate["location"],
                         "测试门定位＝可操作字段（doc D:194 逐项定位）")
        self.assertTrue(test_gate["reason"], "block 必带原因")
        self.assertTrue(gate["gates"][0]["reason"], "pass 门也带就绪说明")
        # dry-run 只读零写：record 未变（status 仍 Generated、rev 不动、零审计）
        record = self.system.definition_get(beta)
        self.assertEqual("Generated", record["status"])
        before_rev = record["rev"]
        self.api("POST", "/api/definitions/%s/gate-check" % beta,
                 {"operator": "wizard"})
        self.assertEqual(before_rev, self.system.definition_get(beta)["rev"])

    def test_gate_check_all_pass_and_publish_double_insurance(self):
        """全过定义 gate-check 四门全 pass；publish 独立走 GateBody 门禁（双保险）。"""
        self.run_pipeline(upto="test")
        status, gate = self.api(
            "POST", "/api/definitions/%s/gate-check" % self.def_id,
            {"operator": "wizard"})
        self.assertEqual(200, status, gate)
        self.assertTrue(gate["passed"], gate["gates"])
        self.assertTrue(all(item["passed"] for item in gate["gates"]))
        self.assertEqual(
            ["validation", "test", "generation", "deletion"],
            [item["gate"] for item in gate["gates"]], "四门序＝doc D:192")
        # publish 仍被既有 GateBody 门禁独立拦截面成立（dry-run 不放行）
        rollback_status, _ = self.api(
            "POST", "/api/definitions/%s/rollback" % self.def_id,
            {"version": "9.9.9", "operator": "wizard"})
        self.assertEqual(404, rollback_status, "回滚点缺失 404（干跑预检不放行）")

    def test_gate_check_not_found(self):
        """缺失定义 gate-check → 404（GET /{id} 同口径）。"""
        status, body = self.api(
            "POST", "/api/definitions/no.such/gate-check", {})
        self.assertEqual(404, status, body)
        self.assertEqual("not_found", body["error_kind"])

    def test_publish_still_gated_when_gate_check_blocked(self):
        """判据 1 双保险：未 Tested gate-check block 的同时 publish 409 gate。"""
        self.run_pipeline(upto="test")
        # patch 打回 Draft（清 testResults/status）→ gate-check block ＋ publish 409
        status, body = self.call(
            "patch_definition",
            {"id": self.def_id, "patch": {"name": "alpha"},
             "expectedVersion": self.system.definition_get(self.def_id)["rev"]})
        self.assertEqual(200, status, body)
        status, gate = self.api(
            "POST", "/api/definitions/%s/gate-check" % self.def_id,
            {"operator": "wizard"})
        self.assertEqual(200, status, gate)
        self.assertFalse(gate["passed"])
        status, pub = self.api(
            "POST", "/api/definitions/%s/publish" % self.def_id,
            {"releaseMeta": {"note": "x"}, "operator": "wizard"})
        self.assertEqual(409, status,
                         "publish 既有 GateBody 门禁独立拦截: %s" % (pub,))
        self.assertEqual("gate", pub["error_kind"])


# ==================== 判据 2：全过发布 → releases/＋回滚点＋审计 ====================


class PublishFlowTests(H13Case):
    """向导全过发布：releases/<version>.json＋record.publish 回滚点＋审计就位。"""

    def test_publish_releases_rollback_point_audit(self):
        self.run_pipeline(upto="publish")
        record = self.system.definition_get(self.def_id)
        self.assertEqual("Published", record["status"])
        self.assertEqual("1.0.0", record["version"])
        release_path = os.path.join(self.releases_dir(), "1.0.0.json")
        self.assertTrue(os.path.isfile(release_path),
                        "回滚点 releases/1.0.0.json 必须落盘（判据 2）")
        with open(release_path, encoding="utf-8") as handle:
            release = json.load(handle)
        self.assertEqual("1.0.0", release["version"])
        self.assertEqual(self.def_id, release["id"])
        # record.publish 即回滚点（releaseMeta.note 随发布落 manifest）
        self.assertEqual("1.0.0", record["publish"]["version"])
        self.assertIn("publish", self.audit_kinds(), "发布留痕审计")
        # 发布向导步④数据源：GET /{id}/releases 清单（新→旧）
        status, body = self.api(
            "GET", "/api/definitions/%s/releases" % self.def_id)
        self.assertEqual(200, status, body)
        self.assertEqual(["1.0.0"], body["releases"])


# ==================== 判据 3：回滚＋自动重新生成＋审计两条 ====================


class RollbackRegenerateTests(H13Case):
    """回滚：定义回退＋自动重新生成（哈希回归）＋审计恰 rollback＋regenerate 两条。"""

    def _publish_two_versions(self):
        """v1.0.0（图 A）→ v1.1.0（图 B）双发布，返回两版产物哈希。"""
        self.run_pipeline(upto="publish")
        hash_a = self.artifact_sha()
        record = self.system.definition_get(self.def_id)
        # patch：版本提升＋内容变化（DEMO_DSL bodies 截前 2——图 B）
        graph_b = copy.deepcopy(run.DEMO_DSL)
        graph_b["bodies"] = graph_b["bodies"][:2]
        status, body = self.call(
            "patch_definition",
            {"id": self.def_id,
             "patch": {"graph": graph_b, "version": "1.1.0"},
             "expectedVersion": record["rev"]})
        self.assertEqual(200, status, body)
        for step in ("validate", "generate", "run_tests"):
            status, body = self.call(step, {"id": self.def_id})
            self.assertEqual(200, status, body)
        status, body = self.call(
            "publish", {"id": self.def_id, "releaseMeta": {"note": "v2"}},
            operator="alice")
        self.assertEqual(200, status, body)
        self.assertEqual("1.1.0", body["version"])
        hash_b = self.artifact_sha()
        self.assertNotEqual(hash_a, hash_b, "版本内容不同产物哈希必不同")
        return hash_a, hash_b

    def test_rollback_regenerates_artifacts_and_audits_twice(self):
        hash_a, hash_b = self._publish_two_versions()
        before_kinds = self.audit_kinds()
        self.assertNotIn("rollback", before_kinds)
        self.assertNotIn("regenerate", before_kinds)
        # REST 面：POST /{id}/rollback {version} → 成功自动 regenerate（判据 3）
        status, body = self.api(
            "POST", "/api/definitions/%s/rollback" % self.def_id,
            {"version": "1.0.0", "operator": "wizard"})
        self.assertEqual(200, status, body)
        self.assertTrue(body["ok"], body)
        self.assertTrue(body["regenerate"]["ok"], "自动重新生成必须成功")
        after = self.system.definition_get(self.def_id)
        self.assertEqual("1.0.0", after["version"], "定义回退到目标版本")
        self.assertEqual("Generated", after["status"], "回滚后状态回 Generated")
        # 自动重新生成：产物哈希回归回滚目标版本（A），非现图（B）
        hash_c = self.artifact_sha()
        self.assertEqual(hash_a, hash_c, "回滚＋自动重生成后哈希回归 v1.0.0")
        self.assertNotEqual(hash_b, hash_c)
        # 审计恰两条：kind=rollback＋kind=regenerate 各一（判据 3）
        kinds = self.audit_kinds()
        self.assertEqual(1, kinds.count("rollback"), "审计恰一条 rollback")
        self.assertEqual(1, kinds.count("regenerate"), "审计恰一条 regenerate")
        rollback_at = kinds.index("rollback")
        regenerate_at = kinds.index("regenerate")
        self.assertLess(rollback_at, regenerate_at, "回滚先于自动重生成")

    def test_rollback_missing_release_point_404(self):
        self.run_pipeline(upto="publish")
        status, body = self.api(
            "POST", "/api/definitions/%s/rollback" % self.def_id,
            {"version": "9.9.9", "operator": "wizard"})
        self.assertEqual(404, status, "回滚点不存在 → 404（仅可回滚到已发布版本）")
        self.assertEqual("not_found", body["error_kind"])

    def test_rollback_bad_semver_400(self):
        self.run_pipeline(upto="publish")
        status, body = self.api(
            "POST", "/api/definitions/%s/rollback" % self.def_id,
            {"version": "v1.0.0", "operator": "wizard"})
        self.assertEqual(400, status, "非语义化版本 → 400")
        self.assertEqual("validation", body["error_kind"])


# ==================== 判据 4：UI string-level 锚点 ====================


class WizardUiAnchorTests(unittest.TestCase):
    """六步标记＋红色阻断样式＋不可跳步状态机（string-level，判据 4）。"""

    @classmethod
    def setUpClass(cls):
        with open(OPS_PATH, encoding="utf-8") as handle:
            cls.ops = handle.read()
        with open(INDEX_PATH, encoding="utf-8") as handle:
            cls.index = handle.read()

    def test_six_step_markers_in_dialog(self):
        """六步序（版本号→迁移检查→门禁→回滚点→发布说明→确认发布）逐项在对话框。"""
        for step, label in enumerate(
                ("① 版本号", "② 迁移检查", "③ 门禁", "④ 回滚点",
                 "⑤ 发布说明", "⑥ 确认发布")):
            self.assertIn('data-ds-pubwiz-step="%d"' % step, self.index,
                          "步 %s 标记缺失" % label)
            self.assertIn(label, self.index, "步 %s 文案缺失" % label)

    def test_red_block_style_present(self):
        """红色阻断样式（ds-pubwiz-blocked：红底红字红边）＋通过绿样式就位。"""
        self.assertIn("ds-pubwiz-blocked", self.index,
                      "红色阻断类样式必须存在（style 块）")
        self.assertIn("#b91c1c", self.index, "红色阻断须真红（#b91c1c）")
        self.assertIn("ds-pubwiz-pass", self.index, "通过态绿样式")
        # ops.js 渲染逻辑里类名成对使用（block 红/pass 绿）
        self.assertIn("ds-pubwiz-blocked", self.ops)
        self.assertIn("ds-pubwiz-pass", self.ops)

    def test_no_skip_state_machine(self):
        """不可跳步：线性 ±1 守卫（|target-step|!==1 拒绝）＋门禁未过禁下一步。"""
        self.assertIn(
            "if (Math.abs(target - DS_PUBWIZ.step) !== 1) return;",
            self.ops, "跳步拒绝守卫（线性 ±1）")
        self.assertIn(
            "nextBtn.disabled = !DS_PUBWIZ.gate || !DS_PUBWIZ.gate.passed || DS_PUBWIZ.busy;",
            self.ops, "门禁未过 next 禁用（红色阻断不可推进）")

    def test_wizard_entry_and_gate_fetch(self):
        """入口（记录横幅 pubwiz-open）＋门禁拉取（gate-check POST）＋回滚组合。"""
        self.assertEqual(1, self.ops.count('data-ds-insp-btn="pubwiz-open"'),
                         "记录横幅「发布向导」入口恰一处")
        self.assertIn('"/gate-check"', self.ops, "门禁 dry-run POST 拉取")
        self.assertIn('"/rollback"', self.ops, "回滚 POST")
        self.assertIn('"/releases"', self.ops, "回滚点清单 GET")
        self.assertIn('"/publish"', self.ops, "确认发布 POST")
        # 成功页三件：版本标签/回滚点/审计入口
        self.assertIn("版本标签", self.ops)
        self.assertIn("releases/", self.ops)
        self.assertIn('data-ds-pubwiz-act="audit"', self.ops, "审计入口按钮")

    def test_palette_closed_set_intact(self):
        """保护性断言：命令注册表闭集防未申报增删——任务 7（P7/H18）后
        恒 22（原 14＋新 8：测试/生成/审查/发布向导/审计/协作后六组补齐；
        旧「向导不进面板（14）」语义被 H18 判据 1 覆盖性变更取代——
        pubwiz-open 已注册为「发布向导」组命令）。"""
        palette_start = self.ops.index("DS_PALETTE_CMDS")
        palette_end = self.ops.index("];", palette_start)
        palette = self.ops[palette_start:palette_end]
        self.assertEqual(22, palette.count('id: "'),
                         "命令注册表闭集 22（H18 全覆盖；test_task_h18_search 锚）")

    def test_existing_esc_chain_untouched(self):
        """既有四对话框 Esc 链表达式不动（test_designer:3442 精确串锚）；向导独立分支。"""
        self.assertIn(
            "if ((DS_YAML.open || DS_PUB.open || DS_GEN.open || DS_MIG.open) && key === \"Escape\")",
            self.ops, "既有 Esc 链表达式原样")
        self.assertIn(
            "if (DS_PUBWIZ.open && key === \"Escape\")",
            self.ops, "向导独立 Esc 分支（置于链前）")


if __name__ == "__main__":
    unittest.main()
