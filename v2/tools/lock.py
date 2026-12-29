"""结界上锁：七组手写核心文件的 sha256 清单 + 审批强制。

三条机器强制规则（取代“自觉”）：
  R-lock-1  冻结组（core/）的任何改动，seal 必须附带有效审批单，否则拒绝写入。
  R-lock-2  存在待审批项时，校验退出码 2 —— “锁通过”不再等于“已批准”。
  R-lock-3  审批单的两位审批人必须互不相同，且都不得是变更作者。

依据：
  v14.0 §1.1   8 不变量 / 8 协议定义 / 装配规则 / 事件信封 / 流契约 / 定时注册 /
               快照槽 / 资源协议 —— 冻结
  v14.0 §2.6   高风险变更（8 不变量/协议/引擎）需 ≥2 人审批
  v23.0 §5     结界代码进 CI 白名单；预提交钩子拒绝改动；改动需 ≥2 人审批
  v22.0 Y4     演化必须人审

退出码：0 = 锁一致且无待审批；1 = 锁不一致；2 = 锁一致但存在待审批项。
退出码（**设计约束，不得合并**，审核 VERDICT-08 建议固定）：
    0 = 锁一致、所有审批单有效、无待审批项 —— 唯一可以宣布「通过」的状态
    1 = 锁不一致，或审批单无效，或锁的变化未经批准 —— 事实错误
    2 = 锁一致且单有效，但存在待审批项 —— 流程状态，不是错误

    三者不可合并：2 与 1 混淆会让「待审批」看起来像「锁坏了」，
    从而在排障时被误改成修改实现（VERDICT-08 §1.3 的验收错误正是靠这个分层纠正的）。
"""
from __future__ import annotations

import hashlib
import json
import sys
import os
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
LOCK = ROOT / "locks" / "seal.lock.json"
DECISIONS = ROOT / "locks" / "decisions"
PENDING = ROOT / "locks" / "PENDING-APPROVALS.json"

SEALED: dict[str, str] = {
    "engine": "engine",
    "core": "core",
    "meta": "meta",
    "formation": "seal/formation.py",
    "body_form": "seal/body_form.py",
    "test_stub": "tests/stub.py",
    "terminal": "terminal",
}

# R49 P0-3：七组封印之外仍需逐文件审批的生产/配置追踪范围。
# 不改变“七组结界”定义（FROZEN/SEALED 仍恰好 7 组），但把这些低风险生产文件与
# 配置一起纳入 seal.lock 的 `tracked` 组：相对外部基线的任何增删改都必须有
# approved DECISION 声明精确 after 哈希，否则 seal/verify fail-closed。
TRACKED_GROUP = "tracked"
TRACKED_FILES: dict[str, str] = {
    "cli.py": "cli.py",
    "pipeline.py": "pipeline.py",
    "evolution.py": "evolution.py",
    "workbench.py": "workbench.py",
    "growth.py": "growth.py",
    "resources": "resources",
    "runtime": "runtime",
    "config": "config",
    "ui": "ui",
    "tools": "tools",
}

# 需要审批的组：七组**全部**（R1，审核 VERDICT-04 §1.5）。seal() 直接读它 —— 唯一事实源。
# 此前只有 core/ —— 改引擎、阵法、元统一体后不带审批单 seal 照样 EXIT=0，
# 正是上轮出事的同一入口。
# 依据：v23.0 §5.1 阵法/色身/生活环境「手写常数核心，改动需 ≥2 人审批」；
#       v14.0 §2.6 引擎高风险、元统一体中风险，均需人审。
FROZEN: frozenset[str] = frozenset(SEALED)

# v14.0 §2.6 + R49 P1-8：高风险(8不变量/协议/引擎/CI规则)≥2人；中/高/显式审批的低风险单一律要求
# 2 名互异非作者审批人（与 independence_check 统一）；仅低风险且 approvers=[] 自动登记。
HIGH_RISK_PREFIXES = ("core/", "engine/", "seal/", "tools/lock.py", ".github/")
MEDIUM_RISK_PREFIXES = ("meta/", "terminal/", "tests/stub.py")


def classify_risk(changed_files: list[str] | tuple[str, ...]) -> dict[str, Any]:
    """按改动文件归类风险等级并给出所需审批人数（A4 分级审批唯一事实源）。"""
    files = [str(f).replace("\\", "/").split(" (")[0].strip() for f in (changed_files or [])]
    norm = [f[3:] if f.startswith("v2/") else f for f in files]
    if not norm:
        return {"tier": "high", "required_approvers": 2, "files": files, "basis": "未声明改动文件默认按高风险 fail-closed"}
    if any(any(n.startswith(p) or n == p for p in HIGH_RISK_PREFIXES) for n in norm):
        return {"tier": "high", "required_approvers": 2, "files": files, "basis": "8不变量/协议/引擎/CI规则"}
    if any(any(n.startswith(p) or n == p for p in MEDIUM_RISK_PREFIXES) for n in norm):
        return {"tier": "medium", "required_approvers": 2, "files": files, "basis": "元统一体实现/终端（TXT-14 需 ≥2 人审批）"}
    return {"tier": "low", "required_approvers": 0, "files": files, "basis": "资源/配置低风险自动"}


