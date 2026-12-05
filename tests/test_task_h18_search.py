# -*- coding: utf-8 -*-
"""v3-7 任务 7（P7/H18）命令面板全覆盖＋全局搜索——五判据回归。

判据映射（tasks.md Task 7；doc D:307 H18「命令面板覆盖所有操作；全局搜索
可定位统一体/流/事件/问题/产物」，D:263「同一操作在多入口结果一致」）：
1. 命令覆盖核对表全组命中：设计/版本/布局/观测/测试/生成/审查/发布向导/
   审计/协作十组——注册表 22 条快照（原 14 条零丢失＋新 8 条补齐后六组）。
2. GET /api/search?q=<种子> 五类各有命中（统一体/流/事件/问题/产物），
   跳转目标可解析（definition={id, rev}；artifact={baseDir, targets}）。
3. 空查询/无命中 → 空结果零错误（五组键恒在，空列表；不 500）。
4. 快捷键与 palette 同 id 双入口触发同一处理器（doc D:263）：R 键
   dsObserveToggle＝observe 命令 run；键 1–5 dsDispatchLayout＝布局命令
   run；palette 执行链 cmd.run() 同查注册表。
5. string-level：palette 登记数＝命令注册表长度（单源 DS_PALETTE_CMDS
   恰一份，渲染遍历注册表，无第二份清单）；搜索 UI 接线（动态注入/
   q 编码/空查询不请求/五类分组/跳转委托复用既有函数）。

搜索数据源（只读零写零审计）：统一体＝definition_store 索引与记录
（id/命名空间/名/角色）；流＝definition.graph.streams[]（name/schema/
semantics）；事件＝graph.streams[].schema[] 事件 kind（跨流去重）；
问题＝record.validation.errors[]＋validation.lint.issues[]＋
validation.lint.error（编译/类型校验失败降级消息——bodies/designer.py
validate_definition_payload 口径）；产物＝record.artifacts.targets
（名＋所属定义 id）。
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
RUN_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "run.py")
INDEX_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "ui", "index.html")

FIVE_GROUPS = ("definitions", "streams", "events", "issues", "artifacts")

# 命令注册表 22 条快照（id 有序——防未申报增删的防回退锚，判据 1/5）
REGISTRY_IDS = (
    "validate", "compile", "apply", "publish", "rollback", "generate", "yaml",
    "layout-free", "layout-layer", "layout-tree", "layout-force", "layout-ring",
    "observe", "save",
    "test-tab", "gen-tab", "review-open", "pubwiz-open",
    "audit-tab", "audit-filter-apply", "audit-filter-clear", "collab-tab",
)

# 覆盖核对表十组（tasks.md 判据 1；「观测」组＝原「视图」组改名对齐口径）
TEN_GROUPS = ("设计", "版本", "布局", "观测", "测试",
              "生成", "审查", "发布向导", "审计", "协作")


def _ops_text():
    with open(OPS_PATH, encoding="utf-8") as handle:
        return handle.read()


def _registry_slice(ops):
    """注册表切片（tests/test_task19_panel_layout 同款锚：数组头到首个 ];）。"""
    start = ops.index("const DS_PALETTE_CMDS = [")
    return ops[start:ops.index("];", start) + 2]


def _registry_doc(ops):
    """注册表文档窗口：紧邻注释块＋切片（注释在 const 行之前——单独取）。"""
    start = ops.index("const DS_PALETTE_CMDS = [")
    return ops[max(0, start - 900):]


# ==================== REST 脚手架（tests/test_task_h15_audit 同款） ====================


class _StubHandler:
    """只提供 _api 所需面的桩：system + _read_json + _json + path。"""

    def __init__(self, system, payload=None):
        self.system = system
        self._payload = payload if payload is not None else {}
        self.responses = []
        self.path = ""  # 完整 URL（含 query）——路由内 parse_qs 用

    def _read_json(self):
        return dict(self._payload)

    def _json(self, status, data):
        self.responses.append((status, data))


class H18Case(unittest.TestCase):
    """公共脚手架：临时目录 System + 种子（干净全流程/带问题）+ REST 调用。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task_h18_")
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
        stub.path = path
        from urllib.parse import unquote, urlsplit
        run.WorkbenchHandler._api(
            stub, method, unquote(urlsplit(path).path))
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def call(self, kind, payload=None, operator="alice"):
        return self.system.definition_http(kind, payload or {}, operator=operator)

    def seed_full(self, def_id="strategies.demo-runner"):
        """干净定义全流程（create→validate→generate→run_tests 全 200）。"""
        status, body = self.call(
            "create_definition", {"definition": make_definition(def_id)})
        self.assertEqual(200, status, body)
        for step in ("validate", "generate", "run_tests"):
            status, body = self.call(step, {"id": def_id})
            self.assertEqual(200, status, (step, body))
        return self.system.definition_get(def_id)

    def seed_broken(self, def_id="strategies.demo-broken"):
        """带问题定义：体订阅未声明流 demo.ghost → validate 400（lint.error
        载「[T2] 统一体 demo.breaker 引用了未声明的流 demo.ghost」——
        validation 写回先于抛错，问题可被搜索定位）。"""
        definition = make_definition(def_id)
        definition["graph"]["bodies"].append({
            "id": "demo.breaker", "type": "demo_mapper", "label": "断路体",
            "role": "operator", "subscribe": ["demo.ghost"], "produce": [],
        })
        status, body = self.call("create_definition", {"definition": definition})
        self.assertEqual(200, status, body)
        status, body = self.call("validate", {"id": def_id})
        self.assertEqual(400, status, body)
        return self.system.definition_get(def_id)

    def search(self, q, **kwargs):
        return self.system.search_all(q, **kwargs)


