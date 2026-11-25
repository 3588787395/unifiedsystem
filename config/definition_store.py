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
  测试请求       run_tests           testDefinition(id, suites)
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
import re
import time

# 定义元模型版本（任务 4.1：schemaVersion 缺省值；元模型即本文件钉定的记录/定义结构）
SCHEMA_VERSION = "1.0.0"
# 定义语义化版本格式（任务 4.2 门禁①）
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
DEFAULT_VERSION = "0.1.0"

# 六态（doc C §8 / 任务 4.3）
STATES = (
    "Draft", "Validated", "Generated", "Tested", "Published", "Archived",
)

# 测试套件（任务 4.5 链路表 run_tests；过渡实现见 test_definition 文档）
TEST_SUITES = ("schema", "state", "snapshot", "contract", "integration")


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

    def test_definition(self, def_id, suites=None, operator="") -> dict:
        """测试定义（testDefinition(id, suites)）——测试结果回写（doc C §5.2:206）。

        过渡实现（任务 4.5 声明）：TesterBody 属任务 10；此处跑 schema/state/
        snapshot/contract/integration 五套件（真实校验，非空壳），结果写
        tests/results-*.json（测试层）并回写记录 testResults；全过 → Tested，
        否则留 Generated。
        """
        record = self._load(def_id)
        if record["status"] not in ("Generated", "Tested"):
            raise TransitionError(
                "run_tests 仅允许 Generated/Tested（当前 %s；须先 generate，任务 4.3）"
                % record["status"])
        results = self._run_suites(record, suites)
        rdir = self._record_dir(record["namespace"], record["name"])
        tests_dir = os.path.join(rdir, "tests")
        os.makedirs(tests_dir, exist_ok=True)
        _write_json(os.path.join(tests_dir, "results-%d.json" % int(time.time() * 1000)), results)
        record["testResults"] = copy.deepcopy(results)
        record["status"] = "Tested" if results.get("passed") else "Generated"
        record["rev"] = int(record["rev"]) + 1
        record["updatedAt"] = time.time()
        self._save(record, "run_tests", operator)
        return dict(record)

    def _run_suites(self, record, suites) -> dict:
        wanted = tuple(suites) if suites else TEST_SUITES
        unknown = [name for name in wanted if name not in TEST_SUITES]
        if unknown:
            raise DefinitionValidationError(
                "未知测试套件：%r（可用：%s）" % (unknown, "/".join(TEST_SUITES)))
        definition = record.get("definition") or {}
        suite_results = {}
        for suite in wanted:
            started = time.time()
            error = ""
            try:
                error = self._run_one_suite(suite, definition)
            except DefinitionError as exc:
                error = str(exc)
            except Exception as exc:  # 单套件异常不吞：记为该套件失败
                error = "%s: %s" % (type(exc).__name__, exc)
            suite_results[suite] = {
                "passed": error == "",
                "error": error,
                "ms": round(time.time() - started, 6),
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

    def _run_one_suite(self, suite, definition) -> str:
        """单套件执行（返回 "" 即通过，否则错误文案）。"""
        if suite == "schema":
            errors = validate_body_definition(definition)
            return "; ".join(errors[:5])
        if suite == "state":
            state = definition.get("state") or {}
            if state:
                schema = state.get("schema")
                if isinstance(schema, str):
                    try:
                        json.loads(schema)
                    except ValueError as exc:
                        return "state.schema 不是合法 JSON 文本：%s" % exc
                default = state.get("default")
                if default is not None:
                    try:
                        json.loads(_canonical(default))
                    except (TypeError, ValueError) as exc:
                        return "state.default 不可 JSON 序列化：%s" % exc
            return ""
        if suite == "snapshot":
            try:
                once = _canonical(definition)
                again = _canonical(json.loads(once))
                return "" if once == again else "定义非字节稳定（序列化两次不一致）"
            except (TypeError, ValueError) as exc:
                return "定义不可规范化序列化：%s" % exc
        if suite == "contract":
            contract = definition.get("contract")
            if not isinstance(contract, dict):
                return "缺少 contract（doc C §2.1 流契约）"
            signature = contract.get("signature")
            if not isinstance(signature, dict):
                return "缺少 contract.signature（doc C §2.1 流契约）"
            for side in ("inputs", "outputs"):
                ports = signature.get(side)
                if not isinstance(ports, list) or not ports:
                    return "contract.signature.%s 必须是非空端口列表" % side
            kinds = [str(port.get("kind")) if isinstance(port, dict) else str(port)
                     for port in signature.get("outputs") or []]
            if len(set(kinds)) != len(kinds):
                return "contract.signature.outputs 事件 kind 重复：%s" % kinds
            return ""
        if suite == "integration":
            graph = definition.get("graph")
            if isinstance(graph, dict) and graph:
                from config.graph import compile_graph  # 惰性导入（避免装配期权重）
                try:
                    compile_graph(graph)
                except Exception as exc:
                    return "graph 编译失败：%s: %s" % (type(exc).__name__, exc)
                return ""
            return "定义未携带 graph（integration 需图 DSL；生成类定义须含 graph）"
        return "未知套件：%r" % (suite,)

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