def required_approvers(changed_files: list[str] | tuple[str, ...]) -> int:
    return int(classify_risk(changed_files)["required_approvers"])

REQUIRED_DECISION_FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "author",
    "status",
    "changed_files",
    "sha256_before",
    "sha256_after",
    "evidence",
    "document_basis",
    "rollback",
    "approvers",
)


# ---------------------------------------------------------------- 哈希
def _files(entry: str) -> list[Path]:
    path = ROOT / entry
    if path.is_dir():
        return _dir_files(entry, path)
    return [path]


def _rel(path: Path) -> str:
    return str(path.relative_to(ROOT)).replace("\\", "/")


def scan() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for name, entry in SEALED.items():
        out[name] = _hash_group(name, _files(entry))
    tracked: dict[str, str] = {}
    for entry in TRACKED_FILES.values():
        for path in _files(entry):
            if path.is_file():
                tracked[_rel(path)] = _hash_file(TRACKED_GROUP, path)
    out[TRACKED_GROUP] = dict(sorted(tracked.items()))
    return out


# ---------------------------------------------------------------- 审批单
def _decisions() -> list[dict[str, Any]]:
    if not DECISIONS.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(DECISIONS.glob("DECISION-*.json")):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise SystemExit(f"审批单不可读: {path.name}: {exc}") from exc
    return out


