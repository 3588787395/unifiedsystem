# -*- coding: utf-8 -*-
"""任务 19（P2-20 面板布局）机器验收探针（checklist 19.1）。

绑定文本（逐字）：
- spec.md:135（.trae/specs/close-audit-gaps-v3-6/spec.md）：
  `P2-20（Task 19）面板布局（doc D H22:311）；`
- tasks.md:150-151：`## Task 19｜P2-20 面板布局（doc D H22:311）` /
  `- [ ] 19.1 布局兑付 + DOM 断言。`（复选框勾选无关正则——lead 复核勾选后
  本探针零改动；T18 教训①②口径）
- checklist.md:96：`19.1 布局 DOM 断言。`
- doc D H22:311（docs/deepseek_txt_20261123_2962bd.txt）：
  `H22 所有面板可折叠/拖拽/停靠；布局按用户保存。`
- 审核项 20（.trae/specs/unified-body-platform-v3-6/independent-audit.md:263）：
  `20. **面板拖拽/停靠/布局持久化**（H22/H25）：左右栏与底栏改成可拖动分隔条 + 停靠区，
  布局存 localStorage + 服务端 layout.json；与现有 5 种"图布局"命令区分命名。`
- 覆盖矩阵 spec-review-round1.md:347：`| P2-20 面板布局 | Task 19 | ✅ | doc D H22:311 |`

验收面（五段）：
① 服务端（run.py 只增）：PANEL_LAYOUT_BOUNDS/BOOLEANS/DOCKS 常量；
  System.layout_path（artifacts_dir/layout.json——运行时副产物，不入版本库）；
  load_panel_layout（宽松读：未知键忽略/数值夹紧/类型不符跳过/dock 非法丢弃；
  无存档/损坏/非对象 → None——{"layout": null} 客户端回落，永不 500）＋
  save_panel_layout（非对象 400；dock 非法 400 整单不落盘；数值夹紧到界
  180-520/200-560/100-520；布尔类型不符跳过；未知键宽松跳过 T16 口径；
  空布局 400；原子 temp+os.replace 落盘＋ts 时间戳；OSError → ok=False/400）；
  路由 GET/POST /api/layout（真 HTTP 往返）；CLI --artifacts 旗标（工作台
  System artifacts_dir 注入——DOM 测试隔离临时目录不染仓库；缺省仓库根
  artifacts/ 行为不变）；
② 前端（ops.js 只增；app.js/index.html 零改动——H25 骨架口径，DOM 全运行时
  注入）：三根「面板分隔条」（role=separator＋aria-label「面板分隔条：左/右/
  底栏」＋pointer 拖拽＋键盘微调 ±16px）＋面板头 .ds-pane-head（折叠钮
  #ds-panel-fold-lib/insp——H22 折叠口径 24px 竖轨常驻不卸载、用户宽保留；
  停靠钮 #ds-panel-dock-lib/insp——data-dock 属性驱动内联网格重排）＋底栏
  .ds-tabs 尾折叠钮 #ds-panel-fold-bottom 与重置钮 #ds-panel-reset；布局状态
  八键（三尺寸＋三折叠＋两停靠；缺省＝既有 CSS 真值 280/320/240 全展开
  左/右停靠——全新状态零视觉变化）；载入链 GET /api/layout → localStorage
  （键 ds.panelLayout，损坏回落缺省）→ 缺省；变更防抖 400ms 双写
  localStorage＋POST /api/layout；
③ 样式（style.css 只增）：#designer.ds-panel-on splitB 行、.ds-split 家族、
  .ds-pane-head、折叠竖轨、data-dock 边框、--ds-lib-w/--ds-insp-w/
  --ds-bottom-h/--ds-ai-col 变量接线；
④ 命名纪律（审核项 20 收尾）：新控件一律「面板」前缀；命令注册表
  DS_PALETTE_CMDS 恰 22 条闭集（任务 7 P7/H18 后 14→22，本任务交付时
  14）——5 条「布局：…」图布局命令（dsDispatchLayout 键 1-5）与面板
  布局零混淆、面板布局零新增注册项；
  rAF 合帧闭合面（T18 pin test_designer.py:1758）仍恰 2 处；
⑤ DOM 断言（checklist 19.1）：真服务子进程（run.py --dsl demo --data demo）
  ＋Playwright Chromium（口径同 tests/test_task17_snapshot_tree.py）：
  拖动左/右/底分隔条 → CSS 变量与实宽实高变化；键盘微调；折叠 → 24px 竖轨
  ＋内容隐藏＋展开回用户宽；停靠 → data-dock 变化＋栏位实变（栏 x 跨画布
  边）＋空侧分隔条退场；持久化双写（localStorage＋服务端 layout.json——
  防抖 400ms）＋重载恢复（H22 布局按用户保存）；重置 → 恢复缺省并持久化；
  服务端无存档时 localStorage 第一回落源；损坏 localStorage 回落缺省；
  浏览器二进制缺失明确失败（提示 python -m playwright install chromium），
  不静默 skip。

交付态披露（自定工程指标口径，D-47/D-52 更正不作文档判据）：ops.js +355、
style.css +126、index.html +0、app.js +0；test_m5_visual 帽 24288→24769。
"""

