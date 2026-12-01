# -*- coding: utf-8 -*-
"""任务 18（P2-19 画布性能·自定工程指标，D-47 更正）测试。

绑定文本（逐字）：
- .trae/specs/close-audit-gaps-v3-6/spec.md:135：`P2-19（Task 18）画布性能：
  **自定性能目标（不作为文档达标判据，D-47 更正）**；`
- .trae/specs/close-audit-gaps-v3-6/tasks.md:147-148：`## Task 18｜P2-19 画布
  性能（自定工程指标）` / `- [ ] 18.1 压测目标保留，标注"自定性能目标，不作
  为文档达标判据"（D-47 更正）。`
- .trae/specs/close-audit-gaps-v3-6/checklist.md:96：`18.1 压测目标标注
  "自定性能目标，不作文档达标判据"。`
- 审核项 19（.trae/specs/unified-body-platform-v3-6/independent-audit.md:262）：
  `19. **H20 性能**：画布加视口裁剪/虚拟化（只渲染可视区卡片 + 边），用
  requestAnimationFrame 批量重绘；补一个 5000 体压测脚本记录 FPS。`

实现面（本任务三交付物）：
1. 视口裁剪/虚拟化（ui/app.js renderColumns 重写）：只挂载可视区（含
   CULL_BUFFER=260px 缓冲圈）卡片；剔除段以 .card-cull 等高占位块保列高；
   估高＝实测高（state.cardH 缓存）优先，未实测卡用本列已实测卡均值
   （同质列即精确），未实测卡在 [视口, 视口底+CULL_AHEAD=3 屏前瞻] 区域内
   首见先挂载实测（区域实测——DOM 恒有界）；卡片语法不变（cardHTML 原样
   复用）；drawLinks 的 elements 表仅含挂载卡 → 只画可视卡之间的边。
2. rAF 合帧批量重绘：滚动/resize/数据同步/场模式切换/复合卡展开多触发源经
   requestCanvasRender() 合为每帧一次重绘（脏位＋单飞 rAF）；
   window.__DS_RAF_BATCHED 为合帧排空计数（本测试断言）。
3. 5000 体压测脚本 tools/canvas_stress.py：进程内真实服务（System＋
   ThreadingHTTPServer＋WorkbenchHandler）＋Playwright Chromium 自动滚动
   rAF 帧计数采样 FPS；FPS 仅如实记录——自定性能目标（不作为文档达标判据，
   D-47 更正），无 pass/fail 门。

披露（与本测试相关）：
- run.py `--dsl` CLI 仅接受 business|demo——压测 DSL 经进程内 System 直载
  （任务 17 路由测试同模式）；
- 压测体为 demo_sink（TYPE_META 域 common 非目录列键 → 卡列＝id 前缀 load，
  N 体同列＝纵向滚动压测轴）；
- 5000 体正式跑证据（FPS/挂载卡数/rAF 合帧排空计数）在报告与证据文件中
  如实记录，环境敏感（headless 软件渲染），不作达标判据；
- 电池内压测冒烟用缩小样 N=80（时长约束），完整 5000 体跑由
  tools/canvas_stress.py 手动执行并留证据；
- 设计器画布（ui/ops.js #designer）不在本项范围（审核项 19 锚定主画布
  滚动视口；设计器卡数为设计编辑量级）。
"""

import faulthandler
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# 注意：tools/ 不入 sys.path——tools/backtest.py 会遮蔽仓库 backtest/ 包
# （run.py `from backtest.runner import ...` 会错捕 tools/backtest.py）；
# canvas_stress 经 importlib 按文件路径加载，电池全进程零污染。
SPEC_DIR = ROOT / ".trae" / "specs" / "close-audit-gaps-v3-6"

LABEL = "自定性能目标（不作为文档达标判据，D-47 更正）"
AUDIT_ROW = ("| D-47 | H20「画布 2 万统一体不卡」 | ⚠️ 未测；DOM 全量渲染"
             "（无虚拟化证据），风险高（`ui/ops.js` 无 windowing 代码） | ⚠️ |")
AUDIT_NOTE = ("→ D-47 更正：doc D H20 实为状态栏条款（:309），无 2万/5000体要求；"
              "该项标\"不适用/自定\"——自定工程指标，不作为文档达标判据")


def setUpModule():
    # 电池看门狗：卡死时 300s 后转储全部线程栈退出（不静默挂死）
    faulthandler.dump_traceback_later(300, exit=True)


def _read(path):
    return Path(path).read_text(encoding="utf-8")


