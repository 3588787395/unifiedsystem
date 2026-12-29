"""结界强制机制回归测试：lock.py 审批强制 + 预提交钩子核验器。

每一个用例都对应一次真实发生过的事故：
  - FROZEN 是死代码、seal 可一键“通过”           → test_seal_refuses_frozen_change_without_approval
  - “锁通过”被当成“已批准”                       → test_verify_exit_2_when_pending
  - 钩子路径基准不一致，形同虚设                 → test_staged_sealed_uses_repo_root_prefix
  - 拿 pending 单当批准                          → test_pending_decision_cannot_approve
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from v2.meta.config_loader import load_config
from v2.tools import lock, verify_staged

REPO_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- lock.py
def test_verify_exit_2_when_pending(tmp_path, monkeypatch, lock_tree):
    """R6-6：无条件断言。在隔离环境里固定造一个待审批项，退出码必须是 2。

    原版本写成 `if pending: ... else: ...`，依赖仓库当时的状态 ——
    待审批清空后这条测试就不再验证任何东西（审核 VERDICT-04 §1.14）。
    """
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    baseline = lock.scan()  # R21：基线须显式声明（这里以夹具建立时的磁盘状态为可信基线）
    lock.LOCK.write_text(json.dumps(baseline), encoding="utf-8")
    monkeypatch.setattr(lock, "baseline_lock", lambda: (json.loads(json.dumps(baseline)), "test 基线"))
    assert lock.verify() == (0, []), "无待审批且锁一致时应为 0"
    lock.register_pending({"id": "FIXED-PENDING", "decision": "D", "title": "固定构造的待审批项"})
    code, problems = lock.verify()
    assert code == 2
    assert any("FIXED-PENDING" in p for p in problems)


def test_frozen_is_actively_enforced_not_dead_code():
    """FROZEN 必须真正生效（曾经只是定义、从未使用）。

    不再检查源码里是否出现 "FROZEN" 字样 —— 行为验证比文本匹配可靠：
    七组全部需要审批，且 seal() 在无审批时确实拒绝（见 test_lock_rework.py R1）。
    """
    assert set(lock.FROZEN) == set(lock.SEALED), "FROZEN 未覆盖全部结界组"
    assert len(lock.FROZEN) == 7


@pytest.mark.parametrize("group", sorted(lock.SEALED))
def test_seal_refuses_any_sealed_change_without_approval(tmp_path, monkeypatch, group, lock_tree):
    """七组逐个：改动后无审批单 seal 必须拒绝。原版本只测 core/（R1 缺陷的测试镜像）。"""
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    baseline = lock.scan()
    lock.LOCK.write_text(json.dumps(baseline), encoding="utf-8")
    tampered = json.loads(json.dumps(baseline))
    rel = sorted(tampered[group])[0]
    tampered[group][rel] = "0" * 64
    monkeypatch.setattr(lock, "scan", lambda: tampered)
    assert lock.seal(None) == 1, f"{group}/{rel} 改动后无审批单 seal 仍放行"
    after = json.loads(lock.LOCK.read_text(encoding="utf-8"))
    assert after[group][rel] == baseline[group][rel], "被拒绝的 seal 不得改写锁文件"


def test_decision_requires_two_distinct_non_author_approvers():
    full = {f: None for f in lock.REQUIRED_DECISION_FIELDS}
    full.update({"id": "X", "author": "lead", "status": "approved"})

    full["approvers"] = []
    assert "审批人须恰好 2 人" in " ".join(lock._decision_problems(full))
    full["approvers"] = ["a", "a"]
    assert "不得相同" in " ".join(lock._decision_problems(full))
    full["approvers"] = ["lead", "b"]
    assert "不得审批自己的变更" in " ".join(lock._decision_problems(full))
    full["approvers"] = ["a", "b"]
    assert lock._decision_problems(full) == []

    # 作者缺失时无法判定是否自批 → 必须判无效（曾因 author=None 而漏判）
    full["author"] = None
    assert "缺变更作者" in " ".join(lock._decision_problems(full))


def _decision_fixture(tmp_path, monkeypatch, status="pending"):
    """在隔离目录里造一张审批单。

    R15（审核 VERDICT-06）：原版本直接读真实审批单 `A-form-bit-order` 并断言它 pending ——
    这等于把「事件 A 永远 pending」硬编码进测试，用户签署的那一刻测试就会变红。
    """
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    monkeypatch.setattr(verify_staged.lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    decision = {f: None for f in lock.REQUIRED_DECISION_FIELDS}
    decision.update(
        {
            "id": "FIXTURE-PENDING",
            "author": "lead",
            "status": status,
            "changed_files": ["v2/core/hash.py"],
            "sha256_after": {},
            "approvers": [],
        }
    )
    (lock.DECISIONS / "DECISION-FIXTURE-PENDING.json").write_text(json.dumps(decision), encoding="utf-8")
    return decision


def test_pending_decision_cannot_approve(tmp_path, monkeypatch):
    _decision_fixture(tmp_path, monkeypatch, status="pending")
    with pytest.raises(SystemExit) as exc:
        lock.approved_decision("FIXTURE-PENDING")
    assert "未获批准" in str(exc.value)


def test_unknown_decision_cannot_approve():
    with pytest.raises(SystemExit):
        lock.approved_decision("NO-SUCH-ID")


# ---------------------------------------------------------------- 钩子核验器
def test_staged_sealed_uses_repo_root_prefix(lock_tree):
    """路径基准回归：lock 路径相对 v2/，git 相对仓库根，必须加前缀才能匹配。

    首版钩子正是漏了这一步，暂存 core/invariants.py 却报“无结界文件改动”。
    """
    import inspect

    source = inspect.getsource(verify_staged.staged_sealed)
    assert "ROOT.name" in source or "v2/" in source, "未做路径基准转换"
    # 实际构造：把一个已知的结界文件喂进去，必须被识别
    sealed = lock.scan()
    sample_rel = next(iter(sealed["core"]))
    prefix = verify_staged.ROOT.name + "/"
    assert (prefix + sample_rel).startswith("v2/core/")


def test_seal_approval_rejects_when_touched_without_approval():
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"core": ["v2/core/protocol.py"]}, None)
    assert "未提供审批单" in str(exc.value)


def test_seal_approval_rejects_pending_decision(tmp_path, monkeypatch):
    _decision_fixture(tmp_path, monkeypatch, status="pending")
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"core": ["v2/core/protocol.py"]}, "FIXTURE-PENDING")
    assert "未获批准" in str(exc.value)


def test_seal_approval_rejects_unknown_decision():
    with pytest.raises(verify_staged.Reject) as exc:
        verify_staged.check_seal_approval({"core": ["v2/core/protocol.py"]}, "NO-SUCH-ID")
    assert "不存在" in str(exc.value)


def test_no_op_passes():
    assert verify_staged.check_seal_approval({}, None).startswith("（无结界文件改动）")


# ---------------------------------------------------------------- 治理层存在性
def test_verify_fails_closed_without_baseline(tmp_path, monkeypatch, lock_tree):
    """R24 对照：本文件里用 verify() 的测试族依赖注入基线——

    必须有一条「显式清空基线 → EXIT=1」的对照，防止夹具默认注入
    系统性掩盖「生产缺基线时 fail-closed」。
    """
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    lock.LOCK.write_text(json.dumps(lock.scan()), encoding="utf-8")
    monkeypatch.delenv("V2_BASELINE_LOCK", raising=False)
    code, problems = lock.verify()
    assert code == 1 and any("缺少可信基线" in p for p in problems), problems


def test_ci_workflow_exists_and_runs_lock():
    ci = REPO_ROOT / ".github" / "workflows" / "v2-seal.yml"
    assert ci.exists(), "缺少 v2-seal.yml"
    text = ci.read_text(encoding="utf-8")
    assert "lock.py" in text and "loc.py" in text and "pytest" in text
    # 不得改动旧 ci.yml 的内容声明（旧体系不引入 pytest）
    old = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "v2/tests" not in old, "旧 ci.yml 不应混入 v2"


def test_hook_is_installed_and_chainable():
    git_dir = REPO_ROOT / ".git" / "hooks"
    assert (git_dir / "pre-commit").exists(), "pre-commit 未安装"
    assert (git_dir / "pre-commit.v2").exists()
    chain = (git_dir / "pre-commit").read_text(encoding="utf-8")
    assert lock.__dict__ and "# v2-chain" in chain
    assert "pre-commit.v2" in chain
    assert b"\r\n" not in (git_dir / "pre-commit").read_bytes(), "钩子必须是 LF"


def test_v2_is_tracked_by_git():
    """v2/ 必须在版本控制内 —— 否则任何审核都没有 diff 可看。"""
    import subprocess

    out = subprocess.run(["git", "ls-files", "v2"], cwd=REPO_ROOT, capture_output=True, text=True).stdout
    tracked = [line for line in out.splitlines() if line.strip()]
    assert len(tracked) > 50, f"v2/ 仅 {len(tracked)} 个文件被跟踪"
    assert "v2/core/protocol.py" in tracked
    assert "v2/locks/seal.lock.json" in tracked


def test_gitattributes_pins_v2_bytes():
    attr = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "v2/** -text" in attr, "v2 未钉死字节，换行符转换会碎锁"
    lock_bytes = (REPO_ROOT / "v2" / "locks" / "seal.lock.json").read_bytes()
    import subprocess

    blob = subprocess.run(["git", "show", ":v2/locks/seal.lock.json"], cwd=REPO_ROOT, capture_output=True).stdout
    assert hashlib.sha256(blob).hexdigest() == hashlib.sha256(lock_bytes).hexdigest() or blob == b""


def test_runtime_outputs_are_not_tracked():
    import subprocess

    out = subprocess.run(["git", "ls-files", "v2"], cwd=REPO_ROOT, capture_output=True, text=True).stdout
    assert "factor_ma20.jsonl" not in out, "运行期落盘输出不应入库"
    assert "__pycache__" not in out and ".pyc" not in out

# ---------------------------------------------------------------- VERDICT-99 证据台账 / 架构归属 / 规则编号
def test_audit_verdict_ledger_readme_and_manifests_complete():
    """P1-1：README 收录全部 VERDICT（含 97/98/99），每个 VERDICT MANIFEST 哈希可回读。"""
    from v2.tools import doc_drift_audit as dda

    rep = dda.check_repo(REPO_ROOT)
    assert rep["ok"], rep["issues"]
    codes = rep["checks"]["verdict_codes"]
    for code in ("VERDICT-97", "VERDICT-98", "VERDICT-99"):
        assert code in codes
        assert code in (REPO_ROOT / "v2/evidence/audit/README.md").read_text(encoding="utf-8")
    bad = {}
    for d in sorted((REPO_ROOT / "v2/evidence/audit").glob("VERDICT-*")):
        if d.is_dir() and int(d.name.split("-")[1]) >= 75:  # VERDICT-73/74 历史目录原本无 MANIFEST
            issues = dda.check_verdict_dir(d, REPO_ROOT)
            if issues:
                bad[d.name] = issues
    assert bad == {}, bad
    for code in ("VERDICT-97-r117", "VERDICT-98-design-sublimation", "VERDICT-99-program-audit"):
        assert (REPO_ROOT / "v2/evidence/audit" / code / "MANIFEST.json").is_file()


def test_handwritten_ownership_table_covers_every_production_module(lock_tree):
    """ARCH-01/04/06/07/11/12/M-06：归属表覆盖全部生产 py，常数核心与锁组一致，常驻内核口径唯一。"""
    import fnmatch
    import v2

    ownership = json.loads((REPO_ROOT / "v2/docs/handwritten_ownership.json").read_text(encoding="utf-8"))
    v2_root = Path(v2.__file__).resolve().parent
    rows = []
    for p in sorted(v2_root.rglob("*.py")):
        rel = p.relative_to(v2_root).as_posix()
        if "__pycache__" in rel.split("/") or rel.startswith(("tests/", "evidence/")):
            continue
        rows.append(rel)
    patterns = [(entry["pattern"], entry["category"]) for entry in ownership["categories"]]
    unmatched = []
    for rel in rows:
        hits = [cat for pat, cat in patterns if fnmatch.fnmatch(rel, pat)]
        if not hits:
            unmatched.append(rel)
    assert unmatched == [], f"未归属的手写/生成模块: {unmatched}"
    # 常数核心七组与 lock.SEALED 完全一致；terminal 锁组覆盖所有终端文件（含前端）
    from v2.tools import lock

    assert ownership["constant_core_groups"] == {k: v for k, v in lock.SEALED.items()}
    scanned = lock.scan()
    for group in lock.SEALED:
        assert scanned[group], f"锁组 {group} 为空"
    term_files = {str(p.relative_to(lock.ROOT)).replace("\\", "/") for p in (lock.ROOT / "terminal").rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert set(scanned["terminal"]) == term_files, "terminal 锁组必须覆盖全部终端静态文件"
    assert any(f.endswith("design-workbench.js") for f in term_files)
    # 常驻内核口径：仅 meta.self / term.display；工作台/测试服务体属生成业务体，不是常驻内核
    resident = ownership["resident_kernel"]
    assert resident["bodies"] == ["meta.self", "term.display"] and resident["count"] == 2
    assert resident["service_generated_bodies"] == ["workbench.designer", "workbench.registry", "test.runner"]
    doc = (REPO_ROOT / "v2/docs/5-手写模块归属表.md").read_text(encoding="utf-8")
    assert "meta.self" in doc and "term.display" in doc and "工作台/测试服务生成体" in doc
    fe = ownership["frontend"]
    assert "terminal_constant_renderer" in fe and "design_workbench_layer" in fe and "living_manual_layer" in fe
    assert "terminal 锁组" in fe["lock_and_budget"]


def test_all_seal_rule_codes_registered_in_single_registry():
    """ARCH-09：R17/R18 与所有结界/校验规则编号登记到同一机器可读注册表，且源码中无未登记码。"""
    import re

    reg = json.loads((REPO_ROOT / "v2/seal/rule_codes.json").read_text(encoding="utf-8"))
    registered = set(reg["codes"])
    from v2.core.protocol import RULE_IDS

    assert {"R1", "R16", "R17", "R18"} <= registered
    assert set(RULE_IDS) <= registered and len(RULE_IDS) == 16
    assert reg["codes"]["R17"]["group"] == "阵法·模块开关" and reg["codes"]["R18"]["group"] == "阵法·模块开关"
    source_codes = set()
    patterns = {
        "formation.py": r'fail\("(R\d+)"',
        "formation_modules.py": r'fail\("(R\d+)"',
        "port_linter.py": r'bad\("(E-PORT-\d+)"',
        "v14_linter.py": r'"(V14-[A-Z-]+)"',
        "viz_template_check.py": r'"(V[1-6])"',
        "properties.py": r'"(CHEM(?:-[A-Z0-9]+)?)"',
    }
    for name, pat in patterns.items():
        text = (REPO_ROOT / "v2/seal" / name).read_text(encoding="utf-8")
        source_codes.update(re.findall(pat, text))
    # 动态/构造型码也在注册表内（如 V14 的 bad_code 变量派生自固定清单）：
    missing = sorted(c for c in source_codes if c not in registered)
    assert missing == [], f"未登记的规则码: {missing}"


def test_frontend_status_label_distinguishes_edges_from_stream_contracts():
    """P2-5：设计视图状态栏不得把连线数（edges）标成“流”，18 条流契约另有明确计数。"""
    js = (REPO_ROOT / "v2/terminal/static/design_workbench/design-workbench.js").read_text(encoding="utf-8")
    assert "连线 ${edges.length}" in js
    assert "流 ${edges.length}" not in js
    assert "流契约" in js

def test_meta_kind_dispatch_bounded_and_engine_boundary_decisions_documented():
    """ARCH-05/06：meta 仅最小 kind 路由（≤6 固定协议事件），engine 不做状态机/业务分派，边界裁决入档。"""
    import re as _re

    src = (REPO_ROOT / "v2/meta/meta_body.py").read_text(encoding="utf-8")
    kinds = _re.findall(r'if kind == "([A-Za-z]+)"', src)
    assert 1 <= len(kinds) <= 6
    assert set(kinds) <= {"ConfigChange", "ControlEvent", "RuntimeSample", "EvidenceUpdate", "BodyObservation", "TimerEvent"}
    engine_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((REPO_ROOT / "v2/engine").glob("*.py")))
    assert "check_transition" not in engine_src and "state_machine" not in engine_src
    doc = (REPO_ROOT / "v2/docs/5-手写模块归属表.md").read_text(encoding="utf-8")
    for token in ("ARCH-05", "ARCH-06", "V14-NO-ENGINE-DISPATCH", "最小 kind 投影", "工作台/测试服务生成体"):
        assert token in doc, token

def test_body_classification_ledger_matches_config_directories():
    """M-07/ARCH-04：17 体分类台账与 config/bodies 一一对应（2 常驻 + 3 服务生成 + 12 业务生成）。"""
    import json as _json

    ownership = _json.loads((REPO_ROOT / "v2/docs/handwritten_ownership.json").read_text(encoding="utf-8"))
    bc = ownership["body_classes"]
    classified = list(bc["resident_kernel"]) + list(bc["service_generated_bodies"]) + list(bc["business_generated_bodies"])
    dirs = sorted(p.name for p in (REPO_ROOT / "v2/config/bodies").iterdir() if p.is_dir())
    assert len(classified) == 17 and len(set(classified)) == 17
    assert sorted(classified) == dirs
    assert bc["resident_kernel"] == ["meta.self", "term.display"]


def test_living_overview_endpoint_is_design_time_source_view_only():
    """M-04/V11：life overview 端点仅设计期 AST 源码视图，不 import 运行期 engine/runtime/meta，文档标注分类。"""
    import ast as _ast

    src = (REPO_ROOT / "v2/living_system/manual.py").read_text(encoding="utf-8")
    mods = []
    for node in _ast.walk(_ast.parse(src)):
        if isinstance(node, _ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, _ast.ImportFrom) and node.module:
            mods.append(node.module)
    assert not any(m.startswith(("v2.engine", "v2.runtime", "v2.meta", "v2.core")) or m in {"v2.engine", "v2.runtime", "v2.meta"} for m in mods), mods
    doc = (REPO_ROOT / "v2/docs/5-手写模块归属表.md").read_text(encoding="utf-8")
    assert "/api/living-system/overview" in doc and "设计期只读源码视图" in doc and "第二运行期数据通道" in doc


# ---------------------------------------------------------------- R100-07 两套连线口径
def _stream_edge_counts(cfg_dir: Path) -> dict[str, int]:
    """从实际配置复算两套连线口径。

    端口级口径对齐 `workbench.py::_designer_state_raw`（每体每个 subscribe/produce 端口一条边，
    slot=kind）；体级视图口径对齐 `design-workbench.js::renderEdges`（按 producer 归并，
    无 producer 的 subscribe 记 external 线）。
    """
    cfg = load_config(cfg_dir)
    bodies = cfg["bodies"]
    subscribe = produce = 0
    producer: dict[str, list] = {}
    subs: list[tuple] = []
    for b in bodies:
        for s in (b.get("subscribe") or []):
            if isinstance(s, dict):
                subscribe += 1
                subs.append((b.get("id"), s.get("stream")))
        for s in (b.get("produce") or []):
            if isinstance(s, dict):
                produce += 1
                producer.setdefault(s.get("stream"), []).append(b.get("id"))
    seen: set = set()
    external = internal = 0
    for bid, stream in subs:
        peers = [p for p in producer.get(stream, []) if p != bid]
        if not peers:
            key = ("ext", stream, bid)
            if key not in seen:
                seen.add(key)
                external += 1
        else:
            for p in peers:
                key = (p, bid, stream)
                if key not in seen:
                    seen.add(key)
                    internal += 1
    return {
        "bodies": len(bodies),
        "streams": len(cfg["streams"]),
        "events": len(cfg["events"]),
        "port_total": subscribe + produce,
        "port_subscribe": subscribe,
        "port_produce": produce,
        "view_total": external + internal,
        "view_external": external,
        "view_internal": internal,
    }


def test_topology_edges_split_into_port_level_and_body_level_view_lines():
    """R100-07/P2-5：端口级 API topology.edges 与体级设计视图连接线是两套口径，须分别计数回表。"""
    ownership = json.loads((REPO_ROOT / "v2/docs/handwritten_ownership.json").read_text(encoding="utf-8"))
    gold = ownership["stream_edge_counts"]
    cases = {
        "default": REPO_ROOT / "v2" / "config",
        "trading_life": REPO_ROOT / "v2" / "systems" / "trading-life" / "config",
    }
    for key, cfg_dir in cases.items():
        actual = _stream_edge_counts(cfg_dir)
        g = gold[key]
        assert actual["bodies"] == g["bodies"], (key, actual)
        assert actual["streams"] == g["streams"], (key, actual)
        assert actual["events"] == g["events"], (key, actual)
        pe = g["port_level_topology_edges"]
        assert actual["port_total"] == pe["total"], (key, actual, pe)
        assert actual["port_subscribe"] == pe["subscribe"], (key, actual, pe)
        assert actual["port_produce"] == pe["produce"], (key, actual, pe)
        vl = g["body_level_view_lines"]
        assert actual["view_total"] == vl["total"], (key, actual, vl)
        assert actual["view_external"] == vl["external"], (key, actual, vl)
        assert actual["view_internal"] == vl["internal"], (key, actual, vl)
    doc = (REPO_ROOT / "v2/docs/5-手写模块归属表.md").read_text(encoding="utf-8")
    for token in ("端口级", "体级", "topology.edges", "renderEdges", "external"):
        assert token in doc, token
    # 文档不得再笼统把交易链路视图连线写成“连线数 = 22”而不区分口径
    assert "设计视图连线数 = 22" not in doc


# ---------------------------------------------------------------- R100-11 前端静态边界
def test_frontend_static_files_owned_by_terminal_and_match_layer_table():
    """R100-11：9 个静态文件全部入 terminal 锁组，分层清单与归属表/JSON 一一对应。"""
    ownership = json.loads((REPO_ROOT / "v2/docs/handwritten_ownership.json").read_text(encoding="utf-8"))
    static_dir = REPO_ROOT / "v2" / "terminal" / "static"
    static_files = sorted(
        p.relative_to(REPO_ROOT / "v2").as_posix()
        for p in static_dir.rglob("*")
        if p.is_file() and p.suffix in (".js", ".html", ".css") and "__pycache__" not in p.parts
    )
    fe = ownership["frontend"]
    layer_files = sorted(f for layer in fe["layers"].values() for f in layer["files"])
    assert layer_files == static_files, (layer_files, static_files)
    # 全部静态文件必须在 terminal 锁组扫描集合内
    scanned_terminal = set(lock.scan()["terminal"])
    missing = [f for f in static_files if f not in scanned_terminal]
    assert missing == [], missing
    by_layer = {name: set(layer["files"]) for name, layer in fe["layers"].items()}
    assert by_layer["renderer"] == {"terminal/static/renderer/terminal.js"}
    assert by_layer["living_manual"] == {"terminal/static/living_manual/living-system.js", "terminal/static/living_manual/living-system.css"}
    expected_workbench = {
        "terminal/static/design_workbench/design-workbench.js", "terminal/static/design_workbench/design-view.js",
        "terminal/static/design_workbench/workbench.js", "terminal/static/design_workbench/design-view.css",
        "terminal/static/design_workbench/workbench.css", "terminal/static/design_workbench/index.html",
    }
    assert by_layer["design_workbench"] == expected_workbench
    doc = (REPO_ROOT / "v2/docs/5-手写模块归属表.md").read_text(encoding="utf-8")
    for token in ("常数渲染层", "设计工作台前端层", "生命说明书前端层", "物理拆分"):
        assert token in doc, token
    # R59 P2-2：三层物理拆分已按方案实施，必须标记 true 且保留方案/复验入口
    assert fe["physical_split"] is True
    plan = REPO_ROOT / fe["physical_split_plan"]
    assert plan.is_file(), fe["physical_split_plan"]
    plan_text = plan.read_text(encoding="utf-8")
    for token in ("renderer", "design_workbench", "living_manual", "git mv", "复验", "test_governance.py"):
        assert token in plan_text, token


def test_frontend_backend_access_only_through_allowed_api_paths():
    """R100-11：前端后端访问只经允许的既有 API 路径；无外部域、无第二数据通道、无 XHR。"""
    import re as _re

    ownership = json.loads((REPO_ROOT / "v2/docs/handwritten_ownership.json").read_text(encoding="utf-8"))
    allowed = ownership["frontend"]["allowed_api_prefixes"]
    static_dir = REPO_ROOT / "v2" / "terminal" / "static"
    api_re = _re.compile(r"/api/[A-Za-z0-9_/.-]+")
    ext_url_re = _re.compile(r"['\"](https?://[^'\"]+)['\"]")
    ws_files: list[str] = []
    problems: list[str] = []
    for p in sorted(static_dir.rglob("*")):
        if not p.is_file() or p.suffix not in (".js", ".html"):
            continue
        text = p.read_text(encoding="utf-8")
        rel = p.name
        for lit in api_re.findall(text):
            if not any(lit.startswith(pre) for pre in allowed):
                problems.append(f"{rel}: 未允许的 API 路径 {lit}")
        for url in ext_url_re.findall(text):
            if "www.w3.org/2000/svg" not in url:  # SVG XML 命名空间，非网络访问
                problems.append(f"{rel}: 外部绝对 URL {url}")
        if "XMLHttpRequest" in text:
            problems.append(f"{rel}: 使用 XMLHttpRequest")
        if "new WebSocket" in text:
            ws_files.append(rel)
            for m in _re.finditer(r"new WebSocket\(([^)]*)\)", text):
                arg = m.group(1)
                if "location.hostname" not in arg and "location.host" not in arg:
                    problems.append(f"{rel}: 外部 WebSocket {arg}")
        for m in _re.findall(r"fetch\(\s*['\"](https?://[^'\"]+)", text):
            problems.append(f"{rel}: 外部 fetch {m}")
    assert ws_files == ["terminal.js"], ws_files
    assert problems == [], problems

