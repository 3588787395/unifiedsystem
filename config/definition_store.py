# -*- coding: utf-8 -*-
"""任务 4（P0-6 生命周期）：定义库 DefinitionStore——definitions/ 目录树唯一写者。

七层存储路径表（doc C §3.3:139-147 / 任务 4.6），本模块（经 RegistryBody/
GateBody/AuditBody 之外的直接调用仅限只读）是其中定义库相关层的唯一落盘者：

  1. 定义层   definitions/<ns>/<name>/definition.json        本记录全字段
  2. 状态层   definitions/<ns>/<name>/state.schema.json      状态契约单列
  3. 快照层   artifacts/snapshots/                           System.persist_snapshots（run.py）
  4. 测试层   definitions/<ns>/<name>/tests/results-*.json   测试结果回写（doc C §5.2:206）
  5. 迁移层   definitions/<ns>/<name>/migrations/*.json      破坏性变更迁移脚本（4.2 门禁②）
  6. 发布层   definitions/<ns>/<name>/releases/<version>.json 发布清单（发布库）
  7. 审计层   artifacts/audit.jsonl                          AuditBody 唯一写者（bodies/audit.py）

六态状态机（doc C §8:325-334 / 任务 4.3）：

    Draft ──validate──▶ Validated ──generate──▶ Generated ──run_tests──▶ Tested
      ▲                    │（改后回 Draft）                      │
      └────── patch（任意未归档态回 Draft）◀──────────────────────┘
    Tested ──publish（GateBody 四门禁）──▶ Published
    任意未归档态 ──archive/delete──▶ Archived（软删除，restore 恢复 preArchiveStatus）

非法跳转（如 Draft→Published、Validated→Tested）在各入口显式拒绝（TransitionError，
HTTP 409），拒绝事件经 sys.lifecycle 审计留痕。

七函数链路（doc C §4.1 / 任务 4.5 链路表；registry/gate 体调用本模块同名方法）：

  新建定义       create_definition   createDefinition(def)
  画布/检查器修改 patch_definition    updateDefinition(id, patch, expectedVersion)
  删除/归档      archive_definition  deleteDefinition(id, expectedVersion)（软删除先归档）
  校验请求       validate            validateDefinition(id)
  测试请求       run_tests           runTestSuites(id, suites) 只读跑八层套件＋
                                      applyTestResults(id, results) 结果写回
                                      （任务 10 两段式：tester 体跑 → registry 体写回）
  生成请求       generate            generateArtifacts(id, targets)
  发布请求       publish             publishDefinition(id, releaseMeta)（GateBody 过门禁后）
  恢复（扩展）   restore_definition  restoreDefinition(id, expectedVersion)（Archived 恢复）

字段语义（任务 4.1）：记录 version = 定义语义化版本（semver ^\\d+\\.\\d+\\.\\d+$）；
schemaVersion = 定义元模型版本（当前 SCHEMA_VERSION）；rev = 乐观锁整数修订号
（expectedVersion 比对口径，每次变更 +1，任务 4.5）。

禁止旁路（任务 4.5）：definitions/ 目录树无第二写者（本模块是唯一实现；
RegistryBody 经本模块落盘；HTTP 层不直通本模块写方法，统一经
System.lifecycle_action → sys.lifecycle 事件 → 体函数）。
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import os
import random
import re
import time

from config.testing import (
    FAILURE_FIELDS,   # H10 失败详情四项（doc D H10:299：输入/期望/实际/diff）
    TEST_SUITES,      # 任务 10 八层测试分类学（可执行七套件词汇表，config/testing.py 唯一源）
)

# 定义元模型版本（任务 4.1：schemaVersion 缺省值；元模型即本文件钉定的记录/定义结构）
SCHEMA_VERSION = "1.0.0"
# 定义语义化版本格式（任务 4.2 门禁①）
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
DEFAULT_VERSION = "0.1.0"

# 运行级执行面参数（任务 21 P2-22：属性/模块套件共用的图执行探针；确定性派生，
# 套件时间预算口径——单定义属性＋模块运行级面 <2s，tests/test_task21 实测）
RUNTIME_EVENT_COUNT = 6    # 每随机事件列长度（短列：随机序列覆盖×预算）
RUNTIME_SAMPLES = 8        # 属性层随机事件序列样本数
RUNTIME_FRAME_CAP = 24     # 排空帧上限（超限＝未静止，如实失败）
RUNTIME_IDLE_FRAMES = 2    # 连续零输入帧数＝排空静止判据

# 六态（doc C §8 / 任务 4.3）
STATES = (
    "Draft", "Validated", "Generated", "Tested", "Published", "Archived",
)

# 审查动作四决策（任务 11 11.2 / doc D §3.10:185「操作：批准/拒绝/要求修改/指派」；
# assign 必带 assignee。审查正交于六态机：批准≠发布，发布仍走 publish 四门禁）
REVIEW_DECISIONS = ("approve", "reject", "request_changes", "assign")


# ==================== 域异常（HTTP 状态映射见 run.py _LIFECYCLE_STATUS） ====================


class DefinitionError(ValueError):
    """定义库域错误基类（值域非法）。"""


class DefinitionConflict(DefinitionError):
    """乐观锁冲突 / 定义已存在（HTTP 409，任务 4.5）。"""


class DefinitionNotFound(DefinitionError):
    """定义不存在（HTTP 404）。"""


class DefinitionValidationError(DefinitionError):
    """定义未过全字段校验 / 语义版本非法（HTTP 400）。"""


class TransitionError(DefinitionError):
    """六态机非法跳转（HTTP 409，任务 4.3：拒绝且审计留痕）。"""


class GateBlocked(DefinitionError):
    """发布门禁阻断（HTTP 409，任务 4.2）。"""


# ==================== 通用工具 ====================

_UNSAFE_PATH_RE = re.compile(r"[^0-9A-Za-z._-]+")


def _path_safe(value) -> str:
    """路径段净化：非法字符转 _，剥首尾点缀；空值回落 unnamed。"""
    return _UNSAFE_PATH_RE.sub("_", str(value or "")).strip("._-") or "unnamed"


def _slug(value) -> str:
    """设计稿名 slug（目录名/记录名用）。"""
    return _path_safe(value).lower() or "design"


def _canonical(payload) -> str:
    """规范化 JSON 文本（排序键、紧凑分隔、非 ASCII 保留）。"""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def definition_digest(definition) -> str:
    """定义规范化摘要（sha256，十六进制）。"""
    return hashlib.sha256(_canonical(definition).encode("utf-8")).hexdigest()


def _semver_key(version):
    return tuple(int(part) for part in str(version).split("."))


def _major(version) -> int:
    return int(str(version).split(".")[0])


def _write_json(path, payload) -> None:
    """原子写 JSON（临时文件 + os.replace；Windows 安全）。"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, sort_keys=True, indent=2)
    os.replace(tmp, path)


def _append_line(path, line) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def _shuffle_keys(obj, rng):
    """键序随机化（属性层不变式样本，任务 10）：dict 键随机重排，值递归。

    配合 _canonical(sort_keys=True) 断言规范化与键序无关（不变式：同一
    定义的规范化序列化唯一）。
    """
    if isinstance(obj, dict):
        items = list(obj.items())
        rng.shuffle(items)
        return {key: _shuffle_keys(value, rng) for key, value in items}
    if isinstance(obj, list):
        return [_shuffle_keys(item, rng) for item in obj]
    return obj


# ==================== 全字段校验（任务 4.1） ====================


def validate_body_definition(definition) -> list:
    """BodyDefinition 全字段校验（doc C §2.1:43-90）→ 错误清单（空即通过）。

    字段语义（4.1）：version=定义语义化版本（缺省 0.1.0）；schemaVersion=定义
    元模型版本（缺省 SCHEMA_VERSION）。contract.signature 声明流契约
    （inputs/outputs 各为端口列表）；state.schema 为状态契约；modules 为
    M1-M11 开关；graph 为图 DSL（generate 需要它携带）；targets 为生成目标。
    """
    errors = []
    if not isinstance(definition, dict):
        return ["定义必须是 JSON 对象（doc C §2.1 BodyDefinition）"]

    def_id = definition.get("id")
    if not isinstance(def_id, str) or not def_id.strip():
        errors.append("id 必须是非空字符串（doc C §2.1 必填）")

    role = definition.get("role")
    if not isinstance(role, str) or not role.strip():
        errors.append("role 必须是非空字符串（doc C §2.1 必填）")

    version = definition.get("version", DEFAULT_VERSION)
    if version is not None and (
        not isinstance(version, str) or not SEMVER_RE.match(version)
    ):
        errors.append("version 必须是语义化版本（^\\d+\\.\\d+\\.\\d+$）：%r" % (version,))

    schema_version = definition.get("schemaVersion", SCHEMA_VERSION)
    if schema_version is not None and (
        not isinstance(schema_version, str) or not SEMVER_RE.match(schema_version)
    ):
        errors.append(
            "schemaVersion 必须是语义化版本（元模型版本）：%r" % (schema_version,))

    contract = definition.get("contract")
    if contract is not None:
        if not isinstance(contract, dict):
            errors.append("contract 必须是 JSON 对象（doc C §2.1）")
        else:
            signature = contract.get("signature")
            if signature is not None:
                if not isinstance(signature, dict):
                    errors.append("contract.signature 必须是 JSON 对象")
                else:
                    for side in ("inputs", "outputs"):
                        ports = signature.get(side)
                        if ports is not None and not isinstance(ports, list):
                            errors.append("contract.signature.%s 必须是端口列表" % side)
            fn_ref = contract.get("fnRef")
            if fn_ref is not None and (
                not isinstance(fn_ref, str) or ":" not in fn_ref
            ):
                errors.append("contract.fnRef 必须形如 module:function：%r" % (fn_ref,))

    state = definition.get("state")
    if state is not None:
        if not isinstance(state, dict):
            errors.append("state 必须是 JSON 对象")
        else:
            schema = state.get("schema")
            if isinstance(schema, str):
                try:
                    json.loads(schema)
                except ValueError:
                    errors.append("state.schema 不是合法 JSON 文本")
            elif schema is not None and not isinstance(schema, dict):
                errors.append("state.schema 必须是 JSON 对象或 JSON 文本")

    modules = definition.get("modules")
    if modules is not None and not isinstance(modules, dict):
        errors.append("modules 必须是 JSON 对象（M1-M11 开关）")
    params = definition.get("params")
    if params is not None and not isinstance(params, dict):
        errors.append("params 必须是 JSON 对象")
    tags = definition.get("tags")
    if tags is not None and not isinstance(tags, list):
        errors.append("tags 必须是列表")
    docs = definition.get("docs")
    if docs is not None and not isinstance(docs, dict):
        errors.append("docs 必须是 JSON 对象")
    tests = definition.get("tests")
    if tests is not None and not isinstance(tests, dict):
        errors.append("tests 必须是 JSON 对象（schema/snapshot/property/integration）")
    graph = definition.get("graph")
    if graph is not None and not isinstance(graph, dict):
        errors.append("graph 必须是 JSON 对象（图 DSL）")
    targets = definition.get("targets")
    if targets is not None and not isinstance(targets, list):
        errors.append("targets 必须是生成目标字符串列表")
    return errors


# ==================== 破坏性变更检测（任务 4.2 / doc C §7.3） ====================


def _signature_streams(definition) -> dict:
    """流契约口径：signature inputs/outputs 各端口的 (stream, kind) 序列。"""
    contract = (definition.get("contract") or {}) if isinstance(definition, dict) else {}
    signature = contract.get("signature") or {}
    streams = {}
    for side in ("inputs", "outputs"):
        entries = []
        for item in signature.get(side) or []:
            if isinstance(item, dict):
                entries.append((str(item.get("stream") or ""), str(item.get("kind") or "")))
            else:
                entries.append((str(item), ""))
        streams[side] = entries
    return streams