class CanvasPerfStructureTests(unittest.TestCase):
    """静态结构：裁剪/rAF 合帧/压测脚本/标注/审核表更正注记（无浏览器）。"""

    def test_app_js_line_baseline(self):
        # app.js 基数 4534（任务 18 P2-19 后；4398→4534）——与 test_designer 同值锚
        app = _read(ROOT / "ui" / "app.js")
        self.assertEqual(4534, len(app.splitlines()))

    def test_culling_constants_and_state(self):
        app = _read(ROOT / "ui" / "app.js")
        # 任务 18 头标注（自定工程指标·D-47 更正）
        self.assertIn("任务 18（P2-19 画布性能）自定工程指标，D-47 更正", app)
        self.assertIn(LABEL, app)
        # 裁剪常量
        self.assertIn("const CULL_BUFFER = 260;", app)
        self.assertIn("const CULL_AHEAD = 3;", app)
        self.assertIn("const CULL_FALLBACK_H = 156;", app)
        # 状态字段（估高缓存/列内估算纵位）
        self.assertIn("cardH: {}", app)
        self.assertIn("cardPos: {}", app)
        # 估高函数：实测缓存优先、未实测用本列均值（avgH）、兜底 CULL_FALLBACK_H
        self.assertIn("function cardEstHeight(id, avgH)", app)
        self.assertIn("return avgH && avgH > 0 ? avgH : CULL_FALLBACK_H;", app)
        # 挂载卡实测入缓存
        self.assertIn("function measureCardHeights()", app)

    def test_render_columns_culling_and_spacer(self):
        app = _read(ROOT / "ui" / "app.js")
        # 视口窗口（含缓冲）＋未实测卡区域前瞻
        self.assertIn("const viewTop = top - CULL_BUFFER;", app)
        self.assertIn("const viewBottom = top + wrap.clientHeight + CULL_BUFFER;", app)
        self.assertIn(
            "const aheadBottom = viewBottom + CULL_AHEAD * wrap.clientHeight;", app)
        # 未实测卡首见先挂载实测（区域实测：视口内＋前瞻区）
        self.assertIn("const unknown = !state.cardH[card.id];", app)
        self.assertIn("y <= (unknown ? aheadBottom : viewBottom);", app)
        # 剔除段等高占位块（.card-cull——非卡片表面）
        self.assertIn('\'<div class="card-cull" data-cull="\'', app)
        # 卡片语法不变：renderColumns 内 cardHTML 原样复用
        self.assertIn("html += cardHTML(card, hue, graph.ports);", app)
        # 渲染后实测挂载卡
        self.assertIn("measureCardHeights();", app)
        # scrollToCard 剔除卡路径（列内估算纵位直滚＋合帧重挂）
        self.assertIn("const pos = state.cardPos && state.cardPos[cardId];", app)
        self.assertIn(
            "wrap.scrollTop = Math.max(0, Math.round(pos.top - wrap.clientHeight / 2));",
            app)

    def test_raf_batching(self):
        app = _read(ROOT / "ui" / "app.js")
        # 合帧脏位＋单飞 rAF＋排空计数（可断言标记）
        self.assertIn("let canvasRenderQueued = false;", app)
        self.assertIn("window.__DS_RAF_BATCHED = 0;", app)
        self.assertIn("window.__DS_RAF_BATCHED += 1;", app)
        self.assertIn("function requestCanvasRender()", app)
        # 排空序：计数→renderColumns→applyFieldGlow（任务 19 光晕仍在渲染后）
        drain = app[app.index("function requestCanvasRender()"):]
        drain = drain[:drain.index("\n}")]
        self.assertIn("__DS_RAF_BATCHED += 1;", drain)
        self.assertIn("renderColumns(state.graph);", drain)
        self.assertIn("applyFieldGlow();", drain)
        # 滚动/resize 触发源并入合帧
        self.assertIn('$("canvas-wrap").addEventListener("scroll"', app)
        self.assertIn('window.addEventListener("resize", function () {\n'
                      "  requestCanvasRender();\n});", app)

    def test_draw_links_visible_edges_only(self):
        app = _read(ROOT / "ui" / "app.js")
        # drawLinks：elements 表仅含挂载卡（.card——剔除段为 .card-cull 不入表）；
        # 剔除端早退 → 只画可视卡之间的边（可视边）
        self.assertIn('cols.querySelectorAll(".card").forEach(function (el) {', app)
        self.assertIn("if (!srcEl) return;", app)
        self.assertIn("if (!dstEl) return;", app)
        # 任务 17 静态锚保持：侧栏隐藏/恢复直调注释行原样
        self.assertIn(
            "drawLinks(); // 侧栏隐藏/恢复后主画布立即重排（与 window resize 同路径）",
            app)

    def test_style_css_cull_spacer(self):
        css = _read(ROOT / "ui" / "style.css")
        self.assertIn(".card-cull {", css)
        self.assertIn("width: 100%;", css)

    def test_stress_tool_labeled(self):
        tool = _read(ROOT / "tools" / "canvas_stress.py")
        # 三处标注：docstring / JSON 标注字段 / stdout 汇总行（LABEL 常量复用）
        self.assertIn(LABEL, tool)
        self.assertIn('"标注": LABEL', tool)
        # 5000 体默认＋进程内真实服务＋rAF 帧计数采样
        self.assertIn('"--n", type=int, default=5000', tool)
        self.assertIn("ThreadingHTTPServer", tool)
        self.assertIn("WorkbenchHandler", tool)
        self.assertIn("requestAnimationFrame(tick)", tool)
        # N 体单列压测 DSL 构造（demo_sink 前缀 load 同列）
        self.assertIn('"id": "load.body%05d" % i, "type": "demo_sink"', tool)

    def test_tasks_and_audit_annotation(self):
        # tasks.md 18.1 已勾 [x]（lead 核验全绿后翻转——守卫使命已毕：原钉未勾态
        # 防实现方自勾，翻转后转为钉已勾态防回退）——绑定路径：
        # .trae/specs/close-audit-gaps-v3-6/tasks.md:147-148
        tasks = _read(SPEC_DIR / "tasks.md")
        self.assertIn('- [x] 18.1 压测目标保留，标注"自定性能目标，不作为文档'
                      "达标判据\"（D-47 更正）。", tasks)
        # 审核表 D-47 行：原文逐字保留＋行末追加更正注记（含「不适用/自定」）
        audit = _read(ROOT / ".trae" / "specs" / "unified-body-platform-v3-6" /
                      "independent-audit.md")
        self.assertIn(AUDIT_ROW + AUDIT_NOTE, audit)
        self.assertIn("不适用/自定", audit)