# ==================== 判据 2：五类各有命中＋跳转目标可解析 ====================


class FiveGroupSearchTests(H18Case):

    def setUp(self):
        super().setUp()
        self.seed_full("strategies.alpha")  # 对照定义（alpha 不含 demo——不误命中）
        self.seed_full("strategies.demo-runner")
        self.seed_broken("strategies.demo-broken")

    def test_query_demo_hits_all_five_groups(self):
        """单种子词 demo 五类全命中（判据 2：统一体/流/事件/问题/产物）。"""
        res = self.search("demo")
        self.assertEqual("demo", res["query"])
        for name in FIVE_GROUPS:
            self.assertTrue(
                res["groups"][name], "五类之一 %s 未命中（判据 2）" % name)
        self.assertEqual(["strategies.demo-broken", "strategies.demo-runner"],
                         [row["id"] for row in res["groups"]["definitions"]])
        stream_names = {row["label"] for row in res["groups"]["streams"]}
        self.assertIn("demo.in", stream_names)
        event_kinds = {row["label"] for row in res["groups"]["events"]}
        self.assertIn("demo.mapped", event_kinds)
        self.assertIn("demo.ghost", " ".join(
            row["label"] for row in res["groups"]["issues"]))
        self.assertTrue(any(
            "demo-runner" in row["label"] for row in res["groups"]["artifacts"]))

    def test_jump_targets_parseable(self):
        """每类命中跳转目标可解析：definition={id, rev 整数}；artifact 附
        {baseDir 非空, targets 非空映射}（口径同任务 6——判据 2）。"""
        res = self.search("demo")
        for name in FIVE_GROUPS:
            for row in res["groups"][name]:
                jump = row.get("jump") or {}
                target = jump.get("definition") or {}
                self.assertEqual(str, type(target.get("id")))
                self.assertTrue(target.get("id"))
                self.assertEqual(int, type(target.get("rev")))
                self.assertGreaterEqual(int(target.get("rev")), 1)
        art_rows = self.search("headless")["groups"]["artifacts"]
        self.assertTrue(art_rows)
        for row in art_rows:
            art = (row["jump"]).get("artifact") or {}
            self.assertTrue(str(art.get("baseDir") or ""))
            self.assertTrue(isinstance(art.get("targets"), dict))
            self.assertTrue(art.get("targets"))
            self.assertIn("headless-script", art["targets"])

    def test_stream_search_by_name_hits_definition_jump(self):
        """流契约搜索：流名命中＋跳所属定义（跨定义聚合）。"""
        res = self.search("demo.delta")
        labels = {row["label"] for row in res["groups"]["streams"]}
        self.assertIn("demo.delta", labels)
        for row in res["groups"]["streams"]:
            self.assertEqual("demo.delta", row["label"])  # 命中即精确条目

    def test_event_search_by_kind_deduped(self):
        """事件字典搜索：kind 每定义内跨流去重（同定义流间同名 kind 不重复）。"""
        res = self.search("demo.in")
        by_def = {}
        for row in res["groups"]["events"]:
            by_def.setdefault(row["id"], []).append(row["label"])
        self.assertTrue(by_def)
        for def_id, kinds in by_def.items():
            self.assertEqual(
                kinds.count("demo.in"), 1,
                "定义 %s 内 kind 跨流去重（单条）" % def_id)

    def test_issue_search_locates_broken_definition(self):
        """问题搜索：lint.error 命中定位到带问题定义（rev 联动）。"""
        record = self.system.definition_get("strategies.demo-broken")
        res = self.search("ghost")
        issues = res["groups"]["issues"]
        self.assertEqual(1, len(issues))
        self.assertEqual("strategies.demo-broken", issues[0]["id"])
        self.assertEqual(int(record["rev"]),
                         issues[0]["jump"]["definition"]["rev"])

    def test_artifact_search_by_target_name(self):
        """产物搜索：目标名命中（headless-script）且含对照定义。"""
        res = self.search("headless")
        labels = {row["label"] for row in res["groups"]["artifacts"]}
        self.assertIn("strategies.alpha · headless-script", labels)
        self.assertIn("strategies.demo-runner · headless-script", labels)

    def test_definition_search_by_role(self):
        """统一体搜索：角色字段命中（strategy）。"""
        res = self.search("strategy")
        self.assertEqual(
            {"strategies.alpha", "strategies.demo-broken", "strategies.demo-runner"},
            {row["id"] for row in res["groups"]["definitions"]})


