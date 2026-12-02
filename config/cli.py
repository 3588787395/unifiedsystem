# -*- coding: utf-8 -*-
"""任务 1（v3-7 H28 CLI 定义入口）：四入口补齐——批量/脚本/CI 入口。

doc 锚点：
- doc C §4.2:170-179（四入口表）：:175「批量/脚本/CI｜走 Definition API；无旁路」、
  :179「无入口可绕过管线；无入口可直接写生成物」；
- doc D §4.5:255-259（零 CLI 依赖）：:259「CLI 是批量/CI/自动化的补充，不是主路径」。

本模块是薄 argv 适配层，零业务逻辑、零旁路、零平行实现：每个子命令构造与
HTTP 处理器完全相同的 (kind, payload) 调 run.System.definition_http——HTTP
路由（run.py /api/definitions* 各处理器）同一方法、同一 sys.lifecycle 六体
同步排空（RegistryBody/TesterBody/GateBody/AuditBody/DefinitionBrowserBody/
AiGatewayBody）、同一 DefinitionStore / bodies.gate / bodies.tester /
config.generate 既有函数；审计经既有 AuditBody 落盘（audit.jsonl 唯一写者）。

子命令 → 生命周期动作（HTTP 路由同形，run.py LIFECYCLE_ACTIONS 同表）：
    create    → create_definition   （HTTP POST   /api/definitions）
    update    → patch_definition     （HTTP PATCH  /api/definitions/{id}）
    delete    → archive_definition   （HTTP DELETE /api/definitions/{id}）
    validate  → validate             （HTTP POST   /api/definitions/{id}/validate）
    test      → run_tests            （HTTP POST   /api/definitions/{id}/test）
    generate  → generate             （HTTP POST   /api/definitions/{id}/generate）
    publish   → publish              （HTTP POST   /api/definitions/{id}/publish；
                                       GateBody 四门禁全过才落 releases/）
    rollback  → rollback_design      （HTTP POST   /api/designer/rollback 同管线）
    lifecycle → 任意生命周期动作透传 （HTTP POST   /api/designer/event {kind,payload}
                                       同形；restore/review/deletion_check/
                                       migrate_designs/write_migration 等全可达）

约定：
- JSON 输入统一口径：'@文件路径' 读文件、'-' 读 stdin、其余按 JSON 字面量；
- expectedVersion 强制（store._check_lock 乐观锁同口径）：update/delete 须带
  --expected-version（缺省 exit 2）；lifecycle 透传的 patch_definition/
  archive_definition/restore_definition 载荷须含整数 expectedVersion；
- 退出码：0=成功（HTTP 200 等价）；1=域拒绝（门禁阻断/冲突/校验失败等——
  stdout 仍输出完整 JSON 应答，stderr 含拒绝原因）；2=用法错误。

用法示例：
    python -m config.cli create @def.json --definitions-root DIR
    python -m config.cli publish strategies.alpha --note "首次发布"
    python -m config.cli update strategies.alpha --patch '{"name":"beta"}' \\
        --expected-version 3
    python -m config.cli rollback 7
    python -m config.cli lifecycle restore_definition \\
        --payload '{"id":"strategies.alpha","expectedVersion":2}'
"""

from __future__ import annotations

import argparse
import json
import sys

PROG = "python -m config.cli"
DEFAULT_OPERATOR = "cli"

# 乐观锁动作（store._check_lock 同口径：缺 expectedVersion/过期/非整数 → 409）。
# CLI 入口先行强制（exit 2），脚本快速失败不触管线；管线内 _check_lock 仍是
# 最终裁决（双层口径一致，无旁路）。
LOCK_KINDS = ("patch_definition", "archive_definition", "restore_definition")


class CliUsageError(Exception):
    """CLI 用法错误（退出码 2）：JSON 非法 / 乐观锁参数缺失等入口级拒绝。"""


def _load_json_arg(value, flag):
    """JSON 输入统一解析：'@文件路径' 读文件、'-' 读 stdin、其余按 JSON 字面量。

    非法 JSON 抛 CliUsageError（exit 2——入口拒绝，不触管线不落审计）。
    """
    text = value
    if text == "-":
        text = sys.stdin.read()
    elif isinstance(text, str) and text.startswith("@"):
        path = text[1:]
        try:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            raise CliUsageError("%s 文件读取失败（%s）：%s" % (flag, path, exc))
    try:
        return json.loads(text)
    except ValueError as exc:
        raise CliUsageError("%s 不是合法 JSON：%s" % (flag, exc))