def _decision_problems(decision: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    missing = [f for f in REQUIRED_DECISION_FIELDS if f not in decision]
    if missing:
        problems.append(f"缺字段 {missing}")
        return problems
    approvers = decision.get("approvers") or []
    author = decision.get("author")
    if not isinstance(author, str) or not author.strip():
        problems.append("缺变更作者（author 为空，无法判定是否自批）")
    risk = classify_risk(decision.get("changed_files") or [])
    need = int(risk["required_approvers"])
    if not isinstance(approvers, list):
        problems.append(f"审批人须为列表，实为 {type(approvers).__name__}")
        return problems
    low_auto = need == 0 and not approvers
    expected = 2 if not low_auto else 0
    if not low_auto and len(approvers) != expected:
        problems.append(f"变更审批人须恰好 {expected} 人（仅低风险且 approvers=[] 自动登记除外），实为 {len(approvers)}")
        return problems
    if not low_auto:
        bad_humans = [a for a in approvers if not is_human_approver(a)]
        if bad_humans:
            problems.append(f"审批人必须是人类（human:<姓名> 或普通姓名），拒绝 AI/代理身份: {bad_humans}")
    if len(set(approvers)) != len(approvers):
        problems.append("审批人不得相同")
    if author in approvers:
        problems.append("变更作者不得审批自己的变更")
    return problems


def approved_decision(decision_id: str) -> dict[str, Any] | None:
    for decision in _decisions():
        if decision.get("id") == decision_id:
            if decision.get("status") != "approved":
                raise SystemExit(f"审批单 {decision_id} 状态为 {decision.get('status')!r}，未获批准")
            problems = _decision_problems(decision)
            if problems:
                raise SystemExit(f"审批单 {decision_id} 无效: {problems}")
            return decision
    raise SystemExit(f"找不到审批单 DECISION-{decision_id}.json")


# ---------------------------------------------------------------- 待审批
def _load_pending() -> list[dict[str, Any]]:
    if not PENDING.exists():
        return []
    return json.loads(PENDING.read_text(encoding="utf-8")).get("items", [])


def _save_pending(items: list[dict[str, Any]]) -> None:
    PENDING.parent.mkdir(parents=True, exist_ok=True)
    PENDING.write_text(json.dumps({"items": items}, indent=2, ensure_ascii=False), encoding="utf-8")


def register_pending(item: dict[str, Any]) -> None:
    items = [i for i in _load_pending() if i.get("id") != item.get("id")]
    items.append(item)
    _save_pending(items)


def resolve_pending(decision_id: str) -> int:
    """解除待审批项。R3：必须先有**已批准**的审批单（复用同一套校验），否则拒绝。

    没有这条校验时，任何人都能用 `pending --resolve` 清空清单，
    再让被篡改的状态拿到 EXIT=0（审核 VERDICT-04 §1.6）。
    """
    approved_decision(decision_id)  # 未批准/无效/不存在 → SystemExit
    items = _load_pending()
    kept = [i for i in items if i.get("decision") != decision_id]
    _save_pending(kept)
    return len(items) - len(kept)


# ---------------------------------------------------------------- 校验
def diff_against_lock(current: dict[str, dict[str, str]] | None = None) -> dict[str, list[str]]:
    """返回 {组: [变更文件…]}；冻结组与非冻结组分开看。"""
    if not LOCK.exists():
        return {"__nolock__": ["缺少 locks/seal.lock.json"]}
    expected = json.loads(LOCK.read_text(encoding="utf-8"))
    actual = current or scan()
    changed: dict[str, list[str]] = {}
    for group, files in actual.items():
        for rel, digest in files.items():
            before = expected.get(group, {}).get(rel)
            if before is None:
                changed.setdefault(group, []).append(f"{rel} (新增)")
            elif before != digest:
                changed.setdefault(group, []).append(rel)
    for group, files in expected.items():
        for rel in files:
            if rel not in actual.get(group, {}):
                changed.setdefault(group, []).append(f"{rel} (删除)")
    return changed


def _is_sha256(value: Any) -> bool:
    """64 位小写十六进制。"""
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _normalise_path(raw: Any) -> str:
    """规范化审批单里的路径：去注释、统一 /、去掉 v2/ 前缀。"""
    text = str(raw).strip().replace("\\", "/")
    # 允许「路径 (中文说明)」写法：只取路径部分（含空格的路径用引号书写时不会以空格+括号结尾）
    for marker in (" (", "（"):
        if marker in text:
            text = text.split(marker, 1)[0].strip()
    while text.startswith("./"):
        text = text[2:]
    if text.startswith("v2/"):
        text = text[len("v2/"):]
    return text


def decision_files(decision: dict[str, Any]) -> set[str]:
    """审批单授权改动的文件集合（路径基准：相对 v2/，与 scan() 一致）。

    规范化三类历史写法：
      - 带说明的条目：`"v2/tests/x.py (说明)"` / 全角括号
      - glob：`"v2/config/bodies/*/body.yaml"` → 展开为 ROOT 下真实存在的相对路径
      - Windows 反斜杠与小括号路径前缀
    无法展开的 glob 保留原串（verify 会如实报「不在磁盘上」而不是静默放行）。
    """
    out: set[str] = set()
    for raw in decision.get("changed_files") or []:
        rel = _normalise_path(raw)
        if not rel:
            continue
        if any(ch in rel for ch in "*?["):
            matches = [p for p in ROOT.glob(rel) if p.is_file()]
            if matches:
                out.update(p.relative_to(ROOT).as_posix() for p in matches)
            else:
                out.add(rel)
        else:
            out.add(rel)
    return out


def _declares_deletion(decision: dict[str, Any], rel: str) -> bool:
    """审批单是否**显式声明**删除该文件（sha256_after 里键存在且值为 null）。

    与 `_declared_hash(...) is None` 的区别：后者在「键不存在」时也返回 None，
    那表示“没声明”，不能当作批准删除。
    """
    declared = decision.get("sha256_after") or {}
    if not isinstance(declared, dict):
        return False
    for key in (rel, "v2/" + rel):
        if key in declared and declared[key] is None:
            return True
    return False


def _declared_hash(decision: dict[str, Any], rel: str) -> Any:
    declared = decision.get("sha256_after") or {}
    if not isinstance(declared, dict):
        return None
    return declared.get(rel, declared.get("v2/" + rel))


def check_decision_covers(
    decision: dict[str, Any],
    touched: set[str],
    hash_of: Callable[[str], str | None],
) -> list[str]:
    """一条规则、两条路径共用：审批单必须**覆盖范围**且**声明内容哈希**。

    `touched` 里的路径相对 v2/（与 scan() 一致）；`hash_of(rel)` 给出该文件
    **即将被固化**的内容哈希（seal 路径取 scan 结果，钩子路径取暂存区 blob）。

    返回问题列表（空 = 通过）。此前这套校验只写在 seal() 里，钩子另写了一份
    且漏掉内容哈希 —— 于是 R4/R8 在单元测试里全绿，端到端却一律放行。
    """
    problems: list[str] = []
    unauthorized = sorted(touched - decision_files(decision))
    if unauthorized:
        problems.append("审批单未授权以下文件: " + ", ".join(unauthorized))
        return problems
    for rel in sorted(touched):
        expected = _declared_hash(decision, rel)
        if not _is_sha256(expected):
            problems.append(f"{rel}: 审批单未声明有效目标哈希（须为 64 位十六进制）")
            continue
        actual = hash_of(rel)
        if actual != expected:
            problems.append(f"{rel}: 内容哈希与审批单不符（批准后又被改动）")
    return problems


def verify() -> tuple[int, list[str]]:
    """退出码：0 = 锁一致、审批单全部有效、无待审批；1 = 锁不一致或审批单无效；2 = 有待审批项。

    R2：CI 实际跑的是这条路径，所以审批单规则（2 人 / 互异 / 非作者）
    必须在这里执行——只放在 `seal --decision` 里等于没执行。
    """
    SCAN_ISSUES.clear(); problems: list[str] = []
    for group, files in diff_against_lock().items():
        for rel in files:
            problems.append(f"{group}/{rel}")
    if problems or _scan_problems():
        LAST_APPROVAL_COVERAGE[:] = approval_coverage(_split_disk_diff(diff_against_lock())); return 1, problems + _scan_problems()  # M59-09

    # R13/R17（审核 VERDICT-06 §1.5、VERDICT-07 R17）：校验「每个文件的当前内容被某一张
    # approved 单批准过」。
    #
    # R13 的原始规格写成「每张 approved 单都必须匹配当前内容」，那是错的：
    # 审批单是**累积的历史记录**，同一文件的第二次合法改动会让第一次的旧单永远不符，
    # 而唯一的出路是删除或篡改旧单 —— 等于逼人伪造审批历史。
    #
    # 现在的判据：对每个出现在任一 approved 单 changed_files 里的文件 f，
    #   ∃ approved 单 d：declared_hash(d, f) 是合法 sha256 且 == disk_hash(f)
    current = scan()

    def _sealed_rel(rel: str) -> bool:
        for entry in SEALED.values():
            base = entry.rstrip("/")
            if (ROOT / entry).is_dir() or entry.endswith("/"):
                if rel == base or rel.startswith(base + "/"):
                    return True
            elif rel == base:
                return True
        return False

    def disk_hash(rel: str) -> str | None:
        """文件当前哈希：七组内取 scan()（缺省=被删除）；七组外（B/C 单的 cli.py、
        body.yaml、测试等）直接读磁盘字节，而不是当作「被删除」。"""
        found = next((current[g].get(rel) for g in current if rel in current[g]), None)
        if found is not None:
            return found
        if _sealed_rel(rel):
            return None
        path = ROOT / rel
        if path.is_file():
            return hashlib.sha256(path.read_bytes()).hexdigest()
        return None

    approved: list[dict[str, Any]] = []
    for decision in _decisions():
        if decision.get("status") == "approved":
            issues = _decision_problems(decision)
            if not decision_files(decision):
                issues = issues + ["changed_files 为空：一张什么都没批准的「已批准」单无效"]
            if issues:
                problems.append(f"审批单 {decision.get('id')} 无效: {issues}")
            else:
                approved.append(decision)
        if decision.get("status") not in ("approved", "pending", "rejected"):
            problems.append(f"审批单 {decision.get('id')} 状态非法: {decision.get('status')!r}")
    if problems:
        return 1, problems

    for rel in sorted({f for d in approved for f in decision_files(d)}):
        disk = disk_hash(rel)
        if disk is None:
            # R20：单里对该文件显式声明 sha256_after=null，表示**批准删除**，不再报红。
            # 未声明删除的单遇到文件消失 → 仍然报红（R17 边界 a）。
            # 注意：必须用 _declared_hash 取（它兼容带/不带 v2/ 前缀），
            # 且要区分「键不存在」与「值为 null」——前者是没声明，后者才是批准删除。
            if any(rel in decision_files(d) and _declares_deletion(d, rel) for d in approved):
                continue
            problems.append(f"{rel}: 已被批准过的文件不在磁盘上（被删除）")
            continue
        if not any(_is_sha256(h) and h == disk for h in (_declared_hash(d, rel) for d in approved)):
            problems.append(f"{rel}: 当前内容未被任何一张已批准的审批单批准（批准后又被改动）")
    if problems:
        return 1, problems

    # R20（审核 VERDICT-08）：**锁文件的变化必须被批准。**
    #
    # R13/R17 都以「单」为主语（每张单是否与磁盘相符），于是「没有单」不在范围内：
    # 零审批 + 手写锁（用别的工具重算哈希、以为自己在“重新上锁”）能让 CI 全绿。
    # 这里改以「锁的变化」为主语：取 HEAD 里的锁作基线，逐条比对当前锁，
    # 每个变化的文件都要求 ∃ 一张 approved 单批准**变化后的内容**。
    problems.extend(check_lock_delta(approved))
    if problems:
        return 1, problems

    pending = _load_pending()
    if pending:
        return 2, [f"待审批: {i.get('id')} — {i.get('title', '')}" for i in pending]
    return 0, []


def baseline_lock() -> tuple[dict[str, dict[str, str]] | None, str]:
    """取**可信基线**锁。返回 (基线, 说明)；基线为 None 表示无法校验差量（fail-closed）。

    R21（审核 VERDICT-09）：基线必须来自**被审对象之外**。
    此前用 `git show HEAD:…`——攻击者把伪造的锁一起提交后，HEAD 即伪造后的锁，
    差量恒为零，CI 全绿（实测：`verify_r21_finding.py` 复现 EXIT=0）。

    现在只认环境变量 `V2_BASELINE_LOCK`（指向基线锁文件）：
    - CI：checkout 用 fetch-depth: 0，由 base sha（PR base / push 前提交）导出 base 锁写入该文件。
      base sha 由 GitHub 事件提供，攻击者无法通过修改自己提交的内容来篡改。
    - 本地：不设该变量 → fail-closed。需要本地校验时，调用方显式导出并声明其信任的基线
      （如 `git show HEAD:… > base.json` 并 `set V2_BASELINE_LOCK=base.json`）——
      这是调用方**可见的选择**，不是工具默默采用。
    - 不可从当前提交树取任何文件当基线（含 HEAD~1：浅克隆不可用且可重写）。

    首次提交（base sha 处还没有锁）：CI 写入 `{}`，按空基线处理，全部文件视为新增。
    """
    path = os.environ.get("V2_BASELINE_LOCK", "").strip()
    if not path:
        return None, "缺少可信基线，无法校验锁差量（fail-closed）：请设置 V2_BASELINE_LOCK（CI 由 base sha 导出）"
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"基线文件不可读（{exc}），fail-closed"
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return None, f"基线文件无法解析（{exc}），fail-closed"
    if not isinstance(data, dict):
        return None, "基线文件格式非法（须为对象），fail-closed"
    return data, f"外部基线 {Path(path).name}"


def check_lock_delta(approved: list[dict[str, Any]]) -> list[str]:
    """锁的每个变化都必须被某张 approved 单批准（R20）。

    - 新增/修改：∃ 单 d，d.changed_files 含 f，且 declared_hash(d, f) == 新哈希
    - 删除：∃ 单 d，d.changed_files 含 f，且 sha256_after[f] 显式为 null（声明了删除）
    """
    baseline, note = baseline_lock()
    if baseline is None:
        return [f"锁差量检查无法进行：{note}（fail-closed）"]
    current = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}

    changed: dict[str, tuple[str | None, str | None]] = {}
    for group, files in current.items():
        for rel, digest in files.items():
            old = (baseline.get(group) or {}).get(rel)
            if old != digest:
                changed[rel] = (old, digest)
    for group, files in baseline.items():
        for rel in files:
            if rel not in (current.get(group) or {}):
                changed.setdefault(rel, (files[rel], None))

    problems: list[str] = []
    for rel, (old, new) in sorted(changed.items()):
        if new is None:
            if not any(rel in decision_files(d) and _declares_deletion(d, rel) for d in approved):
                problems.append(f"{rel}: 锁中删除该文件未经批准")
            continue
        ok = any(
            rel in decision_files(d) and _is_sha256(_declared_hash(d, rel)) and _declared_hash(d, rel) == new
            for d in approved
        )
        if not ok:
            verb = "新增" if old is None else "变化"
            problems.append(f"{rel}: 锁的{verb}未经批准（{note}）")
    return problems


