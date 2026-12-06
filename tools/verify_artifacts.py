# -*- coding: utf-8 -*-
"""CI 产物哈希校验器（任务 2 / v3-7 H29；spec §4 裁定点 5 终局口径）。

口径（doc C:258-259「CI 校验：重新生成→比对哈希→不一致即失败」；
C:311-321 §7.3/§7.4 人工防错七机制之「CI 哈希校验」；C:359-360 A5 确定性/
A6 生成标记哈希头＋CI 校验）：

对每一定义（definitions 库内；designs.<slug> 设计轨记录除外——store 自有
命名约定，无产物校验对象）：
  1. 载入   DefinitionStore.get（库内既有读取口）；
  2. 校验   bodies.designer.ValidatorBody.validate_definition_payload
            纯函数（与 store.validate_definition 同一语义源：schema 全字段
            ＋linter；深拷贝、不落盘、绝不抛出——不走会改状态的
            validate_definition 生命周期口）；
  3. 测试   DefinitionStore._run_suites（删除检验基线同款内部只读套件
            执行器；含「生成一致性」套件＝门禁③同源重生成对锁，H10
            四项失败详情）。仅当记录带产物锁时执行——无锁记录该套件
            必败，属「未生成」而非「不一致」，跳过并记注；
  4. 生成→再生成→字节级比对   config.generate.write_artifact_tree 既有
            纯写函数落两棵临时树（一律 tempfile，绝不写真实 artifacts）：
            a. 两树逐文件字节比对——确定性（A5：连续两次生成逐字节相同）；
            b. 重生成树 vs 落盘产物树逐文件字节比对——手改检测（C:313，
               定位到 定义/文件；文件相对路径含目标段，与落盘 manifest
               一并纳入比对——manifest 无时间戳、内容可重放）。

对每一已发布版本（releases/*.json）：
  5. 记录哈希 vs 重生成哈希   发布时随树落盘的 per-version manifest
            （artifacts/<定义名>/<版本>/manifest.json，write_artifact_tree
            唯一写者）逐目标 sha256 与发布快照重生成 sha256 比对；不一致
            即失败项（定位 定义/版本/目标）；产物记录缺失按 fail-closed
            记失败项（已发布版本无产物记录即不可校验）；发布快照无图 DSL
            时跳过并计数（设计轨发布无产物可校验）。

链 C（任务 12 / P12-H30 判据 5）：引擎基线完整性——tools/engine_baseline.json
  九文件 sha256 清单对 engine/*.py 活算比对（doc A:297 引擎常数；共享单一
  语义源 tools/engine_baseline.py——与 run.py status_view 引擎不变指示
  同 import，零旁路）；基线缺失/文件集异/哈希异任一 → 「[不一致]」定位
  失败项（fail-closed 非静默）；通过则记注。CI 步既有 --all 全量模式
  自动覆盖（.github/workflows/ci.yml 零改动）。

退出码：全部通过或无可校验项 → 0（干净仓库非错误，判据 1）；任一失败项
→ 1（doc C:258「不一致即失败」）；用法错误 → 2（argparse 口径）。

只读声明：不写 definitions/、artifacts/、audit（--audit-path 仅与
config.cli 接口对齐保留，不落任何审计行）；枚举取 store._scan_ids——
read_index 在 index.json 缺失时会经 refresh_index 补写
definitions/index.json，故不取该口；临时树仅落 tempfile.mkdtemp()。

零旁路：校验/套件/生成全部复用既有管线函数，与门禁③（bodies/gate.py
生成一致性）、_suite_generation、删除检验基线同一语义源，无平行实现；
不新增内部流/遥测通道（spec §3 单一数据通道）。

用法（CI 步与本地同形，.github/workflows/ci.yml）：
  python -X utf8 tools/verify_artifacts.py --all \
      [--definitions-root DIR] [--artifacts-dir DIR] [--audit-path FILE]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bodies.designer import ValidatorBody  # noqa: E402（ROOT 引导后导入）
from config.definition_store import DefinitionStore  # noqa: E402
from config.generate import _path_safe, write_artifact_tree  # noqa: E402
# 链 C（任务 12 / P12-H30 判据 5）：引擎基线活算——共享单一语义源
# （与 run.py status_view 同 import；仅 stdlib）。
from tools.engine_baseline import check_integrity  # noqa: E402

PROG = "tools/verify_artifacts.py"
FINDING_PREFIX = "[不一致]"
NOTE_PREFIX = "[verify]"
# 与 DefinitionStore.generate_artifacts 同缺省（definition 无 targets 时，:1717）
DEFAULT_TARGETS = ["execution-plan"]


def build_parser():
    """argparse 构建：--all 全量校验模式＋与 config.cli 同形注入旗标。"""
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="CI 产物哈希校验：重新生成→比对哈希→不一致即失败"
                    "（doc C:258）。对每定义 载入→校验→测试→生成→再生成→"
                    "字节级比对；对已发布版本 记录哈希 vs 重生成哈希。"
                    "只读工具：不写 definitions/、artifacts/、audit。",
        epilog="示例（CI 步同形）：python -X utf8 tools/verify_artifacts.py "
               "--all --definitions-root definitions --artifacts-dir artifacts",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="校验全部定义与已发布版本（当前唯一模式）")
    parser.add_argument(
        "--definitions-root", default="definitions",
        help="定义库根目录（缺省仓库根 definitions/）")
    parser.add_argument(
        "--artifacts-dir", default="artifacts",
        help="artifacts 目录（产物树锚点；缺省仓库根 artifacts/）")
    parser.add_argument(
        "--audit-path", default="artifacts/audit.jsonl",
        help="接口对齐保留（与 config.cli 同形）：本工具只读，不写审计")
    return parser


# ---- 工具函数（全部复用既有管线件；无平行实现） ----


def _abspath(path):
    return str(path) if os.path.isabs(str(path)) else os.path.abspath(str(path))


def _graph_of(definition):
    """记录口径的图 DSL（非 dict 或空即 None——设计轨/无图记录）。"""
    graph = (definition or {}).get("graph")
    return graph if isinstance(graph, dict) and graph else None


def _targets_of(definition):
    """生成目标口径：definition.targets（store.generate_artifacts 同源），
    缺省与 :1717 同为 ["execution-plan"]。"""
    targets = (definition or {}).get("targets")
    if isinstance(targets, list) and targets:
        return [str(item) for item in targets]
    return list(DEFAULT_TARGETS)


def _tree_files(root):
    """目录树快照 {相对路径(POSIX 分隔): 字节}——manifest.json 一并纳入。"""
    files = {}
    if not os.path.isdir(root):
        return files
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            with open(full, "rb") as handle:
                files[rel] = handle.read()
    return files


def _compare_trees(expected_root, actual_root, location, findings, kind):
    """逐文件字节级比对（缺失/多余/字节差均记失败项，fail-closed）。

    kind="determinism"：两次重生成比对（A5 确定性）；
    kind="disk"：落盘产物树 vs 重生成比对（C:313 手改检测，含定位）。
    """
    expected = _tree_files(expected_root)
    actual = _tree_files(actual_root)
    if not actual:
        findings.append("%s %s：产物树缺失（%s）" % (
            FINDING_PREFIX, location, actual_root))
        return
    set_label = ("两次生成文件集不一致（非确定性）" if kind == "determinism"
                 else "落盘与重生成文件集不一致")
    for rel in sorted(set(expected) - set(actual)):
        findings.append("%s %s 文件 %s：重生成有而%s缺失——%s" % (
            FINDING_PREFIX, location, rel,
            "落盘" if kind == "disk" else "第二次生成", set_label))
    for rel in sorted(set(actual) - set(expected)):
        findings.append("%s %s 文件 %s：%s有而重生成无此文件——%s" % (
            FINDING_PREFIX, location, rel,
            "落盘" if kind == "disk" else "第二次生成", set_label))
    for rel in sorted(set(expected) & set(actual)):
        left, right = expected[rel], actual[rel]
        if left == right:
            continue
        offset = 0
        for left_byte, right_byte in zip(left, right):
            if left_byte != right_byte:
                break
            offset += 1
        summary = ("落盘与重生成字节不一致（手改检测，C:313）"
                   if kind == "disk" else "两次生成字节不一致（非确定性，A5）")
        size_note = (("重生成 %d 字节，落盘 %d 字节" if kind == "disk"
                      else "第一次生成 %d 字节，第二次生成 %d 字节")
                     % (len(left), len(right)))
        findings.append("%s %s 文件 %s：%s（%s，首差字节偏移 %d）" % (
            FINDING_PREFIX, location, rel, summary, size_note, offset))


def _record_tree_root(record, artifacts_dir):
    """记录口径的落盘树根：产物锁 baseDir（生成时 write_artifact_tree
    唯一写者记录）为主，缺则按 <artifacts>/<定义名>/<版本> 兜底（同写者
    口径：dsl.name 缺省 design、dsl.version 缺省 v1）。"""
    lock = record.get("artifacts") or {}
    base_dir = lock.get("baseDir") or ""
    if base_dir:
        return _abspath(base_dir)
    graph = _graph_of(record.get("definition")) or {}
    return _abspath(os.path.join(
        str(artifacts_dir),
        _path_safe(str(graph.get("name") or "design")),
        _path_safe(str(graph.get("version") or "v1"))))


def _tree_targets_sha(manifest_path):
    """manifest.json → {目标: sha256}（write_artifact_tree 唯一写者形态：
    artifacts 列表逐项含 target/sha256，:2085-2094）。"""
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    return {
        str(entry.get("target")): str(entry.get("sha256") or "")
        for entry in manifest.get("artifacts") or []
        if isinstance(entry, dict)
    }


# ---- 校验链 ----


def _verify_definition(store, def_id, artifacts_dir, workdir,
                       notes, findings, stats):
    """链 A：载入→校验→测试→生成→再生成→字节级比对（只读）。"""
    record = store.get(def_id)
    definition = record.get("definition") or {}
    graph = _graph_of(definition)
    location = "定义 %s" % def_id

    # designs.<slug> 设计轨记录（store 自有命名约定，:1960/:2009）：
    # 无产物校验对象，跳过（不参与链 A/链 B）。
    if def_id.startswith("designs."):
        notes.append("%s %s：设计轨记录（designs.*）——无产物校验对象，跳过" % (
            NOTE_PREFIX, location))
        stats["design_skipped"] += 1
        return record

    # 阶段 2：校验（ValidatorBody 纯函数，与生命周期 validate 同语义源）
    verdict = ValidatorBody.validate_definition_payload(definition)
    if verdict.get("errors"):
        findings.append("%s %s 校验未过（schema）：%s" % (
            FINDING_PREFIX, location,
            "; ".join(str(item) for item in verdict["errors"][:3])))
    else:
        lint = verdict.get("lint") or {}
        if lint and not lint.get("ok"):
            issues = "; ".join(
                str(item.get("message") or item)
                if isinstance(item, dict) else str(item)
                for item in (lint.get("issues") or [])[:3])
            findings.append("%s %s 校验未过（linter error 级）：%s%s" % (
                FINDING_PREFIX, location,
                lint.get("error") or "图 lint 存在 error 级问题",
                ("；" + issues) if issues else ""))

    lock = record.get("artifacts") or {}
    # 锁内目标保持生成时插入序（dict 序＝write_artifact_tree 写入序，
    # manifest targets 列表逐字节可比对的前提）
    locked_targets = [str(item) for item in (lock.get("targets") or {})]
    if not graph or not locked_targets:
        notes.append("%s %s：未生成（无图 DSL 或无产物锁）——仅载入＋校验" % (
            NOTE_PREFIX, location))
        stats["no_lock_skipped"] += 1
        return record
    stats["definitions"] += 1

    # 阶段 3：测试（_run_suites 内部只读执行器，删除检验基线同款；
    # 含「生成一致性」＝门禁③同源重生成对锁）
    results = store._run_suites(record, None)
    stats["suites_run"] += len(results.get("suitesRun") or [])
    for suite_name in results.get("suitesRun") or []:
        suite = (results.get("suites") or {}).get(suite_name) or {}
        if suite.get("passed"):
            continue
        detail = str(suite.get("error") or "")
        failures = suite.get("failures") or []
        if not detail and failures and isinstance(failures[0], dict):
            first = failures[0]
            detail = "%s：期望 %s，实得 %s" % (
                first.get("input") or "?", first.get("expected") or "?",
                first.get("actual") or "?")
        findings.append("%s %s 套件 %s 未过：%s" % (
            FINDING_PREFIX, location, suite_name, detail or "套件未通过"))

    # 阶段 4：生成→再生成→字节级比对（临时树，绝不写真实 artifacts）
    targets = _targets_of(definition) or locked_targets
    first_base = os.path.join(workdir, "regen_first")
    second_base = os.path.join(workdir, "regen_second")
    tree_first = write_artifact_tree(graph, first_base, targets=targets)
    tree_second = write_artifact_tree(graph, second_base, targets=targets)
    # write_artifact_tree 返回 root 已含 name/version 层（<base>/<name>/<版本>）
    # ——与记录 baseDir（树根）同层对齐，比对才同构
    _compare_trees(tree_first["root"], tree_second["root"],
                   location, findings, "determinism")
    _compare_trees(tree_first["root"], _record_tree_root(record, artifacts_dir),
                   location, findings, "disk")
    return record


def _verify_release(release_path, def_id, artifacts_dir, workdir,
                    notes, findings, stats):
    """链 B：对已发布版本——记录哈希 vs 重生成哈希（fail-closed）。"""
    with open(release_path, encoding="utf-8") as handle:
        release = json.load(handle)
    version = str(release.get("version") or "")
    location = "定义 %s 版本 %s" % (def_id, version)
    definition = release.get("definition") or {}
    graph = _graph_of(definition)
    if not graph:
        notes.append("%s %s：发布快照无图 DSL——无产物可校验，跳过" % (
            NOTE_PREFIX, location))
        stats["releases_skipped"] += 1
        return
    targets = _targets_of(definition)
    regen_root = os.path.join(workdir, "release", _path_safe(version or "unknown"))
    tree = write_artifact_tree(graph, regen_root, targets=targets)
    disk_root = _abspath(os.path.join(
        str(artifacts_dir),
        _path_safe(str(graph.get("name") or "design")),
        _path_safe(str(graph.get("version") or "v1"))))
    recorded_manifest = os.path.join(disk_root, "manifest.json")
    if not os.path.isfile(recorded_manifest):
        findings.append("%s %s：发布产物记录缺失（无 %s）——不可校验，fail-closed" % (
            FINDING_PREFIX, location, recorded_manifest))
        stats["releases"] += 1
        return
    recorded = _tree_targets_sha(recorded_manifest)
    regenerated = _tree_targets_sha(tree["manifest"])
    for target in targets:
        left = str(regenerated.get(target) or "")
        right = str(recorded.get(target) or "")
        if left != right:
            findings.append(
                "%s %s 目标 %s：记录哈希 %s ≠ 重生成哈希 %s（发布时落盘 "
                "manifest vs 发布快照重生成）" % (
                    FINDING_PREFIX, location, target,
                    right or "（缺失）", left or "（缺失）"))
    _compare_trees(tree["root"], disk_root, location, findings, "disk")
    stats["releases"] += 1


def verify(options):
    """全量校验（只读）：返回 (失败项列表, 注记列表, 统计)。"""
    definitions_root = _abspath(options.definitions_root)
    artifacts_dir = options.artifacts_dir
    store = DefinitionStore(root=definitions_root, artifacts_dir=artifacts_dir)
    notes = ["%s 定义库：%s；产物目录：%s" % (
        NOTE_PREFIX, definitions_root, artifacts_dir)]
    findings = []
    stats = {
        "definitions": 0, "design_skipped": 0, "no_lock_skipped": 0,
        "releases": 0, "releases_skipped": 0, "suites_run": 0,
    }
    # 枚举取 _scan_ids（只读；read_index 缺 index 会经 refresh_index
    # 补写 definitions/index.json——CI 只读校验不取该口）
    for def_id in store._scan_ids():
        workdir = tempfile.mkdtemp(prefix="verify_artifacts_")
        try:
            record = _verify_definition(
                store, def_id, artifacts_dir, workdir, notes, findings, stats)
            if def_id.startswith("designs."):
                continue
            releases_dir = store._releases_dir(record)
            if not os.path.isdir(releases_dir):
                continue
            for name in sorted(os.listdir(releases_dir)):
                if not name.endswith(".json"):
                    continue
                _verify_release(os.path.join(releases_dir, name), def_id,
                                artifacts_dir, workdir, notes, findings, stats)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
    # 链 C（任务 12 / P12-H30 判据 5）：引擎基线完整性——基线文件
    # tools/engine_baseline.json 九文件 sha256 清单对 engine/*.py 活算
    # 比对（A:297；共享语义源 tools/engine_baseline.py）；基线缺失/
    # 文件集异/哈希异 → 「[不一致]」定位失败项（fail-closed）；退出码
    # 口径不变（findings→1）；CI --all 全量步自动覆盖，workflow 零改动。
    engine_ok, engine_detail = check_integrity(
        Path(ROOT) / "engine", Path(ROOT) / "tools" / "engine_baseline.json")
    if engine_ok:
        notes.append("%s 引擎基线：%s" % (NOTE_PREFIX, engine_detail))
    else:
        findings.append("%s 引擎基线：%s" % (FINDING_PREFIX, engine_detail))
    return findings, notes, stats


def main(argv=None):
    """入口：退出码 0＝全部一致/无可校验项；1＝存在失败项；2＝用法错误。"""
    parser = build_parser()
    options = parser.parse_args(argv)
    if not options.all:
        parser.error("--all 为当前唯一模式（CI 全量校验；用法见 --help）")
    findings, notes, stats = verify(options)
    for line in notes:
        print(line)
    for line in findings:
        print(line)
    print("%s 结论：%d 项不一致（定义 %d 受检，设计轨跳过 %d，未生成跳过 %d；"
          "发布版本受检 %d，无图跳过 %d；套件执行 %d 次）——%s" % (
              NOTE_PREFIX, len(findings), stats["definitions"],
              stats["design_skipped"], stats["no_lock_skipped"],
              stats["releases"], stats["releases_skipped"],
              stats["suites_run"],
              "存在不一致，CI 失败（退出码 1）" if findings
              else "全部一致（退出码 0）"))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
