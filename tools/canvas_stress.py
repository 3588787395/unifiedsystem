# -*- coding: utf-8 -*-
"""任务 18（P2-19 画布性能）5000 体压测脚本——自定性能目标（不作为文档达标判据，D-47 更正）。

绑定文本（逐字）：
- spec.md:135：`P2-19（Task 18）画布性能：**自定性能目标（不作为文档达标判据，D-47 更正）**；`
- tasks.md:147-148：`## Task 18｜P2-19 画布性能（自定工程指标）` /
  `- [ ] 18.1 压测目标保留，标注"自定性能目标，不作为文档达标判据"（D-47 更正）。`
- 审核项 19（independent-audit.md:262）：`19. **H20 性能**：画布加视口裁剪/虚拟化
  （只渲染可视区卡片 + 边），用 requestAnimationFrame 批量重绘；补一个 5000 体压测
  脚本记录 FPS。`
- D-47（spec-review-round1.md:388-389）：文档无「5000/2万体」要求——本脚本的
  5000 体目标为自定工程指标，FPS 仅如实记录，不作达标判据（无 pass/fail 门）。

脚本语义（审核项 19 第三交付物）：
- 生成 N 体单列压测 DSL（默认 5000：load.src 产 load.tick＋N×load.bodyNNNNN
  demo_sink 订阅——TYPE_META 域 common 非目录列键→卡列＝id 前缀 load，
  N 体同列＝纵向滚动压测轴；卡片语法不变）；
- 进程内真实服务（ThreadingHTTPServer＋WorkbenchHandler＋System——与
  run.py main() 同一处理器类；临时 definitions/audit/artifacts，零仓库污染）；
- Playwright Chromium 打开工作台→等待视口裁剪挂载首批卡→页内自动滚动
  （滚动触发源→requestCanvasRender 合帧重裁剪）→rAF 帧计数采样 FPS；
- 报告（stdout＋--out JSON）字段含：n、fps、frames、sample_seconds、
  mounted_cards（挂载卡数＝可视区＋缓冲）、cull_spacers（剔除段占位块数）、
  total_cards、raf_batched（window.__DS_RAF_BATCHED 合帧排空计数）、标注。
  三处（docstring/JSON 标注字段/stdout 汇总行）均标注：
  自定性能目标（不作为文档达标判据，D-47 更正）。
- 环境依赖缺失（playwright/chromium）明确失败（exit 1＋提示安装命令），不静默跳过。

用法：
    python tools/canvas_stress.py                       # 5000 体，采样 6s，报告到 stdout
    python tools/canvas_stress.py --n 5000 --sample-seconds 6 --out report.json
    python tools/canvas_stress.py --n 80 --sample-seconds 1.2   # 冒烟（电池内缩小样）
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402  进程内服务：与 run.py main() 同一 WorkbenchHandler
from run import System, WorkbenchHandler  # noqa: E402
from engine.time_source import BacktestClock  # noqa: E402

LABEL = "自定性能目标（不作为文档达标判据，D-47 更正）"


def _stream(name, schema, semantics="Snapshot", capacity=8):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def build_stress_dsl(n):
    """N 体单列压测 DSL：load.src→load.tick→N×demo_sink（前缀 load 同列）。"""
    bodies = [{
        "id": "load.src", "type": "demo_mapper",
        "subscribe": [], "produce": ["load.tick"],
    }]
    for i in range(1, n + 1):
        bodies.append({
            "id": "load.body%05d" % i, "type": "demo_sink",
            "subscribe": ["load.tick"], "produce": [],
        })
    return {
        "version": "v1",
        "name": "task18_canvas_stress",
        "streams": [
            # 流名 load.tick；schema kind＝demo.mapped（demo_mapper 产出 kind 硬编码）
            _stream("load.tick", ["demo.mapped"], capacity=512),
            _stream("timer.ticks", ["timer.tick"], capacity=64),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                    semantics="Command", capacity=32),
        ],
        "bodies": bodies,
    }


def _page_metrics(page):
    return page.evaluate(
        """() => ({
            mounted: document.querySelectorAll('#columns .card[data-card]').length,
            spacers: document.querySelectorAll('#columns .card-cull').length,
            raf: window.__DS_RAF_BATCHED || 0,
            scrollTop: document.getElementById('canvas-wrap').scrollTop,
            scrollHeight: document.getElementById('canvas-wrap').scrollHeight,
        })""")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="任务 18（P2-19）画布压测——" + LABEL)
    parser.add_argument("--n", type=int, default=5000,
                        help="压测体数（demo_sink 卡），默认 5000")
    parser.add_argument("--sample-seconds", type=float, default=6.0,
                        help="FPS 采样时长秒，默认 6.0")
    parser.add_argument("--warmup-seconds", type=float, default=1.5,
                        help="采样前自动滚动预热秒，默认 1.5")
    parser.add_argument("--interval", type=float, default=0.05,
                        help="引擎推进间隔秒，默认 0.05")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", default=None,
                        help="JSON 报告写出路径（可选）")
    args = parser.parse_args(argv)

    t_start = time.time()
    dsl = build_stress_dsl(args.n)
    tmp = tempfile.TemporaryDirectory(prefix="task18_stress_")
    system = System(
        interval=args.interval,
        definitions_root=os.path.join(tmp.name, "definitions"),
        audit_path=os.path.join(tmp.name, "audit.jsonl"),
        artifacts_dir=os.path.join(tmp.name, "artifacts"),
        clock=BacktestClock(0.0),
        advance_step=1.2,
        dsl=copy.deepcopy(dsl),
        seed=args.seed,
    )
    for _ in range(2):
        system.pump()
    server = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
    server.system = system
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:%d" % port

    try:
        try:
            from playwright.sync_api import sync_playwright
        except Exception as exc:
            print("[压测] playwright 不可用（python -m pip install playwright）: %s" % exc,
                  file=sys.stderr)
            print("[压测] " + LABEL, file=sys.stderr)
            return 1
        pw = sync_playwright().start()
        try:
            browser = pw.chromium.launch()
        except Exception as exc:
            pw.stop()
            print("[压测] chromium 缺失（python -m playwright install chromium）: %s" % exc,
                  file=sys.stderr)
            print("[压测] " + LABEL, file=sys.stderr)
            return 1

        page = browser.new_page(viewport={"width": 1600, "height": 900})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        t_goto = time.time()
        page.goto(base + "/")
        # 等待首批挂载卡（视口裁剪后≈可视区＋缓冲的少量卡）＋合帧排空启动；
        # 未实测卡首见先挂载实测（零漏挂保证）——大 N 首绘（全量实测一遍）
        # 成本随 N 增长，等待上限随 N 缩放并如实记录 first_paint_seconds
        wait_ms = int(30000 + args.n * 40)
        page.wait_for_function(
            """() => document.querySelectorAll('#columns .card[data-card]').length > 0
                   && (window.__DS_RAF_BATCHED || 0) >= 1""",
            timeout=wait_ms)
        first_paint_seconds = time.time() - t_goto
        # 页内自动滚动（滚动触发源→rAF 合帧重裁剪——与真实用户滚动同链路）
        page.evaluate(
            """() => {
                window.__stress_scroll = setInterval(() => {
                    const w = document.getElementById('canvas-wrap');
                    w.scrollTop = (w.scrollTop + 160) % Math.max(1, w.scrollHeight);
                }, 100);
            }""")
        if args.warmup_seconds > 0:
            time.sleep(args.warmup_seconds)
        # rAF 帧计数采样（采样期间自动滚动持续——重裁剪/重挂载/重绘路径满载）
        frames = page.evaluate(
            """(ms) => new Promise(resolve => {
                let n = 0;
                const t0 = performance.now();
                function tick() {
                    n += 1;
                    if (performance.now() - t0 >= ms) resolve(n);
                    else requestAnimationFrame(tick);
                }
                requestAnimationFrame(tick);
            })""", int(args.sample_seconds * 1000))
        page.evaluate("() => clearInterval(window.__stress_scroll)")
        metrics = _page_metrics(page)
        browser.close()
        pw.stop()

        total_cards = len(system.graph()["cards"])
        fps = frames / args.sample_seconds if args.sample_seconds > 0 else 0.0
        report = {
            "task": "task18-canvas-stress",
            "标注": LABEL,
            "note": "FPS 仅如实记录，不作达标判据（无 pass/fail 门）；环境差异敏感",
            "n": args.n,
            "fps": round(fps, 2),
            "frames": frames,
            "sample_seconds": args.sample_seconds,
            "warmup_seconds": args.warmup_seconds,
            "first_paint_seconds": round(first_paint_seconds, 2),
            "engine_interval": args.interval,
            "total_cards": total_cards,
            "mounted_cards": metrics["mounted"],
            "cull_spacers": metrics["spacers"],
            "raf_batched": metrics["raf"],
            "scroll_height": metrics["scrollHeight"],
            "viewport": "1600x900",
            "page_errors": errors,
            "elapsed_seconds": round(time.time() - t_start, 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        text = json.dumps(report, ensure_ascii=False, indent=2)
        print(text)
        print("[压测] 汇总：N=%d 体，FPS=%.2f（采样 %.1fs，挂载卡 %d/%d，剔除段占位 %d，rAF 合帧排空 %d 次）——%s"
              % (args.n, fps, args.sample_seconds, metrics["mounted"], total_cards,
                 metrics["spacers"], metrics["raf"], LABEL))
        if errors:
            print("[压测] 页面错误（如实记录）：%s" % "; ".join(errors[:5]), file=sys.stderr)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(text + "\n", encoding="utf-8")
            print("[压测] JSON 报告已写出：%s" % out_path)
        return 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        try:
            tmp.cleanup()
        except OSError as exc:
            # Windows 下请求线程仍持临时文件句柄的收尾竞态——不影响报告
            print("[压测] 临时目录清理竞态（不影响结果）：%s" % exc, file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