def _state_schema_key(definition):
    """状态契约口径：state.schema（JSON 文本等价解析后比较）。"""
    state = (definition.get("state") or {}) if isinstance(definition, dict) else {}
    schema = state.get("schema")
    if isinstance(schema, str):
        try:
            return json.loads(schema)
        except ValueError:
            return schema
    return schema


def _timers_flag(definition) -> bool:
    """定时口径：modules.timers 开关（bool 或 {"on": bool} 归一）。"""
    modules = (definition.get("modules") or {}) if isinstance(definition, dict) else {}
    timers = modules.get("timers")
    if isinstance(timers, dict):
        timers = timers.get("on")
    return bool(timers)


def diff_breaking(old_definition, new_definition) -> list:
    """破坏性变更检测（doc C §7.3 / 任务 4.2）：流契约 / state schema / 定时变更。

    返回风险标记列表 [{kind, detail}]；任一非空即要求发布时强制主版本提升
    + 迁移脚本存在（migrations/ 层），否则 GateBody 阻断。
    """
    if not isinstance(old_definition, dict) or not isinstance(new_definition, dict):
        return []
    flags = []
    if _signature_streams(old_definition) != _signature_streams(new_definition):
        flags.append({
            "kind": "stream_contract",
            "detail": "流契约（contract.signature inputs/outputs）变更——发布须主版本提升+迁移脚本（4.2）",
        })
    if _state_schema_key(old_definition) != _state_schema_key(new_definition):
        flags.append({
            "kind": "state_schema",
            "detail": "state.schema 变更——发布须主版本提升+迁移脚本（4.2）",
        })
    if _timers_flag(old_definition) != _timers_flag(new_definition):
        flags.append({
            "kind": "timers",
            "detail": "modules.timers 定时开关变更——发布须主版本提升+迁移脚本（4.2）",
        })
    return flags


# ==================== 定义库（definitions/ 唯一写者） ====================