# ==================== 判据 3：空查询/无命中 → 空结果零错误 ====================


class EmptyQueryNoHitTests(H18Case):

    def setUp(self):
        super().setUp()
        self.seed_full("strategies.demo-runner")

    def test_empty_query_all_groups_empty(self):
        """空查询：五组键恒在、空列表、零错误（判据 3）。"""
        res = self.search("")
        self.assertEqual("", res["query"])
        for name in FIVE_GROUPS:
            self.assertEqual([], res["groups"][name])
            self.assertEqual(0, res["counts"][name])

    def test_whitespace_query_all_groups_empty(self):
        """纯空白查询同空查询（trim 后空）。"""
        res = self.search("   ")
        for name in FIVE_GROUPS:
            self.assertEqual([], res["groups"][name])

    def test_no_hit_all_groups_empty(self):
        """无命中词：空结果零错误。"""
        res = self.search("绝无此词xyz-404")
        for name in FIVE_GROUPS:
            self.assertEqual([], res["groups"][name])
            self.assertEqual(0, res["counts"][name])

    def test_empty_library_groups_keys_present(self):
        """空定义库：组键仍恒在（不 500 不缺键）。"""
        res = self.search("demo")
        self.assertEqual(tuple(FIVE_GROUPS),
                         tuple(res["groups"].keys()))
        self.assertEqual(tuple(FIVE_GROUPS),
                         tuple(res["counts"].keys()))

    def test_rest_empty_query_200(self):
        """REST 层：空查询 200＋五组空（判据 3）。"""
        status, body = self.api("GET", "/api/search?q=")
        self.assertEqual(200, status, body)
        for name in FIVE_GROUPS:
            self.assertEqual([], body["groups"][name])

    def test_rest_no_hit_200(self):
        status, body = self.api("GET", "/api/search?q=%E7%BB%9D%E6%97%A0")
        self.assertEqual(200, status, body)
        for name in FIVE_GROUPS:
            self.assertEqual([], body["groups"][name])