def build_parser():
    """argparse 构建：九子命令（v3-7 tasks.md 任务 1 逐字）＋通用注入旗标。

    通用旗标挂各子命令（parents），置于子命令之后（批量脚本习惯：
    python -m config.cli publish <id> --note x --definitions-root DIR）。
    """
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--definitions-root", default=None,
        help="定义库根目录（缺省仓库根 definitions/，同 run.System 缺省锚定不随 CWD 漂移）")
    common.add_argument(
        "--artifacts-dir", default=None,
        help="artifacts 目录（产物树/审计锚点；缺省仓库根 artifacts/）")
    common.add_argument(
        "--audit-path", default=None,
        help="审计文件路径（缺省 <artifacts-dir>/audit.jsonl；经既有 AuditBody 落盘）")
    common.add_argument(
        "--operator", default=DEFAULT_OPERATOR,
        help="操作者（审计留痕 operator；缺省 %s）" % DEFAULT_OPERATOR)

    json_arg = "'@文件' / '-'(stdin) / JSON 字面量"
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="统一体定义库 CLI（批量/脚本/CI 入口）——四入口同一管线："
                    "子命令经 run.System.definition_http 走与 HTTP 处理器完全相同的 "
                    "sys.lifecycle 六体管线（无旁路、无平行实现；doc C §4.2:170-179，"
                    "doc D §4.5:255-259）",
        epilog="JSON 输入口径：%s。示例：python -m config.cli publish "
               "strategies.alpha --note 首次发布" % json_arg,
    )
    sub = parser.add_subparsers(dest="subcommand", metavar="<子命令>", required=True)

    p = sub.add_parser(
        "create", parents=[common],
        help="新建定义（create_definition；同 POST /api/definitions）")
    p.add_argument("definition", help="定义 JSON（%s）" % json_arg)

    p = sub.add_parser(
        "update", parents=[common],
        help="修改定义（patch_definition；同 PATCH /api/definitions/{id}；expectedVersion 强制）")
    p.add_argument("id", help="定义 id（如 strategies.alpha）")
    p.add_argument("--patch", required=True, help="patch JSON（%s）" % json_arg)
    p.add_argument(
        "--expected-version", type=int, required=True, dest="expected_version",
        help="乐观锁：记录当前 rev 修订号（强制；不符 409 拒绝）")

    p = sub.add_parser(
        "delete", parents=[common],
        help="删除/归档定义（archive_definition；同 DELETE /api/definitions/{id}；软删除可恢复）")
    p.add_argument("id", help="定义 id")
    p.add_argument(
        "--expected-version", type=int, required=True, dest="expected_version",
        help="乐观锁：记录当前 rev 修订号（强制；不符 409 拒绝）")

    p = sub.add_parser(
        "validate", parents=[common],
        help="校验定义（validate；同 POST /api/definitions/{id}/validate）")
    p.add_argument("id", help="定义 id")

    p = sub.add_parser(
        "test", parents=[common],
        help="跑测试套件（run_tests；同 POST /api/definitions/{id}/test；结果回写 Tested）")
    p.add_argument("id", help="定义 id")
    p.add_argument("--suites", default=None, help="套件名 JSON 数组（缺省全套件；%s）" % json_arg)

    p = sub.add_parser(
        "generate", parents=[common],
        help="生成产物（generate；同 POST /api/definitions/{id}/generate；sha256 锁定）")
    p.add_argument("id", help="定义 id")
    p.add_argument("--targets", default=None, help="生成目标 JSON 数组（缺省定义 targets；%s）" % json_arg)

    p = sub.add_parser(
        "publish", parents=[common],
        help="发布定义（publish；同 POST /api/definitions/{id}/publish；GateBody 四门禁全过才落 releases/）")
    p.add_argument("id", help="定义 id")
    p.add_argument("--note", default="", help="发布说明（入 releaseMeta.note）")
    p.add_argument(
        "--release-meta", default=None, dest="release_meta",
        help="发布元数据 JSON 对象（与 --note 合并；%s）" % json_arg)
    p.add_argument(
        "--version", default="",
        help="请求版本（载荷同形 HTTP；实际发布版本取记录 version——门禁②主版本比对口径）")

    p = sub.add_parser(
        "rollback", parents=[common],
        help="回滚设计版本（rollback_design；同 POST /api/designer/rollback 同管线函数；digest 校验）")
    p.add_argument("version", help="设计版本号（整数；如 7）")

    p = sub.add_parser(
        "lifecycle", parents=[common],
        help="任意生命周期动作透传（同 POST /api/designer/event {kind, payload}；"
             "restore/review/deletion_check/migrate_designs 等全可达；"
             "乐观锁动作载荷须含整数 expectedVersion）")
    p.add_argument(
        "kind",
        help="生命周期动作（run.LIFECYCLE_ACTIONS 同表：create_definition/"
             "patch_definition/archive_definition/restore_definition/validate/"
             "run_tests/generate/publish/migrate_designs/publish_design/"
             "rollback_design/write_migration/review/deletion_check；未知动作 400 拒绝）")
    p.add_argument(
        "--payload", required=True,
        help="动作载荷 JSON 对象（%s）" % json_arg)
    return parser