class DefinitionStore:
    """定义库：definitions/<ns>/<name>/ 目录树唯一写者（任务 4.4/4.5/4.6）。

    构造零 I/O（目录惰性创建）；所有写路径经本类方法；乐观锁以整数 rev
    比对（expectedVersion，任务 4.5）。设计稿（designs.<slug> 记录）沿用
    同一棵树：releases/<N>.json 为遗留 artifacts/designs/<N>.json 的同形
    迁入目标（任务 4.6 收口）。
    """

    def __init__(self, root="definitions", artifacts_dir="artifacts"):
        self.root = os.path.abspath(str(root))
        self.artifacts_dir = os.path.abspath(str(artifacts_dir))

    # ---- 路径 ----

    def _split_id(self, def_id):
        def_id = str(def_id or "").strip()
        if not def_id or "/" in def_id or "\\" in def_id or def_id.startswith("."):
            raise DefinitionValidationError(
                "非法定义 id：%r（形如 ns.name，禁路径分隔符）" % (def_id,))
        if "." in def_id:
            namespace, name = def_id.rsplit(".", 1)
        else:
            namespace, name = "root", def_id
        if not namespace or not name:
            raise DefinitionValidationError("非法定义 id：%r" % (def_id,))
        return _path_safe(namespace), _path_safe(name)

    def _record_dir(self, namespace, name) -> str:
        return os.path.join(self.root, namespace, name)

    def index_path(self) -> str:
        return os.path.join(self.root, "index.json")

    def _load(self, def_id) -> dict:
        namespace, name = self._split_id(def_id)
        path = os.path.join(self._record_dir(namespace, name), "definition.json")
        if not os.path.isfile(path):
            raise DefinitionNotFound("定义不存在：%s" % def_id)
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        if str(record.get("id") or "") != str(def_id):
            raise DefinitionError("定义记录 id 不一致：%s vs %s" % (record.get("id"), def_id))
        return record

    def _exists(self, def_id) -> bool:
        try:
            namespace, name = self._split_id(def_id)
        except DefinitionError:
            return False
        return os.path.isfile(os.path.join(self._record_dir(namespace, name), "definition.json"))

    def _save(self, record, action, operator="") -> None:
        """唯一落盘路径：definition.json + state.schema.json + 版本层 + CHANGELOG + 索引。"""
        rdir = self._record_dir(record["namespace"], record["name"])
        for sub in ("versions", "releases", "tests", "docs", "migrations"):
            os.makedirs(os.path.join(rdir, sub), exist_ok=True)
        _write_json(os.path.join(rdir, "definition.json"), record)
        definition = record.get("definition") or {}
        schema = None
        if isinstance(definition, dict):
            state = definition.get("state") or {}
            schema = state.get("schema") if isinstance(state, dict) else None
        _write_json(os.path.join(rdir, "state.schema.json"), schema if schema is not None else {})
        _write_json(
            os.path.join(rdir, "versions", "%d-%s.json" % (int(record["rev"]), str(record["version"]))),
            record,
        )
        _append_line(
            os.path.join(rdir, "CHANGELOG.md"),
            "- rev=%d action=%s operator=%s version=%s status=%s"
            % (int(record["rev"]), str(action), str(operator or ""),
               str(record["version"]), str(record["status"])),
        )
        self.refresh_index()

    # ---- 索引 / 读取 ----

    def _scan_ids(self) -> list:
        ids = []
        if not os.path.isdir(self.root):
            return ids
        for namespace in sorted(os.listdir(self.root)):
            ns_dir = os.path.join(self.root, namespace)
            if not os.path.isdir(ns_dir):
                continue
            for name in sorted(os.listdir(ns_dir)):
                if os.path.isfile(os.path.join(ns_dir, name, "definition.json")):
                    ids.append("%s.%s" % (namespace, name))
        return ids

    def refresh_index(self) -> dict:
        """重建 definitions/index.json（定义库索引；唯一写者口径）。"""
        records = {}
        for def_id in sorted(self._scan_ids()):
            try:
                record = self._load(def_id)
            except (DefinitionError, OSError, ValueError):
                continue
            records[def_id] = {
                "id": record["id"],
                "namespace": record["namespace"],
                "name": record["name"],
                "role": record["role"],
                "version": record["version"],
                "status": record["status"],
                "rev": int(record["rev"]),
                "updatedAt": float(record.get("updatedAt") or 0.0),
            }
        _write_json(self.index_path(), {
            "records": records,
            "count": len(records),
            "generatedAt": time.time(),
        })
        return {"count": len(records),
                "records": [dict(records[def_id]) for def_id in sorted(records)]}

    def read_index(self) -> dict:
        """索引视图（GET /api/definitions）：文件缺失/损坏自愈重建。"""
        path = self.index_path()
        if not os.path.isfile(path):
            return self.refresh_index()
        try:
            with open(path, encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            return self.refresh_index()
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), dict):
            return self.refresh_index()
        rows = []
        for def_id in sorted(payload["records"]):
            item = dict(payload["records"][def_id])
            item["id"] = def_id
            rows.append(item)
        return {"count": len(rows), "records": rows}

    def get(self, def_id) -> dict:
        """读取定义记录全字段（不存在 404 域错）。"""
        return dict(self._load(def_id))

    # ---- 乐观锁（任务 4.5） ----

    @staticmethod
    def _check_lock(record, expected_version) -> None:
        rev = int(record.get("rev") or 0)
        if expected_version is None:
            raise DefinitionConflict(
                "缺少 expectedVersion（乐观锁，任务 4.5）：当前 rev=%d" % rev)
        try:
            got = int(expected_version)
        except (TypeError, ValueError):
            raise DefinitionConflict(
                "expectedVersion 非整数：%r（应为记录 rev 修订号）" % (expected_version,))
        if got != rev:
            raise DefinitionConflict(
                "expectedVersion=%s 与当前 rev=%d 不符（定义已被并发修改，任务 4.5 乐观锁）"
                % (got, rev))

    # ---- 七函数（doc C §4.1 / 任务 4.5 链路表） ----

    def create_definition(self, definition, operator="") -> dict:
        """新建定义（createDefinition(def)）→ Draft / rev=1。

        全字段校验（4.1）+ 重复 id 冲突（409）。definition 携带 version
        （语义化版本）与 schemaVersion（元模型版本，缺省 SCHEMA_VERSION）。
        """
        if not isinstance(definition, dict):
            raise DefinitionValidationError("定义必须是 JSON 对象（doc C §2.1）")
        errors = validate_body_definition(definition)
        if errors:
            raise DefinitionValidationError(
                "定义未过全字段校验：%s" % "; ".join(errors[:5]))
        def_id = str(definition.get("id") or "").strip()
        if self._exists(def_id):
            raise DefinitionConflict(
                "定义已存在：%s（修改走 patch_definition，任务 4.5）" % def_id)
        namespace, name = self._split_id(def_id)
        now = time.time()
        record = {
            "id": def_id,
            "namespace": namespace,
            "name": name,
            "role": str(definition.get("role") or ""),
            "version": str(definition.get("version") or DEFAULT_VERSION),
            "schemaVersion": str(definition.get("schemaVersion") or SCHEMA_VERSION),
            "definition": copy.deepcopy(definition),
            "status": "Draft",
            "rev": 1,
            "createdAt": now,
            "updatedAt": now,
            "validation": None,
            "artifacts": None,
            "testResults": None,
            "breaking": [],
            "publish": None,
            # 任务 11（P1-11 审查+协作）：审查态（review=最新；reviews=全量史；
            # doc D §3.10:185 四决策留痕——审查正交于六态机，不改 status）
            "review": None,
            "reviews": [],
            "preArchiveStatus": None,
            "archivedAt": None,
        }
        self._save(record, "create_definition", operator)
        return dict(record)

    def update_definition(self, def_id, patch, expected_version, operator="") -> dict:
        """修改定义（updateDefinition(id, patch, expectedVersion)）→ 回 Draft / rev+1。

        patch 为顶层键覆盖合并（画布/检查器修改面）；乐观锁冲突 409；Archived
        禁改（先 restore）；改后计算破坏性风险标记（对比上次发布基线，doc C §7.3）。
        """
        record = self._load(def_id)
        self._check_lock(record, expected_version)
        if record["status"] == "Archived":
            raise TransitionError(
                "定义已归档（Archived 禁改）：须先 restore_definition 恢复（任务 4.3）")
        if not isinstance(patch, dict) or not patch:
            raise DefinitionValidationError("patch 必须是非空 JSON 对象")
        new_definition = copy.deepcopy(record.get("definition") or {})
        for key, value in patch.items():
            if key == "id" and value != new_definition.get("id"):
                raise DefinitionValidationError("定义 id 不可通过 patch 修改（identity 固定）")
            new_definition[key] = copy.deepcopy(value)
        errors = validate_body_definition(new_definition)
        if errors:
            raise DefinitionValidationError("合并后定义未过全字段校验：%s" % "; ".join(errors[:5]))
        version = str(new_definition.get("version") or record["version"])
        if not SEMVER_RE.match(version):
            raise DefinitionValidationError("version 必须语义化（^\\d+\\.\\d+\\.\\d+$）：%r" % (version,))
        breaking = diff_breaking(self._published_baseline(def_id), new_definition)
        record["definition"] = new_definition
        record["version"] = version
        record["schemaVersion"] = str(new_definition.get("schemaVersion") or record["schemaVersion"])
        record["role"] = str(new_definition.get("role") or record["role"])
        record["status"] = "Draft"
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        record["validation"] = None
        record["artifacts"] = None
        record["testResults"] = None
        record["breaking"] = breaking
        self._save(record, "patch_definition", operator)
        return dict(record)

    def delete_definition(self, def_id, expected_version, operator="") -> dict:
        """删除/归档定义（deleteDefinition(id, expectedVersion)）——软删除先归档。

        任一未归档态 → Archived（preArchiveStatus 保存原态，restore 可恢复，
        任务 4.3）；重复删除（已是 Archived）拒绝。乐观锁冲突 409。
        """
        record = self._load(def_id)
        self._check_lock(record, expected_version)
        if record["status"] == "Archived":
            raise TransitionError(
                "定义已归档（重复删除）：可 restore_definition 恢复（任务 4.3 软删除可恢复）")
        record["preArchiveStatus"] = record["status"]
        record["status"] = "Archived"
        record["archivedAt"] = time.time()
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        self._save(record, "archive_definition", operator)
        return dict(record)

    def restore_definition(self, def_id, expected_version, operator="") -> dict:
        """恢复归档定义（restoreDefinition(id, expectedVersion)，声明扩展）。

        Archived → preArchiveStatus（软删除恢复，任务 4.3）；乐观锁冲突 409。
        """
        record = self._load(def_id)
        self._check_lock(record, expected_version)
        if record["status"] != "Archived":
            raise TransitionError(
                "restore 仅允许 Archived（当前 %s，任务 4.3）" % record["status"])
        record["status"] = record.get("preArchiveStatus") or "Draft"
        record["archivedAt"] = None
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        self._save(record, "restore_definition", operator)
        return dict(record)

    def validate_definition(self, def_id, operator="") -> dict:
        """校验定义（validateDefinition(id)）→ schema＋linter 结论回写。

        允许 Draft/Validated；通过 → Validated，失败 → 结论回写 + 拒绝
        （HTTP 400，审计留痕）。

        任务 5（任务 4 交接点 (a)）：真校验委托 ValidatorBody.
        validate_definition_payload（validator=校验角色体；schema 全字段 +
        图 linter 纯函数）——本方法过渡跑器降为委托（lazy import 规避
        config.definition_store ⇄ bodies.designer 装配环）。linter error 级
        阻断（回写 + DefinitionValidationError），warning 记录不阻断；
        record["validation"] 增写 ``lint`` 键（schema/lint 分相结论）。
        """
        record = self._load(def_id)
        if record["status"] not in ("Draft", "Validated"):
            raise TransitionError(
                "validate 仅允许 Draft/Validated（当前 %s，任务 4.3 状态机）"
                % record["status"])
        # validator 体真校验（纯函数：schema + linter；绝不抛出）
        from bodies.designer import ValidatorBody  # lazy：规避装配环

        verdict = ValidatorBody.validate_definition_payload(
            record.get("definition") or {}
        )
        errors = list(verdict.get("errors") or [])
        record["validation"] = {
            "schema": bool(verdict.get("schema")),
            "errors": errors,
            "lint": verdict.get("lint"),
            # v3-7 任务 4（P4-H32）：安全修复候选（白名单五码命中清单——validate
            # (before) 含码 X → apply → validate(after) 不含 X，判据 1 证据面）
            "safefix": verdict.get("safefix") or [],
            "validatedAt": time.time(),
        }
        lint = verdict.get("lint") or {}
        lint_errors = int((lint.get("summary") or {}).get("errors", 0)) if lint else 0
        if errors:
            record["rev"] = int(record["rev"]) + 1
            record["updatedAt"] = time.time()
            self._save(record, "validate", operator)
            raise DefinitionValidationError("校验失败：%s" % "; ".join(errors[:5]))
        if lint and not lint.get("ok", True):
            # linter error 级阻断（warning 不阻断；issues 仅 error 级行）
            record["rev"] = int(record["rev"]) + 1
            record["updatedAt"] = time.time()
            self._save(record, "validate", operator)
            raise DefinitionValidationError(
                "校验失败：linter error %d 项（%s）"
                % (lint_errors, "; ".join(
                    str(issue.get("message") or issue.get("code") or "")
                    for issue in (lint.get("issues") or [])[:5]
                ))
            )
        record["status"] = "Validated"
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        self._save(record, "validate", operator)
        return dict(record)

    def review_definition(self, def_id, decision, comment="", assignee=None, operator="") -> dict:
        """审查动作落记录（任务 11 11.2 / doc D §3.10:185）→ 四决策留痕 / rev+1。

        批准/拒绝/要求修改/指派（REVIEW_DECISIONS；assign 必带 assignee）：
        record["review"]=最新审查态、record["reviews"]=全量审查史（协作留痕）；
        rev+1 落盘（CHANGELOG action=review；versions/ 层全量快照→审查 diff 可
        回溯）。不改 status（审查正交于六态机：批准≠发布，发布仍走 publish 四
        门禁）；Archived 禁审查（软删除态先 restore）。无 expectedVersion（审查
        是批注不是编辑，不占编辑乐观锁位——并发编辑冲突由各自写路径把关）。
        """
        record = self._load(def_id)
        decision = str(decision or "")
        if decision not in REVIEW_DECISIONS:
            raise DefinitionValidationError(
                "审查动作必须是 %s 之一（doc D §3.10:185）：%r"
                % ("/".join(REVIEW_DECISIONS), decision))
        if record["status"] == "Archived":
            raise TransitionError(
                "定义已归档（Archived 禁审查）：须先 restore_definition 恢复")
        comment = str(comment or "")
        assignee = str(assignee or "").strip()
        if decision == "assign" and not assignee:
            raise DefinitionValidationError(
                "指派（assign）必须携带 assignee（doc D §3.10:185 指派）")
        now = time.time()
        entry = {
            "decision": decision,
            "comment": comment,
            "assignee": assignee or None,
            "operator": str(operator or ""),
            "reviewedAt": now,
            "rev": int(record["rev"]),
        }
        history = list(record.get("reviews") or [])
        history.append(entry)
        record["reviews"] = history
        record["review"] = dict(entry)
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = now
        self._save(record, "review", operator)
        return dict(record)

    def _version_revs(self, def_id) -> list:
        """版本层修订号列表（升序；任务 11 审查 diff 源）。

        versions/<rev>-<version>.json 每次落盘全量快照（_save 唯一写者）；
        文件名前缀即修订号。同 rev 多版本取字典序最后（仅理论并发态）。
        """
        record = self._load(def_id)
        versions_dir = os.path.join(
            self._record_dir(record["namespace"], record["name"]), "versions")
        revs = {}
        if os.path.isdir(versions_dir):
            for fname in os.listdir(versions_dir):
                if not fname.endswith(".json"):
                    continue
                head = fname.split("-", 1)[0]
                try:
                    rev = int(head)
                except ValueError:
                    continue
                revs[rev] = fname  # 同 rev 后读覆盖（稳定排序下取最后）
        return sorted(revs)

    def _load_version(self, def_id, rev) -> dict:
        """读取版本层快照记录（rev 未落盘 → DefinitionNotFound）。"""
        record = self._load(def_id)
        versions_dir = os.path.join(
            self._record_dir(record["namespace"], record["name"]), "versions")
        if os.path.isdir(versions_dir):
            for fname in sorted(os.listdir(versions_dir)):
                if not fname.endswith(".json"):
                    continue
                try:
                    file_rev = int(fname.split("-", 1)[0])
                except ValueError:
                    continue
                if file_rev == int(rev):
                    with open(os.path.join(versions_dir, fname), encoding="utf-8") as handle:
                        return json.load(handle)
        raise DefinitionNotFound("版本层快照不存在：%s rev=%s" % (def_id, rev))

    @staticmethod
    def _modules_flags(definition) -> dict:
        """模块开关口径（任务 11 审查风险·模块开关变更）：modules.* 的 bool 归一
        （timers 单列口径同 _timers_flag；开关形如 bool 或 {"on": bool}）。"""
        modules = (definition.get("modules") or {}) if isinstance(definition, dict) else {}
        flags = {}
        if isinstance(modules, dict):
            for key, value in modules.items():
                flag = value
                if isinstance(flag, dict):
                    flag = flag.get("on")
                flags[str(key)] = bool(flag)
        return flags

    def definition_diff(self, def_id, base_rev=None, head_rev=None) -> dict:
        """审查 diff 聚合（任务 11 11.2 / doc D §3.10:179-185＋H12:301，只读）。

        版本层双快照比对（versions/<rev>-<version>.json 全量记录；_save 唯一
        写者）：head 缺省=现行 rev（以 definition.json 现行记录为准）。base 缺省
        ＝head 之下最近一个在审查维度（definition/artifacts/testResults——不含
        review 批注自身）与 head 有异的快照（纯生命周期动作 validate/review 不
        改定义字段，逐相邻 rev 比对会让三栏恒空；回溯到真正发生变更的快照，
        审查者看到的是「本次受审变更」本身；无任何有异快照 → base=None：
        对空基线 diff——fields＝全字段 added（标准 /dev/null diff 语义，首版
        受审即全量呈现），artifacts/risks 诚实为空）。返回：
          fields     定义 diff（字段级：added/removed/changed，base/head 值原样）
          artifacts  生成 diff（产物哈希/字节数，只读；targets 逐目标）
          risks      风险标记四类（doc D §3.10:181 state 迁移/流契约变更/定时
                     变更/模块开关变更——stream_contract/state_schema/timers 复用
                     §7.3 同源口径 + modules 开关差集）
          testResults 测试结果（head 记录全量——审查屏同屏 H12:301）
        """
        record = self._load(def_id)
        current_rev = int(record["rev"])
        revs = self._version_revs(def_id)
        head = int(head_rev) if head_rev is not None else current_rev
        if head != current_rev:
            head_record = self._load_version(def_id, head)
        else:
            head_record = record
        if head not in revs and head == current_rev:
            revs = sorted(set(revs) | {head})  # 现行记录即最高快照（未落盘理论态兜底）
        if base_rev is not None:
            base = int(base_rev)
            base_record = self._load_version(def_id, base)
        else:
            # base 缺省＝head 之下最近一个审查维度有异的快照（见 docstring；
            # review 批注自身不参与差异判定——审查动作不改变受审内容）
            def _differs(candidate, head_rec):
                for key in ("definition", "artifacts", "testResults"):
                    if _canonical(candidate.get(key)) != _canonical(head_rec.get(key)):
                        return True
                return False

            base = None
            base_record = None
            for rev in [rev for rev in revs if rev < head][::-1]:
                candidate = self._load_version(def_id, rev)
                if _differs(candidate, head_record):
                    base = rev
                    base_record = candidate
                    break

        def _summary(rec):
            if rec is None:
                return None
            return {
                "rev": int(rec.get("rev") or 0),
                "version": str(rec.get("version") or ""),
                "status": str(rec.get("status") or ""),
                "updatedAt": float(rec.get("updatedAt") or 0.0),
            }

        base_definition = (base_record or {}).get("definition") or {}
        head_definition = head_record.get("definition") or {}
        # 定义 diff（字段级）：顶层键并集逐键比对（值原样保留；UI 截断展示）
        fields = []
        for key in sorted(set(base_definition) | set(head_definition)):
            in_base = key in base_definition
            in_head = key in head_definition
            if in_base and not in_head:
                fields.append({"field": key, "kind": "removed",
                               "base": copy.deepcopy(base_definition[key])})
            elif in_head and not in_base:
                fields.append({"field": key, "kind": "added",
                               "head": copy.deepcopy(head_definition[key])})
            elif _canonical(base_definition[key]) != _canonical(head_definition[key]):
                fields.append({"field": key, "kind": "changed",
                               "base": copy.deepcopy(base_definition[key]),
                               "head": copy.deepcopy(head_definition[key])})
        # 生成 diff（产物哈希/内容变化，只读）：targets 逐目标 base/head 摘要
        base_targets = ((base_record or {}).get("artifacts") or {}).get("targets") or {}
        head_targets = (head_record.get("artifacts") or {}).get("targets") or {}

        def _target_digest(target):
            if not isinstance(target, dict):
                return {"raw": copy.deepcopy(target)}
            return {
                "sha256": str(target.get("sha256") or ""),
                "bytes": int(target.get("bytes") or 0),
                "generatedAt": target.get("generatedAt"),
            }

        artifacts = []
        for key in sorted(set(base_targets) | set(head_targets)):
            in_base = key in base_targets
            in_head = key in head_targets
            if in_base and not in_head:
                artifacts.append({"target": key, "kind": "removed",
                                  "base": _target_digest(base_targets[key])})
            elif in_head and not in_base:
                artifacts.append({"target": key, "kind": "added",
                                  "head": _target_digest(head_targets[key])})
            elif _canonical(base_targets[key]) != _canonical(head_targets[key]):
                artifacts.append({"target": key, "kind": "changed",
                                  "base": _target_digest(base_targets[key]),
                                  "head": _target_digest(head_targets[key])})
        # 风险标记四类（doc D §3.10:181）：无基线（首修订）不标（诚实空）
        risks = []
        if base_record is not None:
            risks = [
                {"kind": flag["kind"], "detail": flag["detail"]}
                for flag in diff_breaking(base_definition, head_definition)
            ]
            base_flags = self._modules_flags(base_definition)
            head_flags = self._modules_flags(head_definition)
            changed_modules = sorted(
                key for key in set(base_flags) | set(head_flags)
                if base_flags.get(key) != head_flags.get(key) and key != "timers"
            )
            if changed_modules:
                risks.append({
                    "kind": "modules",
                    "detail": "模块开关变更（doc D §3.10:181）：%s（%s）"
                    % ("、".join(changed_modules),
                       "；".join(
                           "%s %s→%s" % (key,
                                         "开" if base_flags.get(key) else "关",
                                         "开" if head_flags.get(key) else "关")
                           for key in changed_modules)),
                })
        return {
            "id": str(def_id),
            "base": _summary(base_record),
            "head": _summary(head_record),
            "fields": fields,
            "artifacts": artifacts,
            "risks": risks,
            "testResults": copy.deepcopy(head_record.get("testResults")),
            "review": copy.deepcopy(head_record.get("review")),
            "breaking": copy.deepcopy(head_record.get("breaking") or []),
        }

    def run_test_suites(self, def_id, suites=None, operator="") -> dict:
        """跑八层测试套件（runTestSuites(id, suites)）——只读（任务 10 两段式第一段）。

        doc C §5.1:190-201 八层表的可执行七层（删除检验为任务 20 并集不执行；
        词汇表唯一源 config/testing.py TEST_SUITES）：契约/快照/属性/模块/
        集成/回放/生成一致性。逐套件记录失败详情四项（H10：输入/期望/实际/
        diff——config.testing.FAILURE_FIELDS 同源）。本方法零写（结果不落盘、
        不回写记录）——写回归 apply_test_results（registry 体承接 tester 的
        test.result 事件时调用；10.2 results.json 写回 RegistryBody 并作
        发布门禁输入）。TesterBody（bodies/tester.py）为调用方。
        """
        record = self._load(def_id)
        if record["status"] not in ("Generated", "Tested"):
            raise TransitionError(
                "run_tests 仅允许 Generated/Tested（当前 %s；须先 generate，任务 4.3）"
                % record["status"])
        return self._run_suites(record, suites)

    def apply_test_results(self, def_id, results, operator="") -> dict:
        """测试结果写回（applyTestResults(id, results)）——两段式第二段（10.2）。

        doc C §5.2:203-207 测试层落盘＋结果写回：tests/results-<ms>.json（时间戳
        存档）＋tests/results.json（稳定名，面板/门禁读取口径）双写；记录
        testResults 深拷贝回写；全过 → Tested，否则留 Generated（失败阻断发布
        ——GateBody 测试门禁读 testResults.passed，4.2）；rev+1 一次 _save。
        状态再守卫（tester 与 registry 两段之间记录可能已变，拒绝同口径）。
        """
        record = self._load(def_id)
        if record["status"] not in ("Generated", "Tested"):
            raise TransitionError(
                "run_tests 仅允许 Generated/Tested（当前 %s；须先 generate，任务 4.3）"
                % record["status"])
        results = copy.deepcopy(results if isinstance(results, dict) else {})
        rdir = self._record_dir(record["namespace"], record["name"])
        tests_dir = os.path.join(rdir, "tests")
        os.makedirs(tests_dir, exist_ok=True)
        stamp = int(time.time() * 1000)
        _write_json(os.path.join(tests_dir, "results-%d.json" % stamp), results)
        _write_json(os.path.join(tests_dir, "results.json"), results)  # 稳定名（10.2）
        record["testResults"] = copy.deepcopy(results)
        record["status"] = "Tested" if results.get("passed") else "Generated"
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        self._save(record, "run_tests", operator)
        return dict(record)

    def run_deletion_check(self, def_id, operator="") -> dict:
        """删除检验（runDeletionCheck(id)，任务 20 P2-21，doc C §5.1:201/§7.4:320）。

        删除该定义，其他定义仍生成与测试——无回归门（真删真恢复，非模拟）：
        1. 前置：X 缺失 → DefinitionNotFound（404）；X 已归档 → TransitionError
           沿 delete_definition 同口径（重复删除拒绝）；
        2. 基线：其余未归档定义（不含 X）逐个只读全套件 _run_suites（契约/
           快照/属性/模块/集成/回放/生成一致性——含产物哈希纯重算比对，
           H10 失败四项沿 FAILURE_FIELDS）＋锁产物 sha256 清单快照；
        3. 真软删 X：delete_definition（→Archived、preArchiveStatus 保存、
           rev+1——与 HTTP DELETE /{id} 同一实现同语义、同 store 级审计
           CHANGELOG/版本层；执行器直调不经管线、不造伪事件）；
        4. 删后复测：其余定义再跑一次只读全套件＋锁哈希清单；
        5. 比对：逐 Y 回归判定＝套件通过谱 {suite: passed} 前后不一致，或
           锁产物 sha256 清单漂移，或删后 Y 不可读——零回归即通过；
        6. finally 恢复 X：restore_definition（Archived→preArchiveStatus、
           rev+1）——任何异常都不得把库留在 X 已归档态（基线段异常抛出时
           X 未动；删后段异常也走 finally 恢复）；恢复失败如实入报告
           （restored=False、passed=False、error 记因，不抛出）。
        语义披露：X 净 rev+2、CHANGELOG/版本层多两条真实记录（archive/
        restore）——删与恢复是真实生命周期动作；其余定义 Y 全程严格只读
        （零 rev/status/审计/落盘写）；无其余定义时 checked 空、passed=True
        （空真：无其他定义即无回归）。报告 {id, deleted, restored, checked:
        {Y: {baseline, after, regression}}, passed(=删+恢复成功且零回归),
        counts: {checked, regressed}, error}；不新增模块级状态。
        """
        record = self._load(def_id)
        if record["status"] == "Archived":
            raise TransitionError(
                "定义已归档（重复删除）：可 restore_definition 恢复（任务 4.3 软删除可恢复）")
        expected = int(record["rev"])
        # 基线段（X 未动；异常直接抛出不触发恢复）：
        others = []
        for other_id in sorted(self._scan_ids()):
            if other_id == def_id:
                continue
            try:
                other = self._load(other_id)
            except DefinitionNotFound:
                continue  # 扫描窗口内消失：不误报（删后段另有不可读回归判定）
            if other["status"] == "Archived":
                continue  # 已归档定义不参与「其余定义」
            others.append(other)
        baseline = {}
        for other in others:
            baseline[other["id"]] = self._run_suites(other, None)
        # 删→复测→比对（finally 保证 X 恢复）：
        checked = {}
        regressed = []
        deleted = False
        restored = False
        error = ""
        try:
            self.delete_definition(def_id, expected, operator=operator)
            deleted = True
            for other in others:
                other_id = other["id"]
                after = None
                hashes_after = {}
                try:
                    after_record = self._load(other_id)
                    after = self._run_suites(after_record, None)
                    hashes_after = self._locked_hashes(after_record)
                except DefinitionNotFound:
                    pass  # 删后不可读：after=None → 如实记回归
                before = baseline[other_id]
                spectrum_before = {
                    suite: item["passed"] for suite, item in before["suites"].items()}
                spectrum_after = (
                    {suite: item["passed"] for suite, item in after["suites"].items()}
                    if after is not None else None)
                regression = bool(
                    after is None
                    or spectrum_before != spectrum_after
                    or self._locked_hashes(other) != hashes_after
                )
                checked[other_id] = {
                    "baseline": before,
                    "after": after,
                    "regression": regression,
                }
                if regression:
                    regressed.append(other_id)
        finally:
            if deleted:
                try:
                    self.restore_definition(def_id, expected + 1, operator=operator)
                    restored = True
                except Exception as exc:  # 防御：恢复失败如实披露（库留归档态）
                    error = "恢复失败（X 已归档未恢复）：%s: %s" % (type(exc).__name__, exc)
        current = self._load(def_id)
        return {
            "id": def_id,
            "deleted": deleted,
            "restored": restored,
            "checked": checked,
            "passed": bool(deleted and restored and not regressed),
            "counts": {"checked": len(checked), "regressed": len(regressed)},
            "error": error,
            "version": str(current.get("version") or ""),
            "status": str(current.get("status") or ""),
            "rev": int(current.get("rev") or 0),
        }

    @staticmethod
    def _locked_hashes(record) -> dict:
        """锁产物 sha256 清单（target → sha256）——删除检验前后零漂移比对基线。"""
        targets = ((record or {}).get("artifacts") or {}).get("targets") or {}
        return {
            str(name): str((lock or {}).get("sha256") or "")
            for name, lock in targets.items()
        }

    def _run_suites(self, record, suites) -> dict:
        wanted = tuple(suites) if suites else TEST_SUITES
        unknown = [name for name in wanted if name not in TEST_SUITES]
        if unknown:
            raise DefinitionValidationError(
                "未知测试套件：%r（可用：%s）" % (unknown, "/".join(TEST_SUITES)))
        suite_results = {}
        for suite in wanted:
            started = time.time()
            error = ""
            failures = []
            try:
                error, failures = self._run_one_suite(suite, record)
            except DefinitionError as exc:
                error = str(exc)
            except Exception as exc:  # 单套件异常不吞：记为该套件失败
                error = "%s: %s" % (type(exc).__name__, exc)
            suite_results[suite] = {
                "passed": error == "" and not failures,
                "error": error,
                "ms": round(time.time() - started, 6),
                # H10 失败详情四项列表（input/expected/actual/diff）
                "failures": failures,
            }
        passed = all(item["passed"] for item in suite_results.values())
        return {
            "suites": suite_results,
            "passed": passed,
            "counts": {
                "passed": sum(1 for item in suite_results.values() if item["passed"]),
                "failed": sum(1 for item in suite_results.values() if not item["passed"]),
            },
            "suitesRun": list(wanted),
            "ranAt": time.time(),
        }

    def _run_one_suite(self, suite, record):
        """单层执行（返回 (错误文案, 失败详情列表)；两者皆空即通过）。

        八层对应（doc C §5.1:190-201；删除检验为任务 20 并集不在此执行）。
        深度声明（任务 21 收口）：契约/快照/属性/模块/集成/回放/生成一致
        七层为定义级真实校验（编译/重生成/哈希比对为全深度）；属性/模块的
        运行级执行面在位——属性＝以定义为源独立装配引擎＋种子化随机事件
        序列注入排空的三不变式（确定性/无契约违反/有界缓冲不越界）；模块
        ＝组合镜像钉死＋节点级 M1/M2 生效运行级观测（任务 21 P2-22，
        doc C §5.1:196-197）。
        """
        if suite == "contract":
            return self._suite_contract(record)
        if suite == "snapshot":
            return self._suite_snapshot(record)
        if suite == "property":
            return self._suite_property(record)
        if suite == "modules":
            return self._suite_modules(record)
        if suite == "integration":
            return self._suite_integration(record)
        if suite == "replay":
            return self._suite_replay(record)
        if suite == "generation":
            return self._suite_generation(record)
        return "未知套件：%r" % (suite,), []

    def _failure(self, failure_input, expected, actual, diff):
        """H10 失败详情四项构造（config.testing.FAILURE_FIELDS 同源字段名：
        input/expected/actual/diff——doc D H10:299）。"""
        return {
            "input": failure_input,
            "expected": expected,
            "actual": actual,
            "diff": diff,
        }

    def _run_graph_once(self, definition, seed, event_count=None):
        """运行级单次执行（任务 21 P2-22）：以定义为源独立装配引擎，种子化
        随机事件列注入＋排空，返回确定性观测（属性/模块套件共用探针）。

        装配口径（tests/test_m2.py build_from_dsl 同模式，与平台装配零共享）：
        compile_graph（normalize_dsl_modules 深拷贝——入参不被改写）→
        EventBus（编译产物流全注册；compile_graph 自动补 sys.metrics）→
        StateStore → TraceRecorder → Engine(clock=BacktestClock(0.0))——
        回测时钟不推进，定时不触发（BacktestClock.now 恒 0.0，确定性）。
        注入口径：输入流＝编译图内无产出者的流（排除引擎定时流 timer.ticks
        与内部平台流 sys.*）；事件列＝event_count 个随机（流, kind∈流 schema,
        subject, {n, subject} 载荷）Evt 事件，随机源＝random.Random(seed)
        （种子由调用方从定义摘要派生；不读全局随机态——tests 实证）。载荷
        形状＝demo 族最小良构事件（统一体实现均 .get 取缺省，bodies/demo.py
        口径——定义族恰为 demo 族图，tests/test_lifecycle.make_definition）。
        排空口径：迭代至连续 RUNTIME_IDLE_FRAMES 帧零输入（帧上限
        RUNTIME_FRAME_CAP，超限如实报「未静止」）。

        返回观测 dict（全部为确定性派生量，无墙钟）：
          digest        sha256——规范化 trace 事件行（保留 cat/kind/subject/
                        status/stream/bodies/payload/meta；剔除事件 uuid id/
                        引擎序号/事件时戳/迭代号等随机或索引字段）＋各统一体
                        终态序列化字节；同定义同种子必逐字节一致；
          inputs        输入流名列表（注入面；空＝全产出图零注入，如实返回）；
          frames        排空帧数；quiesced 是否静止（未触帧上限）；
          backpressure  排空后总线累计背压拒绝数（有界缓冲越界观测）；
          delivered     {body_id: 投递/处理 trace 行数}（M1 订阅面运行级观测；
                        trace record_event 同一事件原地更新，终态 delivered/
                        processed 行携带 body_id）；
          compiled      {body_id: {subscribe, produce, out_kinds}}（节点级模块
                        开关 M1/M2 的编译面证据，_apply_module_switches 生效）。
        无图定义（graph 缺失/空/非对象）＝ValueError（调用方守卫：属性/模块
        套件对无图定义诚实跳过运行级面——集成层另有「无图可编译」显式失败面）。
        """
        graph = (definition or {}).get("graph")
        if not (isinstance(graph, dict) and graph):
            raise ValueError("定义无图（运行级执行面不可执行）")
        from config.graph import compile_graph  # 惰性导入（_suite_integration 同口径）
        from engine.bus import EventBus
        from engine.core import Engine, TIMER_STREAM
        from engine.envelope import new_event
        from engine.store import StateStore
        from engine.time_source import BacktestClock
        from engine.trace import TraceRecorder

        compiled = compile_graph(graph)
        bus = EventBus()
        for spec in compiled.streams:
            bus.add_stream(spec)
        trace = TraceRecorder(max_events=2000, max_frames=300)
        engine = Engine(
            compiled.bodies, bus, StateStore(),
            trace_sink=trace, clock=BacktestClock(0.0),
        )
        produced = set()
        for body in compiled.bodies:
            produced.update(body.produce)
        inputs = [
            spec for spec in compiled.streams
            if spec.name != TIMER_STREAM
            and not spec.name.startswith("sys.")
            and spec.name not in produced
        ]
        rng = random.Random(int(seed))
        count = RUNTIME_EVENT_COUNT if event_count is None else int(event_count)
        for index in range(count):
            if not inputs:
                break
            spec = inputs[rng.randrange(len(inputs))]
            kinds = sorted(spec.schema)
            kind = kinds[rng.randrange(len(kinds))]
            subject = "prop-%d" % rng.randrange(8)
            payload = {"n": rng.randrange(1000), "subject": subject}
            engine.submit(
                spec.name,
                new_event("Evt", kind, subject, payload, {}, ts=float(index)),
            )
        idle = 0
        frames = 0
        while idle < RUNTIME_IDLE_FRAMES and frames < RUNTIME_FRAME_CAP:
            frame = engine.iterate()
            frames += 1
            if frame["events_in"] == 0 and not frame["timer_fired"]:
                idle += 1
            else:
                idle = 0
        quiesced = idle >= RUNTIME_IDLE_FRAMES
        rows = []
        delivered = {}
        for item in trace.snapshot()["events"]:
            row_bodies = sorted(item["bodies"])
            rows.append([
                item["cat"], item["kind"], item["subject"],
                item["status"], item["stream"], row_bodies,
                _canonical(item["envelope"]["payload"]),
                _canonical(item["envelope"]["meta"]),
            ])
            if item["status"] in ("delivered", "processed"):
                for body_id in row_bodies:
                    delivered[body_id] = delivered.get(body_id, 0) + 1
        states = {
            body.id: body.serialize(body.state).decode("utf-8")
            for body in compiled.bodies
        }
        digest = hashlib.sha256(_canonical({
            "events": rows, "states": states,
        }).encode("utf-8")).hexdigest()
        compiled_view = {
            body.id: {
                "subscribe": list(body.subscribe),
                "produce": list(body.produce),
                "out_kinds": list(getattr(body, "out_kinds", None) or []),
            }
            for body in compiled.bodies
        }
        return {
            "digest": digest,
            "inputs": [spec.name for spec in inputs],
            "frames": frames,
            "quiesced": quiesced,
            "backpressure": bus.backpressure_total(),
            "delivered": delivered,
            "compiled": compiled_view,
        }

    def _suite_contract(self, record):
        """契约层：签名/输入输出 schema/生命周期三查（doc C §5.1:194）。"""
        definition = record.get("definition") or {}
        failures = []
        # ① 输入输出 schema（BodyDefinition 全字段校验——doc C §2.1）
        errors = validate_body_definition(definition)
        if errors:
            failures.append(self._failure(
                "definition 全字段校验（doc C §2.1）", "校验错误清单为空",
                "; ".join(errors[:5]), "违反 %d 项（列首 5 项）" % len(errors)))
            return "", failures
        # ② 签名（contract.signature 流契约端口表）
        contract = definition.get("contract")
        if not isinstance(contract, dict):
            failures.append(self._failure(
                "contract", "JSON 对象（doc C §2.1 流契约）",
                "缺省/非对象", "契约层三查②：缺 contract"))
        else:
            signature = contract.get("signature")
            if not isinstance(signature, dict):
                failures.append(self._failure(
                    "contract.signature", "JSON 对象（端口表）",
                    "缺省/非对象", "契约层三查②：缺 contract.signature"))
            else:
                for side in ("inputs", "outputs"):
                    ports = signature.get(side)
                    if not isinstance(ports, list) or not ports:
                        failures.append(self._failure(
                            "contract.signature.%s" % side, "非空端口列表",
                            "缺省/空/非列表", "契约层三查②：端口表缺失"))
                kinds = [str(port.get("kind")) if isinstance(port, dict) else str(port)
                         for port in signature.get("outputs") or []]
                if len(set(kinds)) != len(kinds):
                    failures.append(self._failure(
                        "contract.signature.outputs kinds", "事件 kind 无重复",
                        "重复：%s" % kinds, "契约层三查②：outputs kind 重复"))
        # ③ 生命周期（版本语义——状态合法性由 run_test_suites 守卫）
        version = definition.get("version", DEFAULT_VERSION)
        if version is not None and (
            not isinstance(version, str) or not SEMVER_RE.match(version)
        ):
            failures.append(self._failure(
                "definition.version=%r" % (version,),
                "语义化版本 ^\\d+\\.\\d+\\.\\d+$", "不匹配",
                "契约层三查③：版本不合法"))
        return "", failures

    def _suite_snapshot(self, record):
        """快照层：给定 state+事件→确定性输出——过渡实现＝序列化确定性（字节稳定）。"""
        definition = record.get("definition") or {}
        try:
            once = _canonical(definition)
            again = _canonical(json.loads(once))
        except (TypeError, ValueError) as exc:
            return "定义不可规范化序列化：%s" % exc, [self._failure(
                "definition 规范化序列化", "JSON 可序列化",
                "异常：%s" % exc, "快照层：序列化失败")]
        if once != again:
            return "", [self._failure(
                "definition 两次规范化序列化", "字节稳定（两次一致）",
                "首/次 %d/%d 字节" % (len(once), len(again)),
                "快照层：序列化非确定性")]
        return "", []

    def _suite_property(self, record):
        """属性层：随机事件序列下不变式成立（doc C §5.1:196；任务 21 收口）。

        不变式族（种子＝定义摘要 sha256，确定性可复现）：
        ① 结构面（任务 10 原面保留）：以定义摘要为种子的键序随机重排
           （8 样本）下规范化序列化不变＋JSON 往返等价（不变式：规范化与
           键序无关）；
        ② 运行级执行面（任务 21 收口）：以定义为源独立装配引擎
           （compile_graph→EventBus/StateStore/BacktestClock，test_m2 装配
           模式），向图输入流注入 8 条种子化随机事件序列（每列 6 事件，
           种子＝定义摘要＋样本序）并排空，逐序列断言三不变式：
           (i) 同定义同种子→执行结果摘要逐字节一致（随机事件序列下确定性）；
           (ii) 装配/注入/排空无契约违反（ContractError）与未捕获异常；
           (iii) 有界缓冲不越界：背压零拒绝＋排空在帧上限内静止。
        结构面失败即套件失败（快失败，运行级面不再执行）；无图定义：结构面
        照跑，运行级面诚实跳过（非失败不隐瞒——集成层另有「无图可编译」
        显式失败面，记因见任务 21 披露）。
        """
        definition = record.get("definition") or {}
        try:
            base = _canonical(definition)
            digest = hashlib.sha256(base.encode("utf-8")).hexdigest()
            rng = random.Random(int(digest[:16], 16))
            for index in range(8):
                shuffled = _shuffle_keys(copy.deepcopy(definition), rng)
                variant = _canonical(shuffled)
                if variant != base:
                    return "", [self._failure(
                        "键序随机化样本 #%d（种子=定义摘要）" % index,
                        "规范化序列化与基线一致",
                        "漂移（%d 字节）" % len(variant),
                        "属性层：规范化依赖键序")]
            if _canonical(json.loads(base)) != base:
                return "", [self._failure(
                    "definition JSON 往返", "往返字节等价", "漂移",
                    "属性层：往返不稳定")]
        except (TypeError, ValueError) as exc:
            return "属性层序列化异常：%s" % exc, [self._failure(
                "属性样本序列化", "正常", "异常：%s" % exc, "属性层：异常路径")]
        # ② 运行级执行面（任务 21 收口：随机事件序列下不变式——doc C §5.1:196）
        graph = definition.get("graph")
        if not (isinstance(graph, dict) and graph):
            return "", []  # 无图定义：运行级面诚实跳过（非失败；docstring 记因）
        failures = []
        base_seed = int(digest[:16], 16)
        for index in range(RUNTIME_SAMPLES):
            seed = base_seed + index
            label = "运行级事件序列样本 #%d（种子=定义摘要+%d）" % (index, index)
            try:
                first = self._run_graph_once(definition, seed)
                second = self._run_graph_once(definition, seed)
            except Exception as exc:
                return "", failures + [self._failure(
                    label, "装配/注入/排空无异常",
                    "异常：%s: %s" % (type(exc).__name__, exc),
                    "属性层：运行级执行异常")]
            if first["digest"] != second["digest"]:
                failures.append(self._failure(
                    label + " 同种子确定性", "执行结果摘要逐字节一致",
                    "两次执行摘要不一致", "属性层：随机事件序列非确定"))
            if first["backpressure"] or second["backpressure"]:
                failures.append(self._failure(
                    label + " 有界缓冲", "背压零拒绝",
                    "背压 %d/%d 次" % (
                        first["backpressure"], second["backpressure"]),
                    "属性层：有界缓冲拒绝事件"))
            if not first["quiesced"] or not second["quiesced"]:
                failures.append(self._failure(
                    label + " 排空静止", "帧上限内静止",
                    "未静止（帧 %d/%d）" % (
                        first["frames"], second["frames"]),
                    "属性层：排空未达静"))
        return "", failures

    def _suite_modules(self, record):
        """模块层：每个模块开关组合下行为正确（doc C §5.1:197；任务 21 收口）。

        实证语义（任务 21 先实证后落测——源证 config/graph.py＋engine/core.py）：
        - 定义级 modules（definition["modules"]）：BodyDefinition 声明位——仅
          经 validate_body_definition 形状校验，不进 compile_graph（编译只吃
          graph），引擎无 modules 分支（_filter_events 只认 body.filters）
          ＝声明镜像；
        - 节点级 modules（graph.bodies[].modules）：编译期生效面
          （normalize_dsl_modules/_apply_module_switches：subscribe/produce/
          timers/children/snapshot/migration/observe/view/control 编译生效，
          ui/persist 声明镜像）——引擎零改动。
        面构成：
        ① 结构面（任务 10 原面保留）：组合矩阵（全开/全关/单开每个已声明
           模块键）×检查（组合定义仍过 BodyDefinition 校验＋规范化序列化稳定）；
        ② 运行级执行面（任务 21 收口，固定种子＝定义摘要，确定性可复现）：
           (a) 组合镜像钉死——逐组合（全矩阵）以定义为源装配引擎注入排空，
               全部组合执行摘要全等（定义级 modules 不进编译；未来若把定义
               级 modules 接线进编译/执行，本钉即翻红）；
           (b) 节点级 M1/M2 生效——首个订阅输入流的非复合节点 subscribe=off
               → 该体投递/处理 trace 行恒零（编译面 subscribe=[] 双证；复合体
               父体关闭属配置期 ConfigError，选取时跳过）；首个产出非复合节点
               produce=off → 编译面 produce=[]/out_kinds=[]（fn 包装丢弃良构
               输出、状态演化保留），执行良构；
           (c) 每次执行良构且确定（无异常＋同种子复跑摘要一致）。
        无图定义：结构面照跑，运行级面诚实跳过（非失败不隐瞒，记因见披露）。
        """
        definition = record.get("definition") or {}
        from config.graph import MODULE_KEYS  # 惰性导入（11 键词汇表单一源）
        modules = definition.get("modules")
        if modules is None:
            modules = {key: True for key in MODULE_KEYS}
        if not isinstance(modules, dict) or not modules:
            return "", [self._failure(
                "modules", "非空 JSON 对象（M1-M11 开关）",
                "缺省/空/非对象", "模块层：无组合可测")]
        keys = sorted(modules)
        combos = [{"__all__": True}]
        combos.append({key: False for key in keys})  # 全关
        for key in keys:  # 单开
            combo = {other: False for other in keys}
            combo[key] = True
            combos.append(combo)
        failures = []
        for combo in combos:
            label = "全开" if "__all__" in combo else (
                ",".join(key for key in keys if combo.get(key)) or "全关")
            probe = copy.deepcopy(definition)
            probe["modules"] = {key: True for key in keys} if "__all__" in combo else combo
            errors = validate_body_definition(probe)
            if errors:
                failures.append(self._failure(
                    "modules 组合「%s」" % label, "组合定义校验通过",
                    "; ".join(errors[:3]), "模块层：组合违反校验"))
                continue
            try:
                once = _canonical(probe)
                again = _canonical(json.loads(once))
            except (TypeError, ValueError) as exc:
                failures.append(self._failure(
                    "modules 组合「%s」" % label, "序列化稳定",
                    "异常：%s" % exc, "模块层：组合序列化失败"))
                continue
            if once != again:
                failures.append(self._failure(
                    "modules 组合「%s」" % label, "字节稳定",
                    "两次序列化不一致", "模块层：组合序列化非确定"))
        # ② 运行级执行面（任务 21 收口：每个模块开关组合下行为正确——doc C §5.1:197）
        graph = definition.get("graph")
        if not (isinstance(graph, dict) and graph):
            return "", failures  # 无图定义：运行级面诚实跳过（非失败；记因见披露）
        base_seed = int(hashlib.sha256(
            _canonical(definition).encode("utf-8")).hexdigest()[:16], 16)
        # (a) 组合镜像钉死：逐组合全定义运行（镜像＝全部摘要全等）
        digests = []
        baseline = None
        for combo in combos:
            label = "全开" if "__all__" in combo else (
                ",".join(key for key in keys if combo.get(key)) or "全关")
            probe = copy.deepcopy(definition)
            probe["modules"] = {key: True for key in keys} if "__all__" in combo else combo
            try:
                combo_run = self._run_graph_once(probe, base_seed)
            except Exception as exc:
                return "", failures + [self._failure(
                    "modules 组合「%s」运行级执行" % label,
                    "编译/装配/注入/排空无异常",
                    "异常：%s: %s" % (type(exc).__name__, exc),
                    "模块层：组合运行异常")]
            digests.append(combo_run["digest"])
            baseline = combo_run  # 镜像下任一组合运行均同——M1/M2 基线
        if len(set(digests)) != 1:
            failures.append(self._failure(
                "modules 组合运行级执行摘要（声明镜像）",
                "全部 %d 组合摘要全等（定义级 modules 不进编译）" % len(digests),
                "%d 组合 %d 种摘要" % (len(digests), len(set(digests))),
                "模块层：组合改运行行为（声明镜像被打破）"))
        # (c) 同种子复跑确定性（全开组合抽检）
        probe_all = copy.deepcopy(definition)
        probe_all["modules"] = {key: True for key in keys}
        try:
            repeat = self._run_graph_once(probe_all, base_seed)
        except Exception as exc:
            return "", failures + [self._failure(
                "modules 全开组合复跑", "编译/装配/注入/排空无异常",
                "异常：%s: %s" % (type(exc).__name__, exc),
                "模块层：复跑异常")]
        if repeat["digest"] != digests[0]:
            failures.append(self._failure(
                "modules 全开组合复跑确定性", "同种子执行摘要一致",
                "摘要漂移", "模块层：组合执行非确定"))
        # (b) 节点级 M1/M2 生效（非复合节点；复合体父体关闭＝配置期 ConfigError，跳过）
        input_names = set(baseline["inputs"])
        m1_node = None
        m1_variant = copy.deepcopy(graph)
        for node in m1_variant.get("bodies") or []:
            if not isinstance(node, dict) or "children" in node:
                continue
            subs = node.get("subscribe") or []
            if subs and set(subs) & input_names:
                m1_node = node
                break
        if m1_node is None:
            for node in m1_variant.get("bodies") or []:
                if isinstance(node, dict) and "children" not in node and node.get("subscribe"):
                    m1_node = node
                    break
        if m1_node is not None:
            m1_node["modules"] = dict(m1_node.get("modules") or {})
            m1_node["modules"]["subscribe"] = False
            m1_id = str(m1_node.get("id"))
            m1_definition = {
                "graph": m1_variant, **{
                    key: value for key, value in definition.items()
                    if key != "graph"}}
            try:
                m1 = self._run_graph_once(m1_definition, base_seed)
                m1b = self._run_graph_once(m1_definition, base_seed)
            except Exception as exc:
                return "", failures + [self._failure(
                    "节点级 M1（%s subscribe=off）运行级执行" % m1_id,
                    "编译/装配/注入/排空无异常",
                    "异常：%s: %s" % (type(exc).__name__, exc),
                    "模块层：M1 组合运行异常")]
            if m1["delivered"].get(m1_id, 0) != 0:
                failures.append(self._failure(
                    "节点级 M1（%s）投递面" % m1_id,
                    "subscribe=off 投递/处理 trace 行恒零",
                    "投递/处理 %d 行" % m1["delivered"].get(m1_id, 0),
                    "模块层：M1 关断后仍有投递"))
            if m1["compiled"].get(m1_id, {}).get("subscribe") != []:
                failures.append(self._failure(
                    "节点级 M1（%s）编译面" % m1_id,
                    "compiled subscribe=[]（_apply_module_switches M1）",
                    "subscribe=%r" % (
                        m1["compiled"].get(m1_id, {}).get("subscribe"),),
                    "模块层：M1 编译面未清空"))
            if m1["digest"] != m1b["digest"]:
                failures.append(self._failure(
                    "节点级 M1（%s）确定性" % m1_id,
                    "同种子执行摘要一致", "摘要漂移",
                    "模块层：M1 执行非确定"))
        m2_node = None
        m2_variant = copy.deepcopy(graph)
        for node in m2_variant.get("bodies") or []:
            if not isinstance(node, dict) or "children" in node:
                continue
            if node.get("produce"):
                m2_node = node
                break
        if m2_node is not None:
            m2_node["modules"] = dict(m2_node.get("modules") or {})
            m2_node["modules"]["produce"] = False
            m2_id = str(m2_node.get("id"))
            m2_definition = {
                "graph": m2_variant, **{
                    key: value for key, value in definition.items()
                    if key != "graph"}}
            try:
                m2 = self._run_graph_once(m2_definition, base_seed)
                m2b = self._run_graph_once(m2_definition, base_seed)
            except Exception as exc:
                return "", failures + [self._failure(
                    "节点级 M2（%s produce=off）运行级执行" % m2_id,
                    "编译/装配/注入/排空无异常",
                    "异常：%s: %s" % (type(exc).__name__, exc),
                    "模块层：M2 组合运行异常")]
            compiled_view = m2["compiled"].get(m2_id, {})
            if compiled_view.get("produce") != [] or compiled_view.get("out_kinds") != []:
                failures.append(self._failure(
                    "节点级 M2（%s）编译面" % m2_id,
                    "compiled produce=[]/out_kinds=[]（_apply_module_switches M2）",
                    "produce=%r out_kinds=%r" % (
                        compiled_view.get("produce"),
                        compiled_view.get("out_kinds")),
                    "模块层：M2 编译面未清空"))
            if m2["digest"] != m2b["digest"]:
                failures.append(self._failure(
                    "节点级 M2（%s）确定性" % m2_id,
                    "同种子执行摘要一致", "摘要漂移",
                    "模块层：M2 执行非确定"))
        return "", failures

    def _suite_integration(self, record):
        """集成层：与其他统一体经事件流协作正确——过渡实现＝graph DSL 全图编译。"""
        definition = record.get("definition") or {}
        graph = definition.get("graph")
        if isinstance(graph, dict) and graph:
            from config.graph import compile_graph  # 惰性导入（避免装配期权重）
            try:
                compile_graph(graph)
            except Exception as exc:
                return "", [self._failure(
                    "graph DSL 编译", "编译通过",
                    "异常：%s: %s" % (type(exc).__name__, exc),
                    "集成层：编译失败")]
            return "", []
        return "", [self._failure(
            "definition.graph", "图 DSL 在位（生成类定义须含 graph）",
            "缺省/空", "集成层：无图可编译")]

    def _suite_replay(self, record):
        """回放层：定义版本+快照+事件重放→一致——过渡实现＝盘上重读一致＋版本链在位。"""
        definition = record.get("definition") or {}
        failures = []
        disk_record = self._load(str(record.get("id") or ""))
        once = _canonical(definition)
        again = _canonical(disk_record.get("definition") or {})
        if once != again:
            failures.append(self._failure(
                "definition.json 盘上重读", "与内存记录规范化一致",
                "漂移（内存 %d/盘 %d 字节）" % (len(once), len(again)),
                "回放层：落盘漂移"))
        version = disk_record.get("version")
        if not isinstance(version, str) or not SEMVER_RE.match(version):
            failures.append(self._failure(
                "记录 version=%r" % (version,), "语义化版本在位",
                "缺省/不合法", "回放层：版本链断"))
        try:
            if _canonical(json.loads(once)) != once:
                failures.append(self._failure(
                    "记录 JSON 往返", "等价", "漂移",
                    "回放层：往返不稳定"))
        except (TypeError, ValueError) as exc:
            failures.append(self._failure(
                "记录 JSON 往返", "等价", "异常：%s" % exc,
                "回放层：序列化异常"))
        return "", failures

    def _suite_generation(self, record):
        """生成一致性层：产物哈希==重新生成哈希（doc C §5.1:200；4.2 门禁③同源）。"""
        definition = record.get("definition") or {}
        artifacts = record.get("artifacts")
        if not isinstance(artifacts, dict):
            return "", [self._failure(
                "record.artifacts", "生成产物锁在位（须先 generate）",
                "缺省/非对象", "生成一致性层：无产物可比")]
        targets = artifacts.get("targets") or {}
        if not targets:
            return "", [self._failure(
                "record.artifacts.targets", "非空产物表",
                "空", "生成一致性层：无目标可比")]
        from config.generate import generate_artifact  # 惰性导入（纯函数）
        graph = definition.get("graph")
        failures = []
        for target, locked in sorted(targets.items()):
            if not isinstance(locked, dict) or not locked.get("sha256"):
                failures.append(self._failure(
                    "artifacts.targets[%s]" % target, "锁定 sha256 在位",
                    "缺省", "生成一致性层：锁缺失"))
                continue
            if not isinstance(graph, dict) or not graph:
                failures.append(self._failure(
                    "artifacts.targets[%s] 重生成" % target, "graph DSL 在位",
                    "缺省", "生成一致性层：无图可重生成"))
                continue
            try:
                artifact = generate_artifact(graph, str(target))
                digest = str(artifact.get("sha256") or "")
            except Exception as exc:
                failures.append(self._failure(
                    "artifacts.targets[%s] 重生成" % target, "哈希一致",
                    "异常：%s: %s" % (type(exc).__name__, exc),
                    "生成一致性层：重生成失败"))
                continue
            if digest != str(locked.get("sha256") or ""):
                failures.append(self._failure(
                    "artifacts.targets[%s] 重生成哈希" % target,
                    "sha256=%s" % str(locked.get("sha256"))[:16],
                    "sha256=%s" % digest[:16], "生成一致性层：产物哈希漂移"))
        return "", failures

    def generate_artifacts(self, def_id, targets=None, operator="") -> dict:
        """生成定义产物（generateArtifacts(id, targets)）→ Generated + 产物锁。

        要求定义携带 graph（生成类定义）；逐目标真生成（确定性摘要 sha256
        锁定到记录 artifacts），并落生成物库 artifacts/<name>/<version>/<target>/
        （config.generate.write_artifact_tree 唯一写者）。未知目标 400。
        """
        from config.generate import generate_artifact, write_artifact_tree  # 惰性导入
        record = self._load(def_id)
        if record["status"] not in ("Validated", "Generated"):
            raise TransitionError(
                "generate 仅允许 Validated/Generated（当前 %s，任务 4.3）" % record["status"])
        definition = record.get("definition") or {}
        graph = definition.get("graph")
        if not isinstance(graph, dict) or not graph:
            raise DefinitionValidationError(
                "定义未携带 graph（生成需要图 DSL；携带 graph 的定义才可 generate，4.1）")
        wanted = [str(target) for target in targets] if targets else [
            str(target) for target in (definition.get("targets") or ["execution-plan"])]
        if not wanted:
            raise DefinitionValidationError("生成目标为空（targets）")
        locked = {}
        source_digest = ""
        for target in wanted:
            try:
                artifact = generate_artifact(graph, target)
            except ValueError as exc:
                raise DefinitionValidationError(str(exc))
            if not source_digest:
                source_digest = str(artifact.get("source_digest") or "")
            locked[target] = {
                "sha256": artifact["sha256"],
                "hash": artifact["hash"],
                "bytes": int(artifact["bytes"]),
            }
        tree = write_artifact_tree(graph, base_dir=self.artifacts_dir, targets=wanted)
        record["artifacts"] = {
            "targets": locked,
            "lockedAt": time.time(),
            "sourceDigest": source_digest,  # 与落盘 manifest.source_digest 同源（_dsl_digest）
            "baseDir": tree.get("root", ""),
        }
        record["status"] = "Generated"
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        self._save(record, "generate", operator)
        return dict(record)

    # ---- 发布门禁材料（GateBody 读取口径，任务 4.2） ----

    def gate_context(self, def_id) -> dict:
        """发布门禁上下文：记录 + 上次发布 + 风险标记 + 迁移脚本清单。"""
        record = self._load(def_id)
        return {
            "record": dict(record),
            "lastRelease": self.last_release(def_id),
            "breaking": list(record.get("breaking") or []),
            "migrations": self.migration_names(def_id),
        }

    def _releases_dir(self, record) -> str:
        return os.path.join(self._record_dir(record["namespace"], record["name"]), "releases")

    def last_release(self, def_id):
        """最近一次发布清单（发布库 semver 版本最大者）；未发布返回 None。"""
        record = self._load(def_id)
        releases_dir = self._releases_dir(record)
        best = None
        if os.path.isdir(releases_dir):
            for name in os.listdir(releases_dir):
                base = name[:-5] if name.endswith(".json") else ""
                if not SEMVER_RE.match(base):
                    continue  # 设计稿整型版本号另册（4.6 收口）
                if best is None or _semver_key(base) > _semver_key(best[0]):
                    best = (base, os.path.join(releases_dir, name))
        if best is None:
            return None
        try:
            with open(best[1], encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            return None
        return payload if isinstance(payload, dict) else None

    def _published_baseline(self, def_id):
        """上次发布的定义快照（破坏性变更对比基线，doc C §7.3）。"""
        release = self.last_release(def_id)
        if not release:
            return None
        definition = release.get("definition")
        return definition if isinstance(definition, dict) else None

    def list_releases(self, def_id) -> list:
        """v3-7 任务 5（P5/H13）发布层版本清单（releases/ 语义化文件名新→旧）。

        发布向导步④「回滚点」数据源（只读零写零审计）：返回已发布版本号
        列表（semver 降序＝新→旧；每项即回滚点 releases/<version>.json）。
        """
        record = self._load(def_id)
        releases_dir = self._releases_dir(record)
        versions = []
        if os.path.isdir(releases_dir):
            for name in os.listdir(releases_dir):
                base = name[:-5] if name.endswith(".json") else ""
                if SEMVER_RE.match(base):
                    versions.append(base)
        return sorted(versions, key=_semver_key, reverse=True)

    def migration_names(self, def_id) -> list:
        """迁移层文件名清单（migrations/*.json）。"""
        record = self._load(def_id)
        mdir = os.path.join(self._record_dir(record["namespace"], record["name"]), "migrations")
        if not os.path.isdir(mdir):
            return []
        return sorted(
            name for name in os.listdir(mdir)
            if name.endswith(".json") and os.path.isfile(os.path.join(mdir, name))
        )

    def has_migration(self, def_id, to_version) -> bool:
        """是否已存在指向 to_version 的迁移脚本（文件名 *__<to>.json 或内容 to==版本）。"""
        to_version = str(to_version)
        record = self._load(def_id)
        mdir = os.path.join(self._record_dir(record["namespace"], record["name"]), "migrations")
        suffix = "__%s.json" % to_version
        for name in self.migration_names(def_id):
            if name.endswith(suffix):
                return True
            try:
                with open(os.path.join(mdir, name), encoding="utf-8") as handle:
                    content = json.load(handle)
            except (OSError, ValueError):
                continue
            if isinstance(content, dict) and str(content.get("to") or "") == to_version:
                return True
        return False

    def write_migration(self, def_id, from_version, to_version, steps=None, operator="") -> dict:
        """写迁移脚本（迁移层，任务 4.2 门禁②）：命名 <from>__<to>.json。"""
        record = self._load(def_id)
        mdir = os.path.join(self._record_dir(record["namespace"], record["name"]), "migrations")
        os.makedirs(mdir, exist_ok=True)
        payload = {
            "from": str(from_version),
            "to": str(to_version),
            "steps": list(steps or []),
            "operator": str(operator or ""),
            "writtenAt": time.time(),
        }
        _write_json(
            os.path.join(mdir, "%s__%s.json" % (_path_safe(from_version), _path_safe(to_version))),
            payload,
        )
        return payload

    def publish_definition(self, def_id, release_meta=None, operator="", checks=None) -> dict:
        """发布定义（publishDefinition(id, releaseMeta)）——GateBody 过四门禁后调用。

        落发布层 releases/<version>.json（发布清单 + 定义快照 + 门禁结论）；
        状态 Tested → Published；发布后风险标记核销（新基线）。同版本不可
        重复发布（409）。
        """
        record = self._load(def_id)
        if record["status"] != "Tested":
            raise TransitionError(
                "publish 仅允许 Tested（当前 %s；非法跳转拒绝，任务 4.3）" % record["status"])
        version = str(record["version"])
        if not SEMVER_RE.match(version):
            raise DefinitionValidationError(
                "版本必须语义化（^\\d+\\.\\d+\\.\\d+$，任务 4.2 门禁①）：%r" % (version,))
        release_path = os.path.join(self._releases_dir(record), "%s.json" % version)
        if os.path.isfile(release_path):
            raise DefinitionConflict(
                "发布清单已存在：%s（同版本不可重复发布，须提升版本，任务 4.2）" % version)
        now = time.time()
        release = {
            "id": def_id,
            "version": version,
            "releasedAt": now,
            "operator": str(operator or ""),
            "releaseMeta": dict(release_meta or {}),
            "checks": list(checks or []),
            "definition": copy.deepcopy(record.get("definition") or {}),
            "record": {
                "rev": int(record["rev"]),
                "status": "Published",
                "version": version,
                "schemaVersion": record["schemaVersion"],
            },
            "digest": definition_digest(record.get("definition") or {}),
        }
        os.makedirs(self._releases_dir(record), exist_ok=True)
        _write_json(release_path, release)
        record["status"] = "Published"
        record["publish"] = {
            "version": version,
            "releasedAt": now,
            "operator": str(operator or ""),
            "releaseMeta": dict(release_meta or {}),
            "digest": release["digest"],
        }
        record["breaking"] = []  # 发布即新基线：风险标记核销（doc C §7.3）
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = now
        self._save(record, "publish", operator)
        return dict(record)

    def rollback_definition(self, def_id, version, operator="") -> dict:
        """v3-7 任务 5（P5/H13）定义回滚（doc D:196-197 选目标版本→回滚）。

        回滚点＝发布层快照 releases/<version>.json（仅可回滚到已发布版本；
        同 doc D:196「选目标版本」）：定义/版本回退到目标版本发布快照，
        status 归 Generated（回滚即回到生成态——须重新 validate→test→
        publish 才能再发布，六态机口径不破）；validation/testResults/
        publish/artifacts 随内容回退作废（旧校验/测试/产物哈希对应旧内容，
        产物由管线层 regenerate 事件接续自动重锁——「自动重新生成」，
        判据 3）；breaking 清空（定义已回退到目标版本基线）。rev+1 一次
        _save（CHANGELOG action=rollback＋版本层全量快照——审计链可回溯）。
        回滚后 version 即目标版本：再发布须提升版本号（publish_definition
        同版本 409 既有口径把关）。
        """
        record = self._load(def_id)
        version = str(version or "")
        if not SEMVER_RE.match(version):
            raise DefinitionValidationError(
                "回滚目标版本必须语义化（^\\d+\\.\\d+\\.\\d+$）：%r" % (version,))
        release_path = os.path.join(self._releases_dir(record), "%s.json" % version)
        if not os.path.isfile(release_path):
            raise DefinitionNotFound(
                "回滚点不存在：releases/%s.json（仅可回滚到已发布版本）" % version)
        try:
            with open(release_path, encoding="utf-8") as handle:
                release = json.load(handle)
        except (OSError, ValueError) as exc:
            raise DefinitionValidationError(
                "回滚点不可读（releases/%s.json）：%s: %s"
                % (version, type(exc).__name__, exc))
        definition = release.get("definition")
        if not isinstance(definition, dict) or not definition:
            raise DefinitionValidationError(
                "发布快照未携带 definition（releases/%s.json）" % version)
        record["definition"] = copy.deepcopy(definition)
        record["version"] = str(release.get("version") or version)
        record["schemaVersion"] = str(
            definition.get("schemaVersion") or record.get("schemaVersion") or SCHEMA_VERSION)
        record["role"] = str(definition.get("role") or record.get("role") or "")
        record["status"] = "Generated"  # 回滚即回到生成态（六态机：须重新走 validate→test→publish）
        record["validation"] = None     # 旧校验结论对应旧内容：随回退作废
        record["testResults"] = None    # 旧测试结论同上
        record["publish"] = None        # 回滚即离开已发布态（再发布重走门禁）
        record["artifacts"] = None      # 旧产物哈希对应旧内容：待 regenerate 重锁（判据 3）
        record["breaking"] = []         # 定义已回退到目标版本基线
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        self._save(record, "rollback", operator)
        return dict(record)

    def deletion_baseline(self, def_id) -> dict:
        """v3-7 任务 5（P5/H13）删除检验基线健康（只读零写）——gate-check 门 4。

        doc D:192 四门之「删除检验」在发布预检（dry-run）里不真删（真删真
        恢复的 run_deletion_check 是独立运维动作，净 rev+2）；本方法评估其
        判定前提（零回归门就绪性）：其余未归档定义逐个只读全套件
        （_run_suites 纯读——同 run_deletion_check 基线段口径）——基线全过
        → 删除检验可判（就绪）；任一失败 → 回归判定不可信（须先修复基线）。
        无其余定义 → 空真 pass（无其他定义即无回归，run_deletion_check 同
        口径）。全程零写（不动 rev/status/审计/落盘——dry-run 语义）。
        """
        target = self._load(def_id)
        if target["status"] == "Archived":
            raise TransitionError(
                "定义已归档（Archived 不可发布预检）：须先 restore_definition 恢复")
        checked = {}
        failed = []
        for other_id in sorted(self._scan_ids()):
            if other_id == def_id:
                continue
            try:
                other = self._load(other_id)
            except DefinitionNotFound:
                continue  # 扫描窗口内消失：不计入基线（run_deletion_check 同口径）
            if other["status"] == "Archived":
                continue  # 已归档定义不参与「其余定义」
            report = self._run_suites(other, None)
            passed = bool(report.get("passed"))
            checked[other_id] = {
                "passed": passed,
                "counts": {
                    "passed": int(((report.get("counts") or {}).get("passed")) or 0),
                    "failed": int(((report.get("counts") or {}).get("failed")) or 0),
                },
            }
            if not passed:
                failed.append(other_id)
        return {
            "id": def_id,
            "checked": checked,
            "failed": failed,
            "passed": not failed,  # 空真：无其余定义 → True（无回归可判）
            "counts": {
                "checked": len(checked),
                "failed": len(failed),
            },
        }

    # ---- 设计稿（任务 4.6 收口：designs.<slug> 记录沿用定义库） ----

    def _design_versions(self, def_id) -> set:
        try:
            record = self._load(def_id)
        except DefinitionNotFound:
            return set()
        versions = set()
        releases_dir = self._releases_dir(record)
        if os.path.isdir(releases_dir):
            for name in os.listdir(releases_dir):
                base = name[:-5] if name.endswith(".json") else name
                if base.isdigit():
                    versions.add(int(base))
        return versions

    def _read_release(self, def_id, fname):
        try:
            record = self._load(def_id)
        except DefinitionNotFound:
            return None
        path = os.path.join(self._releases_dir(record), fname)
        try:
            with open(path, encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            return None
        if isinstance(payload, dict) and "dsl" in payload and isinstance(payload.get("manifest"), dict):
            return payload
        return None

    def _load_or_init_design(self, def_id) -> dict:
        try:
            return self._load(def_id)
        except DefinitionNotFound:
            namespace, name = self._split_id(def_id)
            now = time.time()
            return {
                "id": def_id,
                "namespace": namespace,
                "name": name,
                "role": "design",
                "version": "1.0.0",
                "schemaVersion": SCHEMA_VERSION,
                "definition": {"id": def_id, "role": "design"},
                "status": "Published",
                "rev": 0,
                "createdAt": now,
                "updatedAt": now,
                "validation": None,
                "artifacts": None,
                "testResults": None,
                "breaking": [],
                "publish": None,
                "preArchiveStatus": None,
                "archivedAt": None,
            }

    def publish_design(self, dsl, note="", operator="") -> dict:
        """设计稿发布新版本（任务 4.6 收口）→ 返回与遗留 publish_design 同形 manifest。

        落发布层 releases/<N>.json（{"dsl", "manifest"} 同形遗留 <N>.json）；
        manifest 字段 version/created/digest/parent/note/operator 与
        config.designer.publish_design 口径一致（digest 引其 _design_digest
        单一实现，回滚校验互通）。
        """
        from config.designer import _design_digest  # 摘要口径单一实现（声明私有依赖）
        dsl = copy.deepcopy(dsl)
        if not isinstance(dsl, dict):
            raise DefinitionValidationError("dsl 必须是 JSON 对象")
        def_id = "designs.%s" % _slug(str(dsl.get("name") or "design"))
        versions = self._design_versions(def_id)
        next_version = (max(versions) if versions else 0) + 1
        parent = ""
        if versions:
            payload = self._read_release(def_id, "%d.json" % max(versions))
            if payload is not None:
                parent = str(payload["manifest"].get("digest") or "")
        manifest = {
            "version": str(next_version),
            "created": datetime.datetime.now().isoformat(),
            "digest": _design_digest(dsl),
            "parent": parent,
            "note": str(note or ""),
            "operator": str(operator or ""),
        }
        record = self._load_or_init_design(def_id)
        releases_dir = self._releases_dir(record)
        os.makedirs(releases_dir, exist_ok=True)
        _write_json(
            os.path.join(releases_dir, "%d.json" % next_version),
            {"dsl": dsl, "manifest": manifest},
        )
        record["definition"] = {
            "id": def_id,
            "role": "design",
            "graph": dsl,
            "note": str(note or ""),
        }
        record["version"] = "1.%d.0" % next_version
        record["status"] = "Published"
        record["rev"] = int(record.get("rev") or 0) + 1
        record["updatedAt"] = time.time()
        record["publish"] = {
            "version": manifest["version"],
            "releasedAt": manifest["created"],
            "operator": str(operator or ""),
            "releaseMeta": {},
            "digest": manifest["digest"],
        }
        self._save(record, "publish", operator)
        # 应答为 manifest 拷贝＋记录 id（ui/ops.js 读 version；registry 审计载荷
        # 读 id 关联 designs.<slug>；落盘 manifest 不携带 id，保持遗留文件形）。
        result = dict(manifest)
        result["id"] = def_id
        return result

    def list_designs(self) -> list:
        """设计稿版本清单（全部 designs.<slug> 记录发布清单中的 manifest，版本升序）。"""
        ns_dir = os.path.join(self.root, "designs")
        manifests = []
        if not os.path.isdir(ns_dir):
            return []
        for name in sorted(os.listdir(ns_dir)):
            if not os.path.isdir(os.path.join(ns_dir, name)):
                continue
            def_id = "designs.%s" % name
            for number in sorted(self._design_versions(def_id)):
                payload = self._read_release(def_id, "%d.json" % number)
                if payload is None:
                    continue
                manifest = payload.get("manifest")
                if isinstance(manifest, dict):
                    manifests.append(manifest)
        manifests.sort(key=lambda item: int(str(item.get("version") or "0")))
        return manifests

    def rollback_design(self, version) -> dict:
        """检出历史设计版本 → {"dsl", "manifest"}；digest 校验失败/版本不存在抛域错。

        口径与遗留 config.designer.rollback 一致（digest 重算比对）。
        """
        from config.designer import _design_digest  # 摘要口径单一实现（声明私有依赖）
        version = str(version)
        if not version.isdigit():
            raise DefinitionValidationError("版本号非法: %r" % (version,))
        ns_dir = os.path.join(self.root, "designs")
        if os.path.isdir(ns_dir):
            for name in sorted(os.listdir(ns_dir)):
                if not os.path.isdir(os.path.join(ns_dir, name)):
                    continue
                payload = self._read_release("designs.%s" % name, "%s.json" % version)
                if payload is None:
                    continue
                manifest = payload.get("manifest") or {}
                actual = _design_digest(payload.get("dsl") or {})
                recorded = str(manifest.get("digest") or "")
                if actual != recorded:
                    raise DefinitionValidationError(
                        "设计稿校验失败: 版本 %s digest 不匹配（重算 %s，登记 %s，文件可能被篡改）"
                        % (version, actual, recorded))
                return {"dsl": payload["dsl"], "manifest": manifest}
        raise DefinitionNotFound("版本不存在: %s" % version)

    def migrate_legacy_designs(self, legacy_dir, operator="system") -> dict:
        """旧设计库迁移（任务 4.6）：artifacts/designs/<N>.json → 发布层迁入。

        幂等：已迁入的版本号跳过（imported 只计新增）；payload 结构与遗留
        <N>.json 一致（{"dsl", "manifest"}）。
        """
        legacy = os.path.abspath(str(legacy_dir))
        result = {"legacy": legacy, "imported": 0, "skipped": 0}
        if not os.path.isdir(legacy):
            result["absent"] = True
            return result
        entries = []
        for name in os.listdir(legacy):
            base = name[:-5] if name.endswith(".json") else None
            if base and base.isdigit():
                entries.append((int(base), name))
        entries.sort()
        for number, name in entries:
            try:
                with open(os.path.join(legacy, name), encoding="utf-8") as handle:
                    payload = json.load(handle)
            except (OSError, ValueError):
                result["skipped"] += 1
                continue
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("dsl"), dict)
                or not isinstance(payload.get("manifest"), dict)
            ):
                result["skipped"] += 1
                continue
            dsl = payload["dsl"]
            manifest = payload["manifest"]
            def_id = "designs.%s" % _slug(str(dsl.get("name") or "design"))
            if number in self._design_versions(def_id):
                result["skipped"] += 1  # 幂等：该版本已迁入
                continue
            record = self._load_or_init_design(def_id)
            releases_dir = self._releases_dir(record)
            os.makedirs(releases_dir, exist_ok=True)
            _write_json(
                os.path.join(releases_dir, "%d.json" % number),
                {"dsl": copy.deepcopy(dsl), "manifest": copy.deepcopy(manifest)},
            )
            record["definition"] = {
                "id": def_id,
                "role": "design",
                "graph": copy.deepcopy(dsl),
                "note": str(manifest.get("note") or ""),
            }
            record["version"] = "1.%d.0" % number
            record["status"] = "Published"
            record["rev"] = int(record.get("rev") or 0) + 1
            record["updatedAt"] = time.time()
            record["publish"] = {
                "version": str(number),
                "releasedAt": str(manifest.get("created") or ""),
                "operator": str(operator or ""),
                "releaseMeta": {},
                "digest": str(manifest.get("digest") or ""),
            }
            self._save(record, "migrate_designs", operator)
            result["imported"] += 1
        return result