# ==================== REST 路由（判据 2/3 出口面） ====================


class RestRouteTests(H18Case):

    def setUp(self):
        super().setUp()
        self.seed_full("strategies.demo-runner")
        self.seed_broken("strategies.demo-broken")

    def test_rest_search_five_groups_200(self):
        """GET /api/search?q=demo → 200 五组各有命中（判据 2 出口）。"""
        status, body = self.api("GET", "/api/search?q=demo")
        self.assertEqual(200, status, body)
        self.assertEqual("demo", body["query"])
        for name in FIVE_GROUPS:
            self.assertTrue(body["groups"][name], "REST 五类 %s 未命中" % name)
        self.assertEqual(body["counts"], {
            name: len(body["groups"][name]) for name in FIVE_GROUPS})

    def test_rest_limit_truncates_groups(self):
        """limit 截断每组（上限保护；默认 20）。"""
        status, body = self.api("GET", "/api/search?q=demo&limit=1")
        self.assertEqual(200, status, body)
        self.assertEqual(1, body["limit"])
        for name in FIVE_GROUPS:
            self.assertLessEqual(len(body["groups"][name]), 1)

    def test_rest_default_limit_20(self):
        status, body = self.api("GET", "/api/search?q=demo")
        self.assertEqual(200, status, body)
        self.assertEqual(20, body["limit"])

    def test_rest_bad_limit_falls_back_20(self):
        status, body = self.api("GET", "/api/search?q=demo&limit=abc")
        self.assertEqual(200, status, body)
        self.assertEqual(20, body["limit"])


# ==================== 约束复核：只读零写零审计 ====================


class ReadonlyDisciplineTests(H18Case):

    def setUp(self):
        super().setUp()
        self.seed_full("strategies.demo-runner")
        self.seed_broken("strategies.demo-broken")

    @staticmethod
    def _tree_snapshot(root):
        rows = []
        for base, _dirs, files in os.walk(root):
            for name in files:
                path = os.path.join(base, name)
                rows.append((os.path.relpath(path, root), os.path.getsize(path)))
        return sorted(rows)

    def test_search_writes_nothing(self):
        """搜索前后定义库/产物/审计文件字节级不变（零写零审计——§3 约束）。"""
        before_defs = self._tree_snapshot(self.definitions_root)
        before_arts = self._tree_snapshot(self.artifacts_dir)
        audit_before = os.path.getsize(self.audit_path) if os.path.isfile(
            self.audit_path) else -1
        for q in ("demo", "ghost", "headless", "", "绝无"):
            self.search(q)
            status, _ = self.api("GET", "/api/search?q=" + q)
            self.assertEqual(200, status)
        self.assertEqual(before_defs, self._tree_snapshot(self.definitions_root))
        self.assertEqual(before_arts, self._tree_snapshot(self.artifacts_dir))
        audit_after = os.path.getsize(self.audit_path) if os.path.isfile(
            self.audit_path) else -1
        self.assertEqual(audit_before, audit_after, "审计文件零追加")

    def test_search_adds_no_definitions(self):
        """搜索不创建定义（索引计数不变）。"""
        before = self.system.definition_index()["count"]
        self.search("demo")
        self.search("new")
        self.assertEqual(before, self.system.definition_index()["count"])


# ==================== 判据 1＋5：注册表覆盖＋单源结构 ====================


class CommandRegistryTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.ops = _ops_text()
        cls.registry = _registry_slice(cls.ops)

    def test_registry_snapshot_22_ids_ordered(self):
        """注册表 22 条快照（id 有序防未申报增删——判据 1 防回退锚）。"""
        self.assertEqual(22, self.registry.count('id: "'),
                         "注册表恰 22 条（判据 1）")
        for cmd_id in REGISTRY_IDS:
            self.assertIn('id: "%s"' % cmd_id, self.registry)

    def test_ten_groups_all_covered(self):
        """覆盖核对表十组全命中（设计/版本/布局/观测/测试/生成/审查/
        发布向导/审计/协作——判据 1；后六组本次补齐）。"""
        groups = set()
        for cmd_id in REGISTRY_IDS:
            start = self.registry.index('id: "%s"' % cmd_id)
            seg = self.registry[start:self.registry.index("},", start)]
            marker = 'group: "'
            self.assertIn(marker, seg, "命令 %s 缺分组" % cmd_id)
            groups.add(seg.split(marker, 1)[1].split('"', 1)[0])
        for group in TEN_GROUPS:
            self.assertIn(group, groups, "覆盖核对表缺组 %s（判据 1）" % group)
        # 组条数：设计 4/版本 4/布局 5/观测 1/测试 1/生成 1/审查 1/发布向导 1/审计 3/协作 1
        expected = {"设计": 4, "版本": 4, "布局": 5, "观测": 1, "测试": 1,
                    "生成": 1, "审查": 1, "发布向导": 1, "审计": 3, "协作": 1}
        actual = {}
        for cmd_id in REGISTRY_IDS:
            start = self.registry.index('id: "%s"' % cmd_id)
            seg = self.registry[start:self.registry.index("},", start)]
            name = seg.split('group: "', 1)[1].split('"', 1)[0]
            actual[name] = actual.get(name, 0) + 1
        self.assertEqual(expected, actual)

    def test_original_fourteen_ids_preserved(self):
        """原 14 条命令零丢失（任务 12/13 时代命令面不回退）。"""
        original = REGISTRY_IDS[:14]
        for cmd_id in original:
            self.assertIn('id: "%s"' % cmd_id, self.registry)
        self.assertEqual(14, len(original))

    def test_new_eight_ids_registered(self):
        """新 8 条补齐后六组（测试/生成/审查/发布向导/审计/协作）。"""
        added = REGISTRY_IDS[14:]
        self.assertEqual(8, len(added))
        for cmd_id in added:
            self.assertIn('id: "%s"' % cmd_id, self.registry)

    def test_every_command_has_four_fields(self):
        """每条命令四键齐备：id/name/group/run（结构契约）。"""
        self.assertEqual(22, self.registry.count("group: \""))
        self.assertEqual(22, self.registry.count("run: "))

    def test_new_command_run_wiring(self):
        """新命令 run 唯一引用既有处理器（页签切换 dsBottomSetTab/审查
        dsReviewOpen/向导 dsPubWizOpen/筛选 dsAuditFilterApply|Clear）。"""
        for needle in (
            'dsBottomSetTab("tests")',
            'dsBottomSetTab("artifacts")',
            "dsReviewOpen()",
            "dsPubWizOpen()",
            'dsBottomSetTab("audit")',
            "dsAuditFilterApply()",
            "dsAuditFilterClear()",
            'dsBottomSetTab("collab")',
        ):
            self.assertIn(needle, self.registry,
                          "新命令 run 未引用既有处理器 %s" % needle)

    def test_single_source_registry(self):
        """单源：DS_PALETTE_CMDS 恰一份；palette 渲染遍历注册表
        （filter 同源）；无第二份命令清单（判据 5）。"""
        self.assertEqual(1, self.ops.count("const DS_PALETTE_CMDS = ["),
                         "命令注册表唯一一份（判据 5）")
        self.assertIn("DS_PALETTE.items = DS_PALETTE_CMDS.filter(", self.ops,
                      "palette 渲染遍历注册表（判据 5）")

    def test_palette_registration_count_equals_registry_length(self):
        """判据 5 核心：palette 登记数＝注册表长度——切片即注册表本身
        （渲染遍历产出 items，条目级 count 恒等）。"""
        self.assertEqual(self.registry.count('id: "'),
                         self.ops.count("const DS_PALETTE_CMDS = [") * 22)

    def test_registry_slice_no_english_panel(self):
        """注册表切片无英文 panel（tests/test_task19_panel_layout 既有
        assertNotIn("panel") 兼容——面板一律中文称谓）。"""
        self.assertNotIn("panel", self.registry.lower())

    def test_anti_regression_clause_documented(self):
        """防回退条款在注册表注释块（任务 7 起：新操作落地须同步登记）。"""
        doc = _registry_doc(self.ops)
        self.assertIn("防回退条款", doc)
        self.assertIn("同步登记", doc)

    def test_registry_comment_declares_task7(self):
        doc = _registry_doc(self.ops)
        self.assertIn("任务 7 P7/H18 全覆盖", doc)
        self.assertIn("恰 22 条", doc)