# ---------------------------------------------------------------- seal
def _covers_multi(decisions: list[dict[str, Any]], touched: set[str], hash_of: Callable[[str], str | None]) -> list[str]:
    """多张审批单并集覆盖：每张单负责自己授权的那部分文件。

    要求：每个被改文件至少被一张单授权且其声明哈希 == 即将固化哈希；
    任何被改文件若不被任何单授权 / 无有效哈希 → 问题列表非空。
    """
    problems: list[str] = []
    for rel in sorted(touched):
        covering = [d for d in decisions if rel in decision_files(d)]
        if not covering:
            problems.append(f"审批单未授权以下文件: {rel}")
            continue
        declared_ok = any(_is_sha256(_declared_hash(d, rel)) and _declared_hash(d, rel) == hash_of(rel) for d in covering)
        if not declared_ok:
            if any(_is_sha256(_declared_hash(d, rel)) for d in covering):
                problems.append(f"{rel}: 内容哈希与审批单不符（批准后又被改动）")
            else:
                problems.append(f"{rel}: 审批单未声明有效目标哈希（须为 64 位十六进制）")
    return problems


def seal(decision_id: str | None, decision_ids: list[str] | None = None) -> int:
    ids = list(decision_ids or [])
    if decision_id and decision_id not in ids:
        ids.insert(0, decision_id)
    changed = diff_against_lock()
    changed.pop("__nolock__", None)
    # FROZEN 是七组结界的审批事实源；tracked 组是同等的逐文件审批追踪范围（R49）
    guarded = {g: f for g, f in changed.items() if g in set(FROZEN) | {TRACKED_GROUP}}
    touched = {rel.split(" (")[0] for files in guarded.values() for rel in files}
    current: dict[str, dict[str, str]] = {}

    risk = classify_risk(sorted(touched)) if touched else {"tier": "low", "required_approvers": 0}
    if touched and not ids and TRACKED_GROUP in guarded:
        print("拒绝上锁：治理追踪文件发生改动，必须附审批单（不得低风险自动上锁）")
        for rel in sorted(touched):
            print(f"  - {rel}")
        print("用法: python v2/tools/lock.py seal --decision <审批单ID> [--decision <审批单ID2> ...]")
        return 1
    if touched and not ids and int(risk["required_approvers"]) == 0:
        print(f"低风险变更自动上锁（风险={risk['tier']}，所需审批=0）: {len(touched)} 文件")
    elif touched and not ids:
        # R1：FROZEN 覆盖全部七组
        print("拒绝上锁：结界文件发生改动，必须附审批单")
        for group, files in guarded.items():
            for rel in files:
                print(f"  - {group}/{rel}")
        print("用法: python v2/tools/lock.py seal --decision <审批单ID> [--decision <审批单ID2> ...]")
        return 1

    if ids:
        decisions = [approved_decision(i) for i in ids]  # 状态 + 2 人 + 互异 + 非作者；失败即 SystemExit
        current = scan()

        def hash_of(rel: str) -> str | None:
            return next((current[g].get(rel) for g in current if rel in current[g]), None)

        # 单张单：沿用原规则（同一张单必须覆盖全部 touched）；多张单：并集覆盖。
        problems = _covers_multi(decisions, touched, hash_of) if len(decisions) > 1 else check_decision_covers(decisions[0], touched, hash_of)
        if problems:
            label = ", ".join(ids)
            print(f"拒绝上锁：审批单 {label} 不满足：")
            for item in problems:
                print(f"  - {item}")
            return 1
    current = current or scan()  # 无改动且无审批单：按现状刷新锁
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"已上锁: {LOCK}" + (f"（依据审批单 {', '.join(ids)}）" if ids else ""))
    return 0