from __future__ import annotations

import faulthandler
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run import System, WorkbenchHandler  # noqa: E402

SPEC_DIR = ROOT / ".trae" / "specs" / "close-audit-gaps-v3-6"
AUDIT_PATH = ROOT / ".trae" / "specs" / "unified-body-platform-v3-6" / "independent-audit.md"
DOC_D = ROOT / "docs" / "deepseek_txt_20261123_2962bd.txt"


def _http_json(url, payload=None, timeout=10):
    """最小 JSON GET/POST；4xx/5xx 也取状态码与体（400 断言口径）。"""
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(
            url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST")
        req.add_header("Content-Type", "application/json; charset=utf-8")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # 400/500 断言面：不抛、取状态与体
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, {"raw": body}


def _enter_design(page):
    """进设计层（loadDesign 回填 #design-json；口径同 task17）。"""
    page.click('#mode-bar [data-mode="design"]')
    page.wait_for_function(
        "() => { const el = document.getElementById('design-json');"
        " return !!el && el.value.length > 10; }",
        timeout=30000)


def _panel_var(page, name):
    """读 #designer 上面板布局 CSS 变量（内联样式——控制器唯一写点）。"""
    return page.evaluate(
        "name => document.getElementById('designer')"
        ".style.getPropertyValue(name).trim()", name)


def _read_log(log):
    try:
        log.flush()
        with open(log.name, "rb") as handle:
            return handle.read()[-4000:].decode("utf-8", "replace")
    except OSError:
        return "<日志不可读>"


def _boot_workbench(tag):
    """真工作台服务子进程（run.py --artifacts 注入临时目录——面板布局持久化
    落临时 artifacts/layout.json 不染仓库；空闲端口；日志落临时文件）。
    返回 (proc, port, log, artifacts)：artifacts 为 TemporaryDirectory，
    交 _stop_workbench 一并回收。"""
    artifacts = tempfile.TemporaryDirectory(prefix="task19_dom_")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    base = "http://127.0.0.1:%d" % port
    env = {key: value for key, value in os.environ.items()
           if key != "PYTHONIOENCODING"}
    env["PYTHONUTF8"] = "1"
    log = tempfile.NamedTemporaryFile(prefix=tag, suffix=".log", delete=False)
    proc = subprocess.Popen(
        [sys.executable, "run.py", "--port", str(port),
         "--artifacts", artifacts.name,
         "--dsl", "demo", "--data", "demo"],
        cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, env=env)
    deadline = time.time() + 90.0
    while True:
        if proc.poll() is not None:
            _stop_workbench(proc, log, artifacts)
            raise AssertionError(
                "run.py 服务提前退出（exit %s）：%s"
                % (proc.returncode, _read_log(log)))
        try:
            _http_json(base + "/api/graph", timeout=2)
            break
        except Exception:
            if time.time() > deadline:
                _stop_workbench(proc, log, artifacts)
                raise AssertionError("run.py 服务 90s 内未就绪：%s" % _read_log(log))
            time.sleep(0.5)
    return proc, port, log, artifacts


def _stop_workbench(proc, log, artifacts):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
    try:
        log.close()
        os.unlink(log.name)
    except OSError:
        pass
    if artifacts is not None:
        # Windows：垂死 run.py 子进程末次写盘与 rmdir 竞态（WinError 145
        # 目录不是空的）——重试后仍失败则 ignore_errors 兜底（%TEMP% 残留
        # 无害；不让清理抖动污染测试判定）
        for _ in range(3):
            try:
                artifacts.cleanup()
                return
            except OSError:
                time.sleep(0.5)
        shutil.rmtree(artifacts.name, ignore_errors=True)


def _boot_chromium():
    """Playwright Chromium（缺失明确失败：playwright 包/chromium 二进制两段提示）。"""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover - 环境护栏
        raise AssertionError(
            "playwright 不可用（python -m pip install playwright）: %s" % exc)
    pw = sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as exc:  # pragma: no cover - 环境护栏
        pw.stop()
        raise AssertionError(
            "chromium 缺失（python -m playwright install chromium）: %s" % exc)
    return pw, browser


class Task19BindingTextTests(unittest.TestCase):
    """⓪ 绑定文本：六处逐字＋19.1 勾选无关（lead 复核后勾选不改本探针）。"""

    def test_binding_texts(self):
        tasks = (SPEC_DIR / "tasks.md").read_text(encoding="utf-8")
        self.assertIn("## Task 19｜P2-20 面板布局（doc D H22:311）", tasks)
        self.assertRegex(
            tasks, re.compile(r"- \[.\] 19\.1 布局兑付 \+ DOM 断言。"),
            "19.1 复选框勾选无关（lead 复核后勾选）")
        checklist = (SPEC_DIR / "checklist.md").read_text(encoding="utf-8")
        self.assertIn("19.1 布局 DOM 断言。", checklist)
        spec = (SPEC_DIR / "spec.md").read_text(encoding="utf-8")
        self.assertIn("P2-20（Task 19）面板布局（doc D H22:311）；", spec)
        doc_d = DOC_D.read_text(encoding="utf-8")
        self.assertIn("H22 所有面板可折叠/拖拽/停靠；布局按用户保存。", doc_d)
        audit = AUDIT_PATH.read_text(encoding="utf-8")
        self.assertIn("面板拖拽/停靠/布局持久化", audit)
        self.assertIn("布局存 `localStorage` + 服务端 `layout.json`", audit)
        self.assertIn("命令区分命名", audit)
        matrix = (SPEC_DIR / "spec-review-round1.md").read_text(encoding="utf-8")
        self.assertIn("| P2-20 面板布局 | Task 19 | ✅ | doc D H22:311 |", matrix)
        # D-49/D-52 缺口行（H22 判定）：行常驻，判定列留 lead 复核翻转
        self.assertIn("| D-49 |", audit)
        self.assertIn("| D-52 |", audit)


class Task19LayoutRouteTests(unittest.TestCase):
    """② 路由级：GET/POST /api/layout 真 HTTP 往返（每用例独立临时目录＋独立服务）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="task19_route_")
        self.addCleanup(self._tmp.cleanup)
        self.system = System(
            definitions_root=os.path.join(self._tmp.name, "definitions"),
            audit_path=os.path.join(self._tmp.name, "audit.jsonl"),
            artifacts_dir=os.path.join(self._tmp.name, "artifacts"))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
        self.server.system = self.system
        self.port = self.server.server_address[1]
        self.base = "http://127.0.0.1:%d" % self.port
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)

        def _stop():
            self.server.shutdown()
            thread.join(timeout=3)
            self.server.server_close()

        self.addCleanup(_stop)
        thread.start()

    def test_get_layout_null_before_any_save(self):
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual(200, status)
        self.assertIsNone(data["layout"], "无存档：{'layout': null}（客户端回落链，永不 500）")
        self.assertFalse(os.path.exists(self.system.layout_path))

    def test_post_valid_layout_roundtrip_and_file_content(self):
        layout = {
            "libW": 380, "inspW": 260, "bottomH": 300,
            "libCollapsed": False, "inspCollapsed": True,
            "bottomCollapsed": False,
            "libDock": "left", "inspDock": "left"}
        status, data = _http_json(self.base + "/api/layout", {"layout": layout})
        self.assertEqual(200, status)
        self.assertTrue(data["ok"])
        self.assertEqual(layout, data["saved"])
        self.assertEqual([], data["clamped"])
        self.assertEqual([], data["skipped"])
        # 服务端 artifacts/layout.json 落盘：恰识别键＋ts 时间戳
        self.assertTrue(os.path.exists(self.system.layout_path),
                        "服务端 artifacts/layout.json 落盘")
        with open(self.system.layout_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertEqual(set(layout) | {"ts"}, set(payload), "存档键集＝识别键＋ts")
        self.assertIsInstance(payload["ts"], float)
        # GET 回读一致（载入链第一环数据源）
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual(200, status)
        self.assertEqual(layout, data["layout"])

    def test_post_layout_clamps_numbers(self):
        status, data = _http_json(self.base + "/api/layout", {"layout": {
            "libW": 50, "inspW": 9999, "bottomH": 5}})
        self.assertEqual(200, status)
        self.assertTrue(data["ok"])
        self.assertEqual(
            {"libW": 180, "inspW": 560, "bottomH": 100}, data["saved"],
            "越界夹紧到 PANEL_LAYOUT_BOUNDS")
        self.assertEqual(["libW", "inspW", "bottomH"], data["clamped"])
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual(
            {"libW": 180, "inspW": 560, "bottomH": 100}, data["layout"])
        # 浮点：整值收敛 int；小数原样保留（客户端 sanitize 再取整）
        status, data = _http_json(
            self.base + "/api/layout", {"layout": {"libW": 300.7}})
        self.assertEqual(200, status)
        self.assertEqual({"libW": 300.7}, data["saved"])
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual({"libW": 300.7}, data["layout"])

    def test_post_layout_rejects_invalid_dock_without_overwrite(self):
        status, data = _http_json(
            self.base + "/api/layout",
            {"layout": {"libW": 300, "libDock": "left"}})
        self.assertEqual(200, status)
        status, data = _http_json(
            self.base + "/api/layout", {"layout": {"libDock": "top"}})
        self.assertEqual(400, status, "dock 非法：校验即拒绝（非静默改写）")
        self.assertFalse(data["ok"])
        self.assertIn("left/right", data["error"])
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual(
            {"libW": 300, "libDock": "left"}, data["layout"],
            "dock 非法整单不落盘（前次存档原样保留）")

    def test_post_layout_rejects_non_object(self):
        for bad in ("x", 42, None, [1, 2]):
            status, data = _http_json(
                self.base + "/api/layout", {"layout": bad})
            self.assertEqual(400, status, bad)
            self.assertFalse(data["ok"], bad)
        status, data = _http_json(self.base + "/api/layout")
        self.assertIsNone(data["layout"], "全部拒绝后仍无存档")

    def test_post_layout_empty_layout_rejected(self):
        status, data = _http_json(self.base + "/api/layout", {"layout": {}})
        self.assertEqual(400, status)
        self.assertFalse(data["ok"])
        self.assertIn("无可识别键", data["error"])
        status, data = _http_json(self.base + "/api/layout")
        self.assertIsNone(data["layout"])

    def test_post_layout_unknown_and_wrong_type_keys_lenient(self):
        status, data = _http_json(self.base + "/api/layout", {"layout": {
            "junk": 1, "libW": 300, "libCollapsed": "yes", "inspW": "320"}})
        self.assertEqual(200, status)
        self.assertTrue(data["ok"])
        self.assertEqual(
            {"libW": 300}, data["saved"],
            "未知键忽略＋类型不符跳过（T16 宽松口径：不拒绝整单）")
        self.assertEqual(["inspW", "libCollapsed"], data["skipped"])
        self.assertEqual([], data["clamped"])
        with open(self.system.layout_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertNotIn("junk", payload, "未知键不入存档")

    def test_get_layout_corrupt_file_returns_null(self):
        os.makedirs(self.system.artifacts_dir, exist_ok=True)
        with open(self.system.layout_path, "w", encoding="utf-8") as handle:
            handle.write("{corrupt not json")
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual(200, status)
        self.assertIsNone(data["layout"], "损坏存档：无存档口径（永不 500）")
        with open(self.system.layout_path, "w", encoding="utf-8") as handle:
            json.dump([1, 2], handle)
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual(200, status)
        self.assertIsNone(data["layout"], "非对象存档：无存档口径")

    def test_get_layout_lenient_read_clamps_and_drops(self):
        os.makedirs(self.system.artifacts_dir, exist_ok=True)
        with open(self.system.layout_path, "w", encoding="utf-8") as handle:
            json.dump({
                "libW": 5000, "libDock": "top", "junk": 1,
                "inspW": "x", "libCollapsed": 1, "inspCollapsed": False}, handle)
        status, data = _http_json(self.base + "/api/layout")
        self.assertEqual(200, status)
        self.assertEqual(
            {"libW": 520, "inspCollapsed": False}, data["layout"],
            "读侧宽松：数值夹紧/类型不符跳过/dock 非法丢弃/未知键忽略")


class Task19StaticSurfaceTests(unittest.TestCase):
    """③ 静态面：控制器/命名纪律/注册表闭集/骨架与 app.js 零改动/rAF pin/服务端只增。"""

    def test_ops_controller_and_naming(self):
        ops = (ROOT / "ui" / "ops.js").read_text(encoding="utf-8")
        # 控制器：定义一次＋bindButtons 启动调用一次（幂等）
        self.assertEqual(2, ops.count("dsPanelLayoutInit("))
        self.assertIn(
            "dsPanelLayoutInit(); // 任务 19（P2-20 面板布局，doc D H22:311）", ops)
        # 三根「面板分隔条」aria-label（「面板」前缀命名纪律）
        for label in ("面板分隔条：左栏", "面板分隔条：右栏", "面板分隔条：底栏"):
            self.assertIn('"%s"' % label, ops, label)
        # 面板头：折叠/停靠标签运行时拼接（「面板」前缀）
        self.assertIn('"面板折叠：" + name', ops)
        self.assertIn('"面板停靠：" + name', ops)
        self.assertIn("wrapHead(lib, \"ds-panel-fold-lib\", \"ds-panel-dock-lib\", \"资源库\")", ops)
        self.assertIn("wrapHead(insp, \"ds-panel-fold-insp\", \"ds-panel-dock-insp\", \"检查器\")", ops)
        self.assertIn('"重置面板布局"', ops)
        # 布局状态与持久化（键名逐字）
        self.assertEqual(2, ops.count('"ds.panelLayout"'), "localStorage 键读写各一次")
        self.assertEqual(1, ops.count('postJSON("/api/layout"'))
        self.assertEqual(1, ops.count('getJSON("/api/layout"'))
        self.assertIn(
            "const DS_PANEL_BOUNDS = { libW: [180, 520], inspW: [200, 560],"
            " bottomH: [100, 520] };", ops)
        self.assertIn("const DS_PANEL_RAIL = 24;", ops)
        # data-dock/data-collapsed 数据属性驱动
        self.assertIn('setAttribute("data-dock", layout.libDock)', ops)
        self.assertIn('setAttribute("data-collapsed", layout.libCollapsed ? "1" : "0")', ops)
        # 载入链顺序：服务端 → localStorage → 缺省（启动已置）
        self.assertIn('await getJSON("/api/layout")', ops)
        self.assertIn('window.localStorage.getItem("ds.panelLayout")', ops)
        # 变更防抖 400ms 双写
        self.assertIn("setTimeout(dsPanelSaveNow, 400)", ops)

    def test_palette_registry_closed_set_unchanged(self):
        ops = (ROOT / "ui" / "ops.js").read_text(encoding="utf-8")
        start = ops.index("const DS_PALETTE_CMDS = [")
        end = ops.index("];", start)
        registry = ops[start:end]
        self.assertEqual(22, registry.count('{ id: "'),
                         "命令注册表恰 22 条闭集（任务 7 P7/H18 全覆盖后 14→22；"
                         "面板布局零新增注册项不变）")
        self.assertNotIn("panel", registry.lower(),
                         "面板布局不进命令注册表（与图布局命令区分命名——审核项 20）")
        self.assertEqual(5, registry.count("dsDispatchLayout("),
                         "5 条「布局：…」图布局命令（键 1-5）原样保留")
        for layout_id in ("layout-free", "layout-layer", "layout-tree",
                          "layout-force", "layout-ring"):
            self.assertIn('id: "%s"' % layout_id, registry, layout_id)

    def test_skeleton_and_appjs_zero_change(self):
        index = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        ops = (ROOT / "ui" / "ops.js").read_text(encoding="utf-8")
        # 骨架零改动（H25）：面板 DOM 全运行时注入——index.html 零注入痕迹
        for marker in ("ds-panel", "ds-pane-head", "ds-split"):
            self.assertNotIn(marker, index, marker)
        # 任务 14（P14/H34/D-53）修订史：底部页签十五→二十（+testpanel/review/
        # gen/publish/pubwiz 五流程页签——五对话框转 nav.ds-bottom 内嵌面板）
        self.assertEqual(20, index.count("data-ds-tab="), "底部页签 20 条（任务 14 五流程页签）")
        # app.js 零触碰（面板控制器全在 ops.js；复用既有 getJSON/postJSON 全局）
        for marker in ("dsPanel", "ds.panelLayout", "/api/layout"):
            self.assertNotIn(marker, app, marker)
        # T18 闭合面：rAF 合帧单飞仍恰 2 处（test_designer.py pin 同口径）
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))

    def test_style_panel_rules(self):
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        for marker in (
                "#designer.ds-panel-on",          # 激活标记（splitB 行＋变量接管）
                '"top" "main" "splitB" "bottom" "status"',  # #designer 五区行
                ".ds-split", "grid-area: splitL", "grid-area: splitR",
                "grid-area: splitB",
                "body.ds-panel-dragging",          # 拖动中禁文本选择
                'aside.ds-lib[data-collapsed="1"]',
                'aside.ds-inspector[data-collapsed="1"]',
                '[data-dock="right"]', '[data-dock="left"]',
                "--ds-lib-w", "--ds-insp-w", "--ds-bottom-h",
                "--ds-ai-col: 24px",               # AI 折叠列沿变量（既有功能兼容）
                ".ds-pane-head", "#ds-panel-reset",
                ".ds-bottom[data-collapsed=\"1\"]"):
            self.assertIn(marker, css, marker)
        # 基础网格规则保留（未注入时渲染与旧一致——基础规则零改动口径）
        self.assertIn('"ai lib canvas inspector"', css)

    def test_runpy_server_additive(self):
        src = (ROOT / "run.py").read_text(encoding="utf-8")
        for marker in (
                "PANEL_LAYOUT_BOUNDS = {",
                '"libW": (180, 520)', '"inspW": (200, 560)', '"bottomH": (100, 520)',
                'PANEL_LAYOUT_BOOLEANS = ("libCollapsed", "inspCollapsed", "bottomCollapsed")',
                'PANEL_LAYOUT_DOCKS = ("left", "right")',
                'self.layout_path = os.path.join(self.artifacts_dir, "layout.json")',
                "def load_panel_layout(self) -> dict | None:",
                "def save_panel_layout(self, layout) -> dict:",
                'elif path == "/api/layout" and method == "GET":',
                'elif path == "/api/layout" and method == "POST":',
                "os.replace(tmp_path, self.layout_path)",  # 原子 temp+rename
                'payload["ts"] = time.time()',
                '"--artifacts",',  # CLI 注入旗标（测试隔离）
                "artifacts_dir=os.path.abspath(args.artifacts) if args.artifacts else None,"):
            self.assertIn(marker, src, marker)


class Task19PanelDomTests(unittest.TestCase):
    """⑤ DOM 级·主链路：注入/拖动/键盘/折叠/停靠/持久化双写/重载恢复/重置（checklist 19.1）。"""

    @classmethod
    def setUpClass(cls):
        faulthandler.dump_traceback_later(300, exit=True)
        try:
            cls.server, cls.port, cls.log, cls.artifacts = _boot_workbench("t19_panel_")
            cls.base = "http://127.0.0.1:%d" % cls.port
            try:
                cls.pw, cls.browser = _boot_chromium()
            except BaseException:
                _stop_workbench(cls.server, cls.log, cls.artifacts)
                raise
        except BaseException:
            faulthandler.cancel_dump_traceback_later()
            raise

    @classmethod
    def tearDownClass(cls):
        # 防御化收尾：任一清理抖动不得中断其余收尾（否则 Playwright sync
        # 残留会连锁毒化下一类 setUpClass——「Sync API inside asyncio loop」）
        faulthandler.cancel_dump_traceback_later()
        try:
            _stop_workbench(cls.server, cls.log, cls.artifacts)
        finally:
            try:
                cls.browser.close()
            finally:
                cls.pw.stop()

    def _drag(self, page, selector, dx, dy, steps=8):
        box = page.locator(selector).bounding_box()
        x = box["x"] + box["width"] / 2
        y = box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx, y + dy, steps=steps)
        page.mouse.up()

    def test_panel_drag_fold_dock_persist_reset_story(self):
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            # ① 注入与初始态：三根面板分隔条（role/aria）＋缺省＝既有 CSS 真值
            page.wait_for_function(
                "() => document.getElementById('designer').style"
                ".getPropertyValue('--ds-lib-w').trim() === '280px'",
                timeout=15000)
            for sid, orientation, label in (
                    ("ds-panel-split-lib", "vertical", "面板分隔条：左栏"),
                    ("ds-panel-split-insp", "vertical", "面板分隔条：右栏"),
                    ("ds-panel-split-bottom", "horizontal", "面板分隔条：底栏")):
                self.assertEqual("separator", page.get_attribute("#" + sid, "role"), sid)
                self.assertEqual(orientation, page.get_attribute("#" + sid, "aria-orientation"), sid)
                self.assertEqual(label, page.get_attribute("#" + sid, "aria-label"), sid)
            self.assertEqual("left", page.get_attribute("aside.ds-lib", "data-dock"))
            self.assertEqual("right", page.get_attribute("aside.ds-inspector", "data-dock"))
            _enter_design(page)
            self.assertAlmostEqual(
                280.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)
            self.assertAlmostEqual(
                320.0, page.locator("aside.ds-inspector").bounding_box()["width"], delta=1.5)
            self.assertEqual("280px", _panel_var(page, "--ds-lib-w"))
            self.assertEqual("320px", _panel_var(page, "--ds-insp-w"))
            self.assertEqual("240px", _panel_var(page, "--ds-bottom-h"))
            # 命名纪律：折叠/停靠/重置钮「面板」前缀 aria-label
            self.assertEqual("面板折叠：资源库",
                             page.get_attribute("#ds-panel-fold-lib", "aria-label"))
            self.assertEqual("面板停靠：检查器",
                             page.get_attribute("#ds-panel-dock-insp", "aria-label"))
            self.assertEqual("重置面板布局",
                             page.text_content("#ds-panel-reset").strip())
            # 任务 14（P14/H34/D-53）修订史：页签计数十五→二十（五流程页签）；
            # 注入不破坏不变量断言语义不变（面板注入与页签面正交）
            self.assertEqual(20, page.locator(".ds-tabs [data-ds-tab]").count(),
                             "底部页签 20 条闭合面不受注入影响（任务 14 五流程页签）")

            # ② 拖动左分隔条 +100 → --ds-lib-w 与实宽同步变化（H22 拖拽）
            self._drag(page, "#ds-panel-split-lib", 100, 0)
            self.assertEqual("380px", _panel_var(page, "--ds-lib-w"))
            self.assertAlmostEqual(
                380.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)
            # 键盘微调 +16（焦点可达——无修饰键方向键）
            page.focus("#ds-panel-split-lib")
            page.keyboard.press("ArrowRight")
            self.assertEqual("396px", _panel_var(page, "--ds-lib-w"))

            # ③ 拖动右分隔条向画布侧（右）→ 检查器收窄至 260
            #（停靠面板惯例：拖离画布＝增宽、拖向画布＝收窄——VS Code 右侧栏同款；
            #  左分隔条反之，② 已验）
            self._drag(page, "#ds-panel-split-insp", 60, 0)
            self.assertEqual("260px", _panel_var(page, "--ds-insp-w"))

            # ④ 拖动底部分隔条上移 60 → 底栏增高
            self._drag(page, "#ds-panel-split-bottom", 0, -60)
            self.assertEqual("300px", _panel_var(page, "--ds-bottom-h"))
            self.assertAlmostEqual(300.0, page.evaluate(
                "() => document.getElementById('ds-bottom-body')"
                ".getBoundingClientRect().height"), delta=1.5)

            # ⑤ 折叠资源库 → 24px 竖轨常驻（内容隐藏、钮翻「展开」）
            page.click("#ds-panel-fold-lib")
            self.assertEqual("1", page.get_attribute("aside.ds-lib", "data-collapsed"))
            self.assertEqual("24px", _panel_var(page, "--ds-lib-w"))
            self.assertAlmostEqual(
                24.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)
            self.assertEqual("none", page.evaluate(
                "() => getComputedStyle(document.querySelector("
                "'aside.ds-lib .ds-lib-body')).display"))
            self.assertEqual("展开", page.text_content("#ds-panel-fold-lib").strip())
            # 展开 → 回用户宽 396（H22 折叠口径：面板常驻不卸载、用户宽保留）
            page.click("#ds-panel-fold-lib")
            self.assertEqual("0", page.get_attribute("aside.ds-lib", "data-collapsed"))
            self.assertEqual("396px", _panel_var(page, "--ds-lib-w"))
            self.assertAlmostEqual(
                396.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)

            # ⑥ 停靠资源库右 → data-dock 变化＋栏位实变（栏 x 跨画布边）
            canvas_x_before = page.evaluate(
                "() => document.querySelector('.ds-main .ds-canvas')"
                ".getBoundingClientRect().x")
            self.assertLess(
                page.locator("aside.ds-lib").bounding_box()["x"],
                canvas_x_before, "停靠前资源库在画布左侧")
            page.click("#ds-panel-dock-lib")
            self.assertEqual("right", page.get_attribute("aside.ds-lib", "data-dock"))
            self.assertTrue(page.is_hidden("#ds-panel-split-lib"),
                            "左停靠区空 → 左分隔条退场（无死区假拖）")
            self.assertGreater(
                page.locator("aside.ds-lib").bounding_box()["x"],
                page.evaluate(
                    "() => document.querySelector('.ds-main .ds-canvas')"
                    ".getBoundingClientRect().x"),
                "停靠后资源库在画布右侧（位置实变）")

            # ⑦ 检查器停靠左 → data-dock 变化＋栏位实变＋左分隔条回归
            page.click("#ds-panel-dock-insp")
            self.assertEqual("left", page.get_attribute("aside.ds-inspector", "data-dock"))
            self.assertTrue(page.is_visible("#ds-panel-split-lib"))
            self.assertLess(
                page.locator("aside.ds-inspector").bounding_box()["x"],
                page.evaluate(
                    "() => document.querySelector('.ds-main .ds-canvas')"
                    ".getBoundingClientRect().x"),
                "停靠后检查器在画布左侧（位置实变）")

            # ⑧ 折叠底栏 → 页签条常驻、内容区隐藏；展开回 300
            page.click("#ds-panel-fold-bottom")
            self.assertEqual("1", page.get_attribute("nav.ds-bottom", "data-collapsed"))
            self.assertEqual("none", page.evaluate(
                "() => getComputedStyle(document.getElementById("
                "'ds-bottom-body')).display"))
            self.assertEqual("展开", page.text_content("#ds-panel-fold-bottom").strip())
            page.click("#ds-panel-fold-bottom")
            self.assertEqual("0", page.get_attribute("nav.ds-bottom", "data-collapsed"))
            self.assertEqual("300px", _panel_var(page, "--ds-bottom-h"))

            # ⑨ 持久化双写（H22 布局按用户保存）：防抖 400ms → localStorage＋服务端。
            # 竞态返修（lead 一手验证 2026-12-01）：原两道门均 libW 单键弱匹配——
            # ②～④步间 >400ms 停顿会先落一版中间态 {396,260,240}（增量防抖
            # by-design 合法，实现无责），⑧收尾后 <400ms 首轮 GET/localStorage
            # 即命中中间态放行 → bottomH 断言败。改法：两道门皆八键全匹配终态
            # 才过——服务端轮询为权威，localStorage 门为客户端就绪门；终态存盘
            # 距⑧收尾 ≤400ms，8s 死线余量足。实现面零改动。
            terminal = {
                "libW": 396, "inspW": 260, "bottomH": 300,
                "libCollapsed": False, "inspCollapsed": False,
                "bottomCollapsed": False,
                "libDock": "right", "inspDock": "left",
            }
            page.wait_for_function(
                "(expect) => { try { const v = JSON.parse(window.localStorage"
                ".getItem('ds.panelLayout'));"
                " return Object.keys(expect).every(k => v[k] === expect[k]); }"
                " catch (err) { return false; } }",
                arg=terminal, timeout=8000)
            saved = None
            deadline = time.time() + 8.0
            while time.time() < deadline:
                _status, data = _http_json(self.base + "/api/layout")
                layout = data.get("layout")
                if layout and all(layout.get(key) == value
                                  for key, value in terminal.items()):
                    saved = layout
                    break
                time.sleep(0.25)
            self.assertIsNotNone(saved, "防抖 400ms 双写应落服务端 layout.json（八键终态）")
            self.assertEqual(396, saved["libW"])
            self.assertEqual(260, saved["inspW"])
            self.assertEqual(300, saved["bottomH"])
            self.assertEqual("right", saved["libDock"])
            self.assertEqual("left", saved["inspDock"])

            # ⑩ 重载恢复：载入链第一环（服务端）→ 布局按用户保存生效
            page.reload()
            page.wait_for_function(
                "() => document.getElementById('designer').style"
                ".getPropertyValue('--ds-lib-w').trim() === '396px'",
                timeout=15000)
            _enter_design(page)
            self.assertEqual("396px", _panel_var(page, "--ds-lib-w"))
            self.assertEqual("260px", _panel_var(page, "--ds-insp-w"))
            self.assertEqual("300px", _panel_var(page, "--ds-bottom-h"))
            self.assertEqual("right", page.get_attribute("aside.ds-lib", "data-dock"))
            self.assertEqual("left", page.get_attribute("aside.ds-inspector", "data-dock"))
            self.assertAlmostEqual(
                396.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)
            self.assertAlmostEqual(300.0, page.evaluate(
                "() => document.getElementById('ds-bottom-body')"
                ".getBoundingClientRect().height"), delta=1.5)

            # ⑪ 重置面板布局 → 恢复缺省（＝既有 CSS 真值）并立即双写持久化
            page.click("#ds-panel-reset")
            self.assertEqual("280px", _panel_var(page, "--ds-lib-w"))
            self.assertEqual("320px", _panel_var(page, "--ds-insp-w"))
            self.assertEqual("240px", _panel_var(page, "--ds-bottom-h"))
            self.assertEqual("left", page.get_attribute("aside.ds-lib", "data-dock"))
            self.assertEqual("right", page.get_attribute("aside.ds-inspector", "data-dock"))
            self.assertEqual("0", page.get_attribute("aside.ds-lib", "data-collapsed"))
            self.assertEqual("0", page.get_attribute("nav.ds-bottom", "data-collapsed"))
            page.wait_for_function(
                "() => { try { return JSON.parse(window.localStorage"
                ".getItem('ds.panelLayout')).libW === 280; }"
                " catch (err) { return false; } }", timeout=8000)
        finally:
            page.close()


class Task19PanelFallbackTests(unittest.TestCase):
    """④ DOM 级·回落链：服务端无存档 → localStorage 第一回落源；损坏 → 缺省。"""

    @classmethod
    def setUpClass(cls):
        faulthandler.dump_traceback_later(300, exit=True)
        try:
            cls.server, cls.port, cls.log, cls.artifacts = _boot_workbench("t19_fallback_")
            cls.base = "http://127.0.0.1:%d" % cls.port
            try:
                cls.pw, cls.browser = _boot_chromium()
            except BaseException:
                _stop_workbench(cls.server, cls.log, cls.artifacts)
                raise
        except BaseException:
            faulthandler.cancel_dump_traceback_later()
            raise

    @classmethod
    def tearDownClass(cls):
        # 防御化收尾：同 Task19PanelDomTests（清理抖动不连锁毒化后续类）
        faulthandler.cancel_dump_traceback_later()
        try:
            _stop_workbench(cls.server, cls.log, cls.artifacts)
        finally:
            try:
                cls.browser.close()
            finally:
                cls.pw.stop()

    def test_corrupt_local_storage_falls_back_to_defaults(self):
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            _enter_design(page)
            page.evaluate(
                "() => window.localStorage.setItem("
                "'ds.panelLayout', '{corrupt not json')")
            page.reload()
            # 损坏 localStorage → 回落缺省（＝既有 CSS 真值；不抛错不空白）
            page.wait_for_function(
                "() => document.getElementById('designer').style"
                ".getPropertyValue('--ds-lib-w').trim() === '280px'",
                timeout=15000)
            _enter_design(page)
            self.assertEqual("280px", _panel_var(page, "--ds-lib-w"))
            self.assertEqual("320px", _panel_var(page, "--ds-insp-w"))
            self.assertEqual("240px", _panel_var(page, "--ds-bottom-h"))
            self.assertEqual("left", page.get_attribute("aside.ds-lib", "data-dock"))
            self.assertEqual("right", page.get_attribute("aside.ds-inspector", "data-dock"))
            self.assertAlmostEqual(
                280.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)
        finally:
            page.close()

    def test_local_storage_roundtrip_when_server_has_no_archive(self):
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            _enter_design(page)
            payload = json.dumps({
                "libW": 400, "inspW": 300, "bottomH": 200,
                "libCollapsed": True, "inspCollapsed": False,
                "bottomCollapsed": False,
                "libDock": "right", "inspDock": "left"})
            page.evaluate(
                "value => window.localStorage.setItem('ds.panelLayout', value)",
                payload)
            page.reload()
            # 服务端无存档（GET → {"layout": null}）→ localStorage 第一回落源
            page.wait_for_function(
                "() => document.getElementById('designer').style"
                ".getPropertyValue('--ds-lib-w').trim() === '24px'",
                timeout=15000)
            _enter_design(page)
            self.assertEqual("right", page.get_attribute("aside.ds-lib", "data-dock"))
            self.assertEqual("left", page.get_attribute("aside.ds-inspector", "data-dock"))
            self.assertEqual("24px", _panel_var(page, "--ds-lib-w"))  # 折叠竖轨
            self.assertAlmostEqual(
                24.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)
            self.assertEqual("300px", _panel_var(page, "--ds-insp-w"))
            self.assertEqual("200px", _panel_var(page, "--ds-bottom-h"))
            self.assertEqual("展开", page.text_content("#ds-panel-fold-lib").strip())
            # 展开回用户宽 400（H22 折叠口径：竖轨常驻不卸载、用户宽保留）
            page.click("#ds-panel-fold-lib")
            self.assertEqual("400px", _panel_var(page, "--ds-lib-w"))
            self.assertAlmostEqual(
                400.0, page.locator("aside.ds-lib").bounding_box()["width"], delta=1.5)
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