class CanvasPerfDomTests(unittest.TestCase):
    """DOM 裁剪实证（Playwright Chromium＋进程内真实服务，N=120 缩小样）。"""

    N = 120

    @classmethod
    def setUpClass(cls):
        # canvas_stress 按文件路径加载（tools/ 不入 sys.path——见模块头注）
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "canvas_stress", ROOT / "tools" / "canvas_stress.py")
        canvas_stress = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(canvas_stress)
        build_stress_dsl = canvas_stress.build_stress_dsl
        from run import System, WorkbenchHandler
        from engine.time_source import BacktestClock
        cls.tmp = tempfile.TemporaryDirectory(prefix="task18_dom_")
        dsl = build_stress_dsl(cls.N)
        cls.system = System(
            interval=0.05,
            definitions_root=os.path.join(cls.tmp.name, "definitions"),
            audit_path=os.path.join(cls.tmp.name, "audit.jsonl"),
            artifacts_dir=os.path.join(cls.tmp.name, "artifacts"),
            clock=BacktestClock(0.0),
            advance_step=1.2,
            dsl=dsl,
            seed=7,
        )
        cls.system.pump()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
        cls.server.system = cls.system
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:
            raise AssertionError(
                "playwright 不可用（python -m pip install playwright）: %s" % exc)
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:
            cls.pw.stop()
            raise AssertionError(
                "chromium 缺失（python -m playwright install chromium）: %s" % exc)
        cls.page = cls.browser.new_page(viewport={"width": 1600, "height": 900})
        cls.errors = []
        cls.page.on("pageerror", lambda err: cls.errors.append(str(err)))
        deadline = time.time() + 90
        while time.time() < deadline:
            try:
                cls.system.pump()
                cls.page.goto(cls.base + "/", wait_until="domcontentloaded")
                cls.page.wait_for_selector("#columns .card[data-card]",
                                           timeout=20000)
                break
            except Exception:
                if time.time() >= deadline:
                    cls.tearDownClass()
                    raise
                time.sleep(0.4)

    @classmethod
    def tearDownClass(cls):
        for name in ("page", "browser", "pw"):
            obj = getattr(cls, name, None)
            if obj is not None:
                try:
                    if name == "pw":
                        obj.stop()
                    else:
                        obj.close()
                except Exception:
                    pass
        if getattr(cls, "server", None) is not None:
            cls.server.shutdown()
            cls.server.server_close()
        if getattr(cls, "thread", None) is not None:
            cls.thread.join(timeout=3)
        if getattr(cls, "tmp", None) is not None:
            cls.tmp.cleanup()

    def _metrics(self):
        return self.page.evaluate(
            """() => ({
                mounted: document.querySelectorAll('#columns .card[data-card]').length,
                spacers: document.querySelectorAll('#columns .card-cull').length,
                raf: window.__DS_RAF_BATCHED || 0,
                scrollHeight: document.getElementById('canvas-wrap').scrollHeight,
            })""")

    def test_01_culling_mounts_visible_only(self):
        # 裁剪生效：挂载卡 << 总卡数；剔除段占位块存在；合帧排空已启动
        m = self._metrics()
        total = len(self.system.graph()["cards"])
        self.assertEqual(self.N + 1, total)  # load.src＋N×load.body
        self.assertGreater(m["mounted"], 0)
        self.assertLess(m["mounted"], total)
        self.assertGreaterEqual(m["spacers"], 1)
        self.assertGreaterEqual(m["raf"], 1)
        # 列首卡在视口内——已挂载（load.src 顶部产卡）
        self.assertIsNotNone(
            self.page.query_selector('.card[data-card="load.src"]'))
        # 无页面错误
        self.assertEqual([], self.errors)

    def test_02_deep_scroll_no_blank_viewport(self):
        # 深滚（列中部）：视口内必须仍有已挂载卡（非纯占位空白——同质列均值
        # 估高精确）；列首卡被剔除
        before = self._metrics()
        self.page.evaluate(
            """() => {
                const w = document.getElementById('canvas-wrap');
                w.scrollTop = Math.round(w.scrollHeight / 2);
            }""")
        self.page.wait_for_function(
            "([prev]) => (window.__DS_RAF_BATCHED || 0) > prev",
            arg=[before["raf"]], timeout=10000)
        # 视口内有已挂载卡（无空白视口）
        visible = self.page.evaluate(
            """() => {
                const wrap = document.getElementById('canvas-wrap');
                const wr = wrap.getBoundingClientRect();
                let n = 0;
                wrap.querySelectorAll('.card[data-card]').forEach((el) => {
                    const r = el.getBoundingClientRect();
                    if (r.top < wr.bottom && r.bottom > wr.top) n += 1;
                });
                return n;
            }""")
        self.assertGreater(visible, 0)
        # 列首卡已剔除（未挂载）
        self.assertIsNone(
            self.page.query_selector('.card[data-card="load.src"]'))
        # 仍是部分挂载（非全量回退）
        after = self._metrics()
        self.assertLess(after["mounted"], self.N + 1)
        self.assertEqual([], self.errors)

    def test_03_scrolltocard_culled_path(self):
        # scrollToCard 跳转被剔除卡：列内估算纵位直滚＋合帧重挂后目标卡挂载
        target = "load.body%05d" % self.N
        self.assertIsNone(self.page.query_selector(
            '.card[data-card="%s"]' % target))
        self.page.evaluate("() => scrollToCard(%s)" % json.dumps(target))
        self.page.wait_for_selector(
            '.card[data-card="%s"]' % target, timeout=10000)
        # 目标卡位于视口附近（估算纵位滚动后经合帧重挂）
        near = self.page.evaluate(
            """(id) => {
                const wrap = document.getElementById('canvas-wrap');
                const wr = wrap.getBoundingClientRect();
                const el = wrap.querySelector('.card[data-card="' + id + '"]');
                if (!el) return false;
                const r = el.getBoundingClientRect();
                return r.top < wr.bottom + 400 && r.bottom > wr.top - 400;
            }""", target)
        self.assertTrue(near)
        self.assertEqual([], self.errors)