def build_command(args):
    """已解析 argv → (kind, payload)：载荷与 HTTP 处理器逐键同形（无旁路）。"""
    sub = args.subcommand
    if sub == "create":
        return "create_definition", {
            "definition": _load_json_arg(args.definition, "definition"),
        }
    if sub == "update":
        return "patch_definition", {
            "id": args.id,
            "patch": _load_json_arg(args.patch, "--patch"),
            "expectedVersion": args.expected_version,
        }
    if sub == "delete":
        return "archive_definition", {
            "id": args.id,
            "expectedVersion": args.expected_version,
        }
    if sub == "validate":
        return "validate", {"id": args.id}
    if sub == "test":
        suites = (
            _load_json_arg(args.suites, "--suites")
            if args.suites is not None else None)
        return "run_tests", {"id": args.id, "suites": suites}
    if sub == "generate":
        targets = (
            _load_json_arg(args.targets, "--targets")
            if args.targets is not None else None)
        return "generate", {"id": args.id, "targets": targets}
    if sub == "publish":
        release_meta = {}
        if args.release_meta is not None:
            release_meta = _load_json_arg(args.release_meta, "--release-meta")
            if not isinstance(release_meta, dict):
                raise CliUsageError("--release-meta 必须是 JSON 对象")
        if args.note:
            release_meta = dict(release_meta)
            release_meta["note"] = args.note
        return "publish", {
            "id": args.id,
            "version": str(args.version or ""),
            "releaseMeta": release_meta,
        }
    if sub == "rollback":
        return "rollback_design", {"version": str(args.version)}
    if sub == "lifecycle":
        payload = _load_json_arg(args.payload, "--payload")
        if not isinstance(payload, dict):
            raise CliUsageError("--payload 必须是 JSON 对象")
        kind = str(args.kind)
        if kind in LOCK_KINDS:
            lock = payload.get("expectedVersion")
            if not isinstance(lock, int) or isinstance(lock, bool):
                raise CliUsageError(
                    "%s 载荷须含整数 expectedVersion（乐观锁强制；当前 %r）"
                    % (kind, lock))
        return kind, payload
    raise CliUsageError("未知子命令 %r（--help 查看全部子命令）" % (sub,))


def _emit(body):
    """stdout 输出完整 JSON 应答（机器可解析；成功失败均输出）。"""
    sys.stdout.write(json.dumps(
        body, ensure_ascii=False, indent=2, sort_keys=True))
    sys.stdout.write("\n")
    sys.stdout.flush()


def _emit_error(kind, body, status):
    """stderr 输出拒绝原因（门禁阻断逐条 detail / 域错误 error）。"""
    lines = ["config.cli: %s 被拒绝（HTTP %s 等价；error_kind=%s）"
             % (kind, status, body.get("error_kind"))]
    for reason in body.get("reasons") or []:
        lines.append("  - %s" % reason)
    if body.get("error"):
        lines.append("  - %s" % body.get("error"))
    sys.stderr.write("\n".join(lines) + "\n")
    sys.stderr.flush()


def execute(kind, payload, options):
    """执行：构造 run.System → definition_http（HTTP 处理器同一方法）→ 退出码。

    run 惰性导入：--help/用法错误不加载平台（CLI 冷启动快速失败）。
    System 逐命令构造（零 I/O 装配）：批量=脚本层逐命令调用，每命令独立
    事务边界，审计经 AuditBody 落盘（audit.jsonl 唯一写者）。
    """
    import run  # 惰性：平台装配（bodies/config/engine 全量）
    system = run.System(
        definitions_root=options.definitions_root,
        audit_path=options.audit_path,
        artifacts_dir=options.artifacts_dir,
    )
    status, body = system.definition_http(
        kind, payload, operator=options.operator)
    _emit(body)
    if body.get("ok"):
        return 0
    _emit_error(kind, body, status)
    return 1


def main(argv=None):
    """CLI 入口（python -m config.cli；进程内可调 config.cli.main(argv)）。

    返回进程退出码：0=成功、1=域拒绝、2=用法错误。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:  # StringIO 捕获流无 reconfigure——跳过
            try:
                reconfigure(encoding="utf-8")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        kind, payload = build_command(args)
    except CliUsageError as exc:
        sys.stderr.write("config.cli: %s\n" % exc)
        return 2
    return execute(kind, payload, args)


if __name__ == "__main__":
    raise SystemExit(main())