def _split_disk_diff(diff: dict[str, list[str]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for group, items in sorted(diff.items()):
        if group == "__nolock__":
            rows.append({"group": "__nolock__", "file": "locks/seal.lock.json", "status": "missing", "before_sha256": None, "after_sha256": None})
            continue
        for raw in sorted(items):
            rel = raw.split(" (")[0]
            status = "deleted" if raw.endswith(" (删除)") else ("added" if raw.endswith(" (新增)") else "modified")
            rows.append({"group": group, "file": rel, "status": status, "before_sha256": None, "after_sha256": None})
    return rows


def _baseline_delta_rows() -> list[dict[str, Any]]:
    """列出当前锁相对外部可信基线的变化（用于锁已重封但无审批单的原因分类）。"""
    baseline, _note = baseline_lock()
    if baseline is None or not LOCK.exists():
        return []
    try:
        current = json.loads(LOCK.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows: list[dict[str, Any]] = []
    for group, files in sorted(current.items()):
        for rel, digest in sorted((files or {}).items()):
            old = (baseline.get(group) or {}).get(rel)
            if old != digest:
                rows.append({"group": group, "file": rel, "status": "added" if old is None else "modified", "before_sha256": old, "after_sha256": digest})
    for group, files in sorted(baseline.items()):
        for rel, digest in sorted((files or {}).items()):
            if rel not in (current.get(group) or {}):
                rows.append({"group": group, "file": rel, "status": "deleted", "before_sha256": digest, "after_sha256": None})
    return rows


def status_report() -> dict[str, Any]:
    """R50 P1-5：可脚本解析的锁校验报告（退出码 + 差异文件 + 二选一原因分类 + 处置动作）。"""
    code, problems = verify()
    disk_diff = diff_against_lock()
    disk_rows = _split_disk_diff(disk_diff)
    diff_files: list[str] = []
    if SCAN_ISSUES:
        unreadable = [dict(item) for item in SCAN_ISSUES]
        rows = [{"group": item.get("group") or "", "file": item.get("file") or "",
                 "status": "unreadable", "error": item.get("error")} for item in unreadable]
        diff_files = []
        for item in unreadable:
            f = "v2/" + str(item.get("file") or "")
            if f not in diff_files:
                diff_files.append(f)
        for r in disk_rows:
            f = ("v2/" + r["file"]) if r["group"] != "__nolock__" else "v2/locks/seal.lock.json"
            if f not in diff_files and not any(f.endswith(str(u.get("file") or "")) for u in unreadable):
                diff_files.append(f)
        return {
            "exit_code": 1,
            "status": "LOCK_MISMATCH",
            "diff_files": diff_files,
            "diffs": rows,
            "groups": sorted({str(r.get("group")) for r in rows if r.get("group")}),
            "reason_class": "unreadable_files",
            "reason_zh": "扫描期存在不可读文件（IO/环境），无法判定锁是否一致",
            "recommended_action": "先恢复不可读文件/文件系统可见性，再重跑锁校验；不得据此宣称锁通过",
            "problems": problems,
            "unreadable_files": unreadable,
            "approval_coverage": approval_coverage(rows),
        }
    baseline, baseline_note = baseline_lock()
    if code == 1 and baseline is None:
        rows = disk_rows or _baseline_delta_rows()
        diffs = rows
        disk_diff_files = [("v2/" + r["file"]) if r["group"] != "__nolock__" else "v2/locks/seal.lock.json" for r in disk_rows]
        diff_files = [("v2/" + r["file"]) if r["group"] != "__nolock__" else "v2/locks/seal.lock.json" for r in rows]
        reason_class = "baseline_missing"
        reason_zh = "缺少可信基线，无法比对锁差量（fail-closed）"
        if disk_rows:
            reason_zh += f"；同时磁盘有 {len(disk_rows)} 项与 seal.lock 的差量（磁盘已改而锁未重封）"
        action = "设置 V2_BASELINE_LOCK 指向被审对象之外的可信基线后重跑；同时按 diff_files 复验并走 seal（冻结/追踪组须附双签审批单）或还原磁盘改动"
        return {
            "exit_code": 1,
            "status": "LOCK_MISMATCH",
            "diff_files": diff_files,
            "diffs": diffs,
            "groups": sorted({str(r.get("group")) for r in diffs if r.get("group")}),
            "reason_class": reason_class,
            "reason_zh": reason_zh,
            "recommended_action": action,
            "problems": problems,
            "unreadable_files": [],
            "reason_detail": {
                "baseline_status": "missing",
                "baseline_note": baseline_note,
                "disk_change_reason_class": "disk_changed_lock_not_resealed" if disk_rows else None,
                "disk_diff_files": disk_diff_files,
                "baseline_diff_files": diff_files,
            },
            "approval_coverage": approval_coverage(diffs),
        }
    if disk_rows:
        diff_files = [("v2/" + r["file"]) if r["group"] != "__nolock__" else "v2/locks/seal.lock.json" for r in disk_rows]
        reason_class, reason_zh = "disk_changed_lock_not_resealed", "磁盘已改而锁未重封"
        action = "先复验并走 seal（受追踪/冻结组须附双签审批单），或还原磁盘改动"
        diffs = disk_rows
    elif code == 1:
        delta_rows = _baseline_delta_rows()
        diffs = delta_rows
        diff_files = ["v2/" + r["file"] for r in delta_rows]
        if any("锁差量检查无法进行" in p for p in problems):
            reason_class, reason_zh = "baseline_missing", "缺少可信基线，无法校验锁差量（fail-closed）"
            action = "设置 V2_BASELINE_LOCK 指向被审对象之外的可信基线后重跑"
        else:
            if not diff_files:
                diff_files = [("v2/" + p.split(":")[0].lstrip("/")) if not p.startswith("v2/") else p.split(":")[0] for p in problems]
            reason_class, reason_zh = "lock_resealed_without_approval", "锁已重封但改动无审批单"
            action = "补 approved 审批单（恰好 2 名互异非作者）或恢复原锁，再重新 seal"
    elif code == 2:
        reason_class, reason_zh = "pending_approval", "锁一致但存在待审批项（流程状态，不是锁坏了）"
        action = "等待/完成待审批项，不得据此宣称通过"
        diffs = []
    else:
        reason_class, reason_zh = "ok", "锁一致且审批单有效、无待审批"
        action = "无需处置"
        diffs = []
    return {
        "exit_code": code,
        "status": {0: "LOCK_OK", 1: "LOCK_MISMATCH", 2: "LOCK_OK_PENDING_APPROVAL"}[code],
        "diff_files": diff_files,
        "diffs": diffs,
        "groups": sorted({str(r.get("group")) for r in diffs}) if diffs else [],
        "reason_class": reason_class,
        "reason_zh": reason_zh,
        "recommended_action": action,
        "problems": problems,
        "unreadable_files": [],
        "reason_detail": {
            "baseline_status": "present" if baseline is not None else "missing",
            "baseline_note": baseline_note,
            "disk_change_reason_class": "disk_changed_lock_not_resealed" if reason_class == "disk_changed_lock_not_resealed" else None,
        },
        "approval_coverage": approval_coverage(diffs) if diffs else [],
    }


# ---------------------------------------------------------------- CLI
import re  # noqa: E402  人类审批校验用（置于末尾保持历史行号稳定）


def is_human_approver(approver: Any) -> bool:
    """审批人必须是可识别的人类：显式 human:<姓名> 或不含角色冒号的普通姓名；AI/代理/工作台 ID 一律拒绝。"""
    if not isinstance(approver, str):
        return False
    a = approver.strip()
    if not a:
        return False
    if a.startswith("human:"):
        return len(a) > len("human:")
    if ":" in a:
        return False
    low = a.lower()
    if any(tok in low for tok in ("agent", "auditor", "workbench", "assistant", "system", "bot")):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_.\-\u4e00-\u9fff]+", a))


def main(argv: list[str]) -> int:
    if argv and argv[0] == "seal":
        ids: list[str] = []
        i = 1
        while i < len(argv):
            if argv[i] == "--decision":
                if i + 1 >= len(argv):
                    print("--decision 需要审批单 ID")
                    return 1
                ids.append(argv[i + 1])
                i += 2
            else:
                i += 1
        return seal(ids[0] if ids else None, ids)
    if argv and argv[0] in ("status", "scanner"):
        as_json = "--json" in argv[1:]
        report = status_report()
        if as_json:
            print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        else:
            print(f"exit_code: {report['exit_code']}")
            print(f"差异文件: {json.dumps(report['diff_files'], ensure_ascii=False)}")
            print(f"原因分类: {report['reason_class']} / {report['reason_zh']}")
            print(f"建议动作: {report['recommended_action']}")
            for item in report["problems"]:
                print(f"  - {item}")
            print(report["status"])
        return int(report["exit_code"])
    if argv and argv[0] == "pending":
        decision_id = argv[2] if len(argv) > 2 and argv[1] == "--resolve" else None
        if decision_id:
            print(f"已解除待审批: {resolve_pending(decision_id)} 项")
            return 0
        for item in _load_pending():
            print(f"  - {item.get('id')} [{item.get('status')}] {item.get('title')}")
        return 0
    code, problems = verify()
    if code == 1:
        print("结界校验失败：")
        for item in problems:
            print(f"  - {item}")
        return 1
    if code == 2:
        print("结界校验：锁文件一致，但存在待审批项（不得据此宣布通过）：")
        for item in problems:
            print(f"  - {item}")
        return 2
    print(f"结界校验通过：{len(SEALED)} 组结界文件与锁文件一致，且无待审批项")
    return 0


# ---------------------------------------------------------------- 扫描容错辅助（P2-1/P2-4）
# 扫描期不可读文件（IO/FUSE stale 等环境故障）：逐文件容错记录，不拖垮整次报告（VERDICT-99 P2-1）
SCAN_ISSUES: list[dict[str, str]] = []


def _is_transient(rel_path: Path) -> bool:
    """运行期临时/隐藏残留（.test-registry.jsonl、.fuse*、*.tmp）不属于锁范围（P1-1/P2-1 审计发现）。"""
    if "__pycache__" in rel_path.parts:
        return True
    if any(part.startswith(".") for part in rel_path.parts):
        return True
    return rel_path.suffix in (".pyc", ".tmp", ".swp")


def _dir_files(entry: str, path: Path) -> list[Path]:
    try:
        candidates = sorted(path.rglob("*"))
    except OSError as exc:
        SCAN_ISSUES.append({"group": "", "file": entry, "error": f"{type(exc).__name__}: {exc}"})
        return []
    return [p for p in candidates if p.is_file() and not _is_transient(p.relative_to(ROOT))]


def _read_bytes(path: Path) -> bytes:
    return path.read_bytes()


def _hash_file(group: str, path: Path) -> str:
    rel = _rel(path)
    try:
        return hashlib.sha256(_read_bytes(path)).hexdigest()
    except OSError as exc:
        SCAN_ISSUES.append({"group": group, "file": rel, "error": f"{type(exc).__name__}: {exc}"})
        return ""


def _hash_group(name: str, paths: list[Path]) -> dict[str, str]:
    rows: dict[str, str] = {}
    for p in paths:
        rel = _rel(p)
        try:
            rows[rel] = hashlib.sha256(_read_bytes(p)).hexdigest()
        except OSError as exc:
            SCAN_ISSUES.append({"group": name, "file": rel, "error": f"{type(exc).__name__}: {exc}"})
    return rows


def _scan_problems() -> list[str]:
    return [f"不可读文件: {item['group']}/{item['file']}: {item['error']}" for item in SCAN_ISSUES]


LAST_APPROVAL_COVERAGE: list[dict[str, Any]] = []


def approval_coverage(rows: list[dict[str, Any]], current: dict[str, dict[str, str]] | None = None) -> list[dict[str, Any]]:
    """只读产出「差量文件 → 命中的 approved 审批单 / 未命中」对照（M59-09）。

    锁红时 verify() 不得再短路这项治理可见性；只做覆盖对照，不改变任何 exit 0/1/2 判定语义。
    """
    current = current or scan()
    decisions = _decisions()
    valid_approved = [
        d for d in decisions
        if d.get("status") == "approved" and decision_files(d) and not _decision_problems(d)
    ]

    def _sealed_rel(rel: str) -> bool:
        for entry in SEALED.values():
            base = entry.rstrip("/")
            if (ROOT / entry).is_dir() or entry.endswith("/"):
                if rel == base or rel.startswith(base + "/"):
                    return True
            elif rel == base:
                return True
        return False

    def disk_hash(rel: str) -> str | None:
        found = next((current[g].get(rel) for g in current if rel in current[g]), None)
        if found is not None:
            return found
        if _sealed_rel(rel):
            return None
        path = ROOT / rel
        if path.is_file():
            return hashlib.sha256(path.read_bytes()).hexdigest()
        return None

    out: list[dict[str, Any]] = []
    for row in rows:
        rel = str(row.get("file") or "")
        if not rel:
            continue
        matched = [d for d in decisions if d.get("status") == "approved" and rel in decision_files(d)]
        matched_valid = [d for d in valid_approved if rel in decision_files(d)]
        hash_ok: list[str] = []
        for d in matched_valid:
            if row.get("status") == "deleted" or disk_hash(rel) is None:
                if _declares_deletion(d, rel):
                    hash_ok.append(str(d.get("id")))
            else:
                declared = _declared_hash(d, rel)
                if _is_sha256(declared) and declared == disk_hash(rel):
                    hash_ok.append(str(d.get("id")))
        out.append({
            "file": rel,
            "group": row.get("group") or "",
            "status": row.get("status") or "modified",
            "approved_decision_ids": sorted(str(d.get("id")) for d in matched),
            "valid_approved_decision_ids": sorted(str(d.get("id")) for d in matched_valid),
            "hash_matched_decision_ids": sorted(hash_ok),
            "covered": bool(hash_ok),
            "reason": "covered_by_approved_decision" if hash_ok else ("approved_decision_hash_stale" if matched else "no_approved_decision"),
        })
    return out


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