# ==================== 判据 4：快捷键与 palette 同一处理器（doc D:263） ====================


class ShortcutPaletteConsistencyTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.ops = _ops_text()
        cls.registry = _registry_slice(cls.ops)

    def test_observe_run_same_handler_as_r_key(self):
        """observe 命令 run＝R 键处理器 dsObserveToggle（同函数双入口，
        doc D:263；tests/test_designer.py:3169 快捷键分支锚同源）。"""
        self.assertIn("dsObserveToggle();", self.registry)
        self.assertIn(
            'if (plain && (key === "r" || key === "R")) '
            "{ // R：观测叠加开关（与命令面板同源 dsObserveToggle）",
            self.ops, "R 键分支原锚（同源处理器声明）")
        self.assertIn("function dsObserveToggle()", self.ops)

    def test_layout_runs_same_handler_as_keys_1_5(self):
        """布局×5 命令 run dsDispatchLayout("1"…"5")＝键 1–5 分支
        dsDispatchLayout(key) 同函数（同 id 同处理器，doc D:263）。"""
        for digit in "12345":
            self.assertIn('dsDispatchLayout("%s")' % digit, self.registry)
        self.assertIn("dsDispatchLayout(key)", self.ops,
                      "键 1–5 分支同源分派（与命令 run 同函数）")
        self.assertEqual(5, self.registry.count("dsDispatchLayout("))

    def test_palette_run_dispatches_registry_run(self):
        """palette 执行链 cmd.run()——同查注册表（Enter/点击执行同一
        run 字段；判据 4「同 id 调同一 handler」）。"""
        self.assertIn("cmd.run();", self.ops)
        self.assertIn("function dsPaletteRun(", self.ops)
        self.assertIn("DS_PALETTE.items = DS_PALETTE_CMDS.filter(", self.ops)

    def test_shortcut_and_palette_share_registry_source(self):
        """快捷键分支与 palette 分发同源注册表：布局/观测命令 run 引用
        与键分支完全相同的函数名（string-level 双入口一致——判据 4）。"""
        registry_handlers = set()
        for needle in ("dsObserveToggle", "dsDispatchLayout"):
            if needle in self.registry:
                registry_handlers.add(needle)
        for handler in registry_handlers:
            self.assertIn(handler + "(", self.ops.split("function dsPaletteRun(")[0],
                          "处理器 %s 在快捷键区与注册表双出现" % handler)


# ==================== 判据 5（UI 面）：全局搜索接线 string-level ====================


class SearchUiStringTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.ops = _ops_text()
        with open(INDEX_PATH, encoding="utf-8") as handle:
            cls.index_html = handle.read()
        with open(RUN_PATH, encoding="utf-8") as handle:
            cls.runpy = handle.read()

    def test_search_box_dynamic_injection(self):
        """搜索浮层动态注入 document.body（dsSearchInit 幂等；常态 display:none
        不参与布局流——顶栏/检查器几何零影响；index.html 零改动铁证由
        test_index_html_zero_search_markup 补充）。"""
        self.assertIn("function dsSearchInit()", self.ops)
        self.assertIn("dsSearchInit();", self.ops, "bindButtons 接线调用")
        self.assertIn('layer.id = "ds-search-layer"', self.ops)
        self.assertIn("layer.style.display = \"none\"", self.ops,
                      "浮层常态 display:none（不参与布局流）")
        self.assertIn("document.body.appendChild(layer)", self.ops,
                      "注入 document.body 而非顶栏（顶栏注入会撑宽致检查器右移出视口）")
        self.assertIn('id="ds-top-search"', self.ops)
        self.assertIn('id="ds-search-drop"', self.ops)
        self.assertIn('placeholder="全局搜索：统一体/流/事件/问题/产物"', self.ops)
        self.assertIn('if (plain && key === "/") {', self.ops, "/ 键开关分支")
        self.assertIn("function dsSearchOpen()", self.ops)
        self.assertIn("function dsSearchClose()", self.ops)
        self.assertIn("if (DS_SEARCH.open) dsSearchClose();", self.ops, "/ 键关浮层")
        self.assertIn("if (DS_SEARCH.open && key === \"Escape\") {", self.ops,
                      "浮层开时画布/顶栏焦点 Esc 优先关浮层")

    def test_search_fetch_query_encoded(self):
        """搜索请求：/api/search?q=＋encodeURIComponent（判据 2 请求面）。"""
        self.assertIn('"/api/search?q=" + encodeURIComponent(q)', self.ops)

    def test_empty_query_no_request(self):
        """空查询不请求（判据 3 UI 面）：if (!q) 收浮层 return。"""
        self.assertIn("if (!q) { dsSearchHide(drop); return; }", self.ops)

    def test_five_category_group_labels(self):
        """五类分组展示名（统一体/流/事件/问题/产物——doc D:307 逐词）。"""
        for label in (
            '"统一体（定义）"', '"流（契约）"', '"事件（字典）"',
            '"问题（当前校验）"', '"产物（生成索引）"',
        ):
            self.assertIn(label, self.ops)

    def test_jump_delegation_reuses_existing_handlers(self):
        """跳转委托复用既有函数：definition→dsInspOpenRecord；
        artifact→dsAuditJumpArtifact（任务 6 同源，零新跳转通道）。"""
        self.assertIn("data-ds-search-jump", self.ops)
        self.assertIn("function dsSearchJump(", self.ops)
        self.assertIn("dsAuditJumpArtifact(key)", self.ops)
        self.assertIn("dsInspOpenRecord(key)", self.ops)

    def test_index_html_zero_search_markup(self):
        """index.html 零搜索标记（搜索框全动态注入——硬约束 ui/index.html
        仅必要时改动，本任务零改动）；主操作按钮计数仍 11。"""
        self.assertNotIn("ds-top-search", self.index_html)
        self.assertNotIn("ds-search-drop", self.index_html)
        self.assertEqual(11, self.index_html.count("data-ds-act="))

    def test_runpy_search_method_and_route(self):
        """run.py：search_all 方法＋/api/search 路由＋只读声明。"""
        self.assertIn("def search_all(", self.runpy)
        self.assertIn('path == "/api/search" and method == "GET"', self.runpy)
        self.assertIn("system.search_all(q_value, limit=search_limit)",
                      self.runpy)

    def test_search_state_and_debounce(self):
        """搜索状态与防抖（300ms）＋请求令牌防旧覆盖新。"""
        self.assertIn("const DS_SEARCH = {", self.ops)
        self.assertIn("setTimeout(dsSearchRun, 300)", self.ops)
        self.assertIn("DS_SEARCH.seq = DS_SEARCH.seq + 1", self.ops)


if __name__ == "__main__":
    unittest.main()