class CanvasStressSmokeTests(unittest.TestCase):
    """压测脚本冒烟（子进程缩小样 N=80；5000 体正式跑手动执行留证据）。"""

    def test_stress_smoke_reduced_n(self):
        out_dir = tempfile.mkdtemp(prefix="task18_smoke_")
        out = Path(out_dir) / "report.json"
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env.pop("PYTHONIOENCODING", None)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "canvas_stress.py"),
             "--n", "80", "--sample-seconds", "1.2", "--warmup-seconds", "0.5",
             "--out", str(out)],
            cwd=str(ROOT), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(0, proc.returncode,
                         "stdout=%s\nstderr=%s" % (proc.stdout[-2000:],
                                                   proc.stderr[-2000:]))
        self.assertTrue(out.exists())
        report = json.loads(out.read_text(encoding="utf-8"))
        # 标注（三处之一：JSON 标注字段）
        self.assertEqual(LABEL, report["标注"])
        # FPS 仅如实记录（>0 即采样链路通），不作达标判据
        self.assertGreater(report["fps"], 0.0)
        self.assertEqual(81, report["total_cards"])
        self.assertGreaterEqual(report["mounted_cards"], 1)
        self.assertLess(report["mounted_cards"], report["total_cards"])
        self.assertGreaterEqual(report["cull_spacers"], 1)
        self.assertGreaterEqual(report["raf_batched"], 1)
        self.assertEqual([], report["page_errors"])
        # stdout 汇总行含标注
        self.assertIn(LABEL, proc.stdout)


if __name__ == "__main__":
    unittest.main()
