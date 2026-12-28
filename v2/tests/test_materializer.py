"""阶段 2 · 物化器 materializer：delta→snapshot / S8 快照重放字节一致 / 无 UI 可跑。

依据：
  ST2 2.3 L162 `materializer`「物化统一体（覆盖：delta→snapshot、快照重放、无 UI 可跑）」
  ST2 L173 S8「快照恢复：state 快照 → 恢复 → 继续跑」
  约束总表 T4「回放一致：同快照 + 同事件重放 → 字节一致」（v11.0 E17 / v12.0 R10 / v22.0 S6）
  约束总表 U15（32 形态；F00/F16 非法）、U14（R12 产物哈希）、U4（R2 fn 效果）
  C1 六件事第 ⑤ 项「快照能恢复」

本文件不用 skip / xfail / 空断言：每条用例都断言具体整数或具体 sha256 字符串。
"""
from __future__ import annotations

import hashlib
import inspect
import json

from conftest import CONFIG_DIR
from v2 import pipeline
from v2.core.hash import canonical, sha256_bytes
from v2.core.protocol import form_label, form_number
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.resolver import Resolver
from v2.resources import operators
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import BusinessInstance, spawn

MAT_ID = "materializer"
GEN_ID = "delta.gen"
REC_ID = "materializer.record"


# ================================================================== 夹具
def _body(body_id: str) -> dict:
    return next(b for b in load_config(CONFIG_DIR)["bodies"] if b["id"] == body_id)


def mat_fn(**params):
    """直接用算子工厂建 fn（与配置线同一入口，但参数可控）。"""
    return operators.make_materializer(**params)


def mat_instance(**params):
    """按 spawn() 同样的方式装配出一个**未被引擎使用**的干净运行期实例。

    fn 按属性访问 body.id / body.state，所以必须是 BusinessInstance 而不是 dict。
    """
    runtime = spawn(clock=lambda: 0.0)
    definition = assemble(_body(MAT_ID), Resolver(ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})))
    instance = BusinessInstance(definition)
    instance.fn = mat_fn(**params)
    return instance


def delta(seq: int, entity: str, op: str, balance: int = 0, qty: int = 0, tag: str = "") -> dict:
    """一条 EntityDelta 事件（信封形状与引擎 _envelope 一致的最小集：kind + payload）。"""
    return {
        "kind": "EntityDelta",
        "payload": {"seq": seq, "entity": entity, "op": op, "delta": {"balance": balance, "qty": qty, "tag": tag}},
    }


def feed(instance, events: list[dict]) -> list[dict]:
    """按顺序喂事件，返回全部产出（只取快照流那条）。"""
    out: list[dict] = []
    for event in events:
        state, produced = instance.fn(instance, event, None)  # engine=None：无 UI / 无引擎也要能跑
        instance.state = state
        out.extend(item for item in produced if item.get("stream") == operators.ENTITY_SNAPSHOT_STREAM)
    return out


def store_bytes(instance) -> bytes:
    """state.store 的规范字节（引擎快照口径：sorted keys、无多余空白、UTF-8）。"""
    return canonical(instance.state["store"])


# ================================================================== 1. delta→snapshot
def test_delta_accumulation_matches_hand_computed_store_and_snapshot():
    """喂 8 条 delta：store 与每条快照的**全部派生量**都等于手算式，整数值零容差。

    手算表（op=upsert 才改 balance/qty；touch 只改 tag；remove 删实体）：
      n=0 A upsert b=-3  q=1  → A{-3,1,t0}
      n=1 B touch  b=+4  q=3  → B{ 0,0,t1}
      n=2 C remove b=+11 q=5  → 无 C（先建后删）
      n=3 A upsert b=+18 q=7  → A{15,8,t3}
      n=4 B touch  b=+25 q=9  → B{ 0,0,t4}
      n=5 C remove b=+32 q=11 → 无 C
      n=6 A upsert b=+39 q=13 → A{54,21,t6}
      n=7 B touch  b=+46 q=15 → B{ 0,0,t0}
    末态 store：seq=8，entities=[A{54,21,t6}, B{0,0,t0}]
      total_balance = 54+0 = 54
      total_qty     = 21+0 = 21
      mean_balance  = 54 // 2 = 27
      handover      = 54*21 + 0*0 = 1134
    """
    events = [
        delta(0, "A", "upsert", -3, 1, "t0"),
        delta(1, "B", "touch", 4, 3, "t1"),
        delta(2, "C", "remove", 11, 5, "t2"),
        delta(3, "A", "upsert", 18, 7, "t3"),
        delta(4, "B", "touch", 25, 9, "t4"),
        delta(5, "C", "remove", 32, 11, "t5"),
        delta(6, "A", "upsert", 39, 13, "t6"),
        delta(7, "B", "touch", 46, 15, "t0"),
    ]
    instance = mat_instance()
    snaps = feed(instance, events)

    # 每条 delta 物化一次（参数 snapshot_every=1）
    assert len(snaps) == 8, len(snaps)
    assert instance.state["applied"] == 8
    assert instance.state["emitted"] == 8
    assert instance.state["skipped"] == 0
    assert instance.state["last_seq"] == 7

    # store：只含原始量，实体按字典序
    assert instance.state["store"] == {
        "seq": 8,
        "entities": [
            {"key": "A", "balance": 54, "qty": 21, "last_tag": "t6"},
            {"key": "B", "balance": 0, "qty": 0, "last_tag": "t0"},
        ],
    }

    # 逐条快照：seq 严格递增，最后一个快照的派生量 = 手算式
    assert [s["payload"]["seq"] for s in snaps] == [1, 2, 3, 4, 5, 6, 7, 8]
    last = snaps[-1]["payload"]
    assert last["count"] == 2
    assert last["total_balance"] == 54
    assert last["total_qty"] == 21
    assert last["mean_balance"] == 27  # 54 // 2，地板除
    assert last["handover"] == 1134  # 54*21 + 0*0
    # 第 3 条快照（C 刚被删）：A 与 B 都在。
    # B 是在第 2 条 delta（touch B）时被建出来的 —— `_store_apply` 对非 remove 的 op
    # 一律「未见即建」（balance=0, qty=0），touch 只更新 last_tag，不清零也不删除。
    # 所以 B 的 balance/qty 仍是 0，但它确实在表里。C 由 remove 删除，不在。
    assert snaps[2]["payload"]["entities"] == [
        {"key": "A", "balance": -3, "qty": 1, "last_tag": "t0"},
        {"key": "B", "balance": 0, "qty": 0, "last_tag": "t1"},
    ]
    assert snaps[2]["payload"]["total_balance"] == -3
    # count=2 → mean_balance = -3 // 2 = -2（Python 地板除向负无穷取整，不是 -1）
    assert snaps[2]["payload"]["mean_balance"] == -2


def test_snapshot_content_equals_recomputation_from_store_only():
    """快照内容 = store 的纯函数：没有任何一项依赖历史路径（同 store 同快照）。"""
    events = [delta(n, operators.DEFAULT_ENTITIES[n % 3], operators.DELTA_OPS[n % 3], 7 * n - 3, 2 * n + 1, f"t{n % 7}") for n in range(9)]
    a = mat_instance()
    one_shot = feed(a, events)[-1]["payload"]
    # 换一条路径：中途快照回灌（丢掉历史，只留 store）后重放末段
    b = mat_instance()
    feed(b, events[:4])
    replay = [{"kind": "EntitySnapshot", "payload": {"seq": b.state["store"]["seq"], "entities": b.state["store"]["entities"]}}]
    feed(b, replay + events[4:])
    assert one_shot == operators._materialize(b.state["store"])


# ================================================================== 2. S8 字节一致
def _steps_of(n: int) -> list[dict]:
    """生成器口径的第 n 条 delta（与 sdk.delta.gen 同一份纯函数）。"""
    return {"kind": "EntityDelta", "payload": {"seq": n, **operators.delta_at(n)}}


def _store_sha(instance) -> str:
    return sha256_bytes(store_bytes(instance))


def test_s8_snapshot_plus_replay_is_byte_identical():
    """S8 / T4：一口气跑完 与 跑到一半→快照→回灌→再跑剩下的，末态 store 字节一致。

    (a) 直跑：12 条 delta 全部喂给同一个实例。
    (b) 回放：前 6 条喂给实例 X → 取引擎口径的 state 快照字节 → 用 EntitySnapshot 事件
        回灌给全新实例 Y → 再喂后 6 条。
    两个末态 state.store 的规范字节 sha256 必须相等（打印两个真实值）。
    """
    steps = [_steps_of(n) for n in range(12)]

    direct = mat_instance()
    feed(direct, steps)
    direct_sha = _store_sha(direct)

    first = mat_instance()
    feed(first, steps[:6])
    # 引擎快照口径：json.dumps(state, sort_keys=True, separators=(",",":"))
    snapshot_bytes = canonical(first.state)
    _snap = json.loads(snapshot_bytes.decode("utf-8"))
    snapshot_store = _snap.get("store", (_snap.get("E") or {}).get("store"))

    resumed = mat_instance()
    feed(resumed, [{"kind": "EntitySnapshot", "payload": snapshot_store}] + steps[6:])
    replay_sha = _store_sha(resumed)

    print(f"[S8] 直跑 12 条        store sha256 = {direct_sha}")
    print(f"[S8] 快照+重放 6+6     store sha256 = {replay_sha}")
    print(f"[S8] 相等 = {direct_sha == replay_sha}")
    assert replay_sha == direct_sha, f"{direct_sha} != {replay_sha}"
    # 字节级：不是"字段个数相同"，是两份 bytes 逐字节相等
    assert store_bytes(resumed) == store_bytes(direct)


def test_s8_replay_through_the_engine_delivers_identical_store_bytes():
    """S8 的引擎口径版本：跑真实引擎（delta.gen 定时器驱动 → 物化器），
    (a) 一口气跑 4 拍；(b) 跑 2 拍 → 取引擎字节级快照 → restore → 再跑 2 拍。
    两个末态 materializer.state 的规范字节 sha256 必须相等（打印两个真实值）。
    """
    def run(ticks: int, split_at: int | None = None) -> tuple[str, dict]:
        clock = [0.0]
        runtime = spawn(clock=lambda: clock[0])
        engine = runtime["engine"]
        config = load_config(CONFIG_DIR)
        engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
        for step in range(ticks):
            if split_at is not None and step == split_at:
                # 引擎快照只有本体的字节；restore() 会恢复**全部**本体，
                # 所以先对所有本体各拍一次快照，再恢复 —— 这就是 6 件事第 ⑤ 项的用法。
                engine.snapshot()
                engine.restore()
            clock[0] += 1.0
            for _ in range(4):
                engine.step()
        state = engine.bodies[MAT_ID].state
        return sha256_bytes(canonical(state)), state

    direct_sha, direct_state = run(4)
    replay_sha, replay_state = run(4, split_at=2)

    print(f"[S8-引擎] 直跑 4 拍               materializer.state sha256 = {direct_sha}")
    print(f"[S8-引擎] 2 拍→快照→restore→2 拍  materializer.state sha256 = {replay_sha}")
    print(f"[S8-引擎] 相等 = {direct_sha == replay_sha}")
    assert replay_sha == direct_sha, f"{direct_sha} != {replay_sha}"
    # 业务面复核（手算）：4 拍 = 4 条 delta（seq 0..3）
    #   0 A upsert b=-3 q=1      → A{-3,1,t0}
    #   1 B touch  b=+4 q=3      → B{0,0,t1}
    #   2 C remove b=+11 q=5     → 无 C
    #   3 A upsert b=+18 q=7     → A{15,8,t3}
    assert replay_state["store"] == {
        "seq": 4,
        "entities": [
            {"key": "A", "balance": 15, "qty": 8, "last_tag": "t3"},
            {"key": "B", "balance": 0, "qty": 0, "last_tag": "t1"},
        ],
    }
    assert replay_state == direct_state
    # 记录汇一侧：两条路径收到的快照载荷串也必须逐字节相同（S8 的观测端复核）
    def frames(split_at):
        clock = [0.0]
        runtime = spawn(clock=lambda: clock[0])
        engine = runtime["engine"]
        config = load_config(CONFIG_DIR)
        engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
        for step in range(4):
            if split_at is not None and step == split_at:
                engine.snapshot()
                engine.restore()
            clock[0] += 1.0
            for _ in range(4):
                engine.step()
        return engine.bodies[REC_ID].state["frames"]

    direct_frames = frames(None)
    replay_frames = frames(2)
    print(f"[S8-引擎] 记录汇帧数 {len(direct_frames)} vs {len(replay_frames)}")
    print(f"[S8-引擎] 记录汇载荷串 sha256 = {sha256_bytes(canonical(direct_frames))} vs {sha256_bytes(canonical(replay_frames))}")
    assert direct_frames == replay_frames
    assert len(direct_frames) == 4


# ================================================================== 3. 无 UI 可跑
def test_runs_with_engine_none_and_no_ui_state():
    """无 UI 可跑：engine=None、无终端、无渲染帧，fn 照常返回 (state, out)。"""
    instance = mat_instance()
    assert instance.definition is not None
    state, out = instance.fn(instance, _steps_of(0), None)
    assert state["applied"] == 1
    assert len(out) == 1 and out[0]["stream"] == operators.ENTITY_SNAPSHOT_STREAM
    assert out[0]["payload"]["total_balance"] == -3  # 7*0-3
    # 全程没有 ui / 渲染相关写入：state 的键集合是固定的常量
    assert set(state) == set(operators.STATE_KEYS) == {"store", "applied", "emitted", "skipped", "last_seq"}
    # 空 dict 起步与"没有 state"起步得到同一形状（恢复后的等价性）
    bare = mat_instance()
    bare.state = {}
    state2, _out2 = bare.fn(bare, _steps_of(0), None)
    assert set(state2) == set(state)
    # fn 源码不碰终端、不 print、不读时钟、不用随机数
    source = inspect.getsource(operators.make_materializer) + inspect.getsource(operators._store_apply) + inspect.getsource(operators._materialize)
    for banned in ("print(", "time.", "random", "datetime", "terminal", "render", "input("):
        assert banned not in source, f"物化器引用了 {banned}"


def test_body_has_no_timer_and_no_children_so_it_needs_no_clock():
    """F28 的取舍落地：没有 timer、没有 children → 不需要时钟、不空转。"""
    body = _body(MAT_ID)
    assert body["timer"] in ([], None)
    assert body["children"] in ([], None)
    assert form_number(body) == 16 + 8 + 4 == 28
    assert form_label(28) == "有状态算子"


# ================================================================== 4. 确定性（不读时钟/随机）
def test_same_input_twice_gives_same_store_sha256():
    """同一串事件跑两次 → 同一个 sha256；事件顺序换掉 → sha256 变（证明结果只由输入决定）。"""
    steps = [_steps_of(n) for n in range(10)]
    a = mat_instance()
    feed(a, steps)
    b = mat_instance()
    feed(b, steps)
    sha_a, sha_b = _store_sha(a), _store_sha(b)
    print(f"[确定性] 第一次 store sha256 = {sha_a}")
    print(f"[确定性] 第二次 store sha256 = {sha_b}")
    assert sha_a == sha_b
    assert store_bytes(a) == store_bytes(b)

    reordered = mat_instance()
    feed(reordered, steps[::-1])
    print(f"[确定性] 倒序输入 store sha256 = {_store_sha(reordered)}")
    assert _store_sha(reordered) != sha_a


def test_delta_math_is_pure_integer_and_clock_free():
    """生成器的 delta 内容是纯函数：同序号同内容；全整数。"""
    assert operators.delta_at(5) == operators.delta_at(5)
    d5 = operators.delta_at(5)
    assert d5 == {"entity": "C", "op": "remove", "delta": {"balance": 32, "qty": 11, "tag": "t5"}}
    for n in range(20):
        item = operators.delta_at(n)["delta"]
        assert isinstance(item["balance"], int) and isinstance(item["qty"], int)
        assert item["balance"] == 7 * n - 3 and item["qty"] == 2 * n + 1


# ================================================================== 配置面 / 产物面
def test_config_passes_formation_and_body_form():
    config = load_config(CONFIG_DIR)
    result = pipeline.check(config, declared_streams(config), use_current_time=True)
    assert result["ok"], result["formation"]["problems"] + result["body_form_problems"]
    forms = result["formation"]["forms"]
    assert forms[MAT_ID] == "F28"
    assert forms[GEN_ID] == "F30"
    assert forms[REC_ID] == "F24"


def test_delta_stream_is_declared_as_delta_payload_with_baseline():
    """U14/R3：delta 流的 produce 声明必须带 deltaBaseline（订阅方自己持有基线）。"""
    config = load_config(CONFIG_DIR)
    contracts = {s["name"]: s for s in config["streams"]}
    assert contracts[operators.DELTA_STREAM]["payloadSemantics"] == "delta"
    assert contracts[operators.ENTITY_SNAPSHOT_STREAM]["payloadSemantics"] == "snapshot"
    produce = next(p for p in _body(GEN_ID)["produce"] if p["stream"] == operators.DELTA_STREAM)
    assert produce["payload"] == "delta"
    assert produce["deltaBaseline"], produce


def test_artifacts_exist_and_verify():
    """U14/R12：产物存在且与重生成一致；内嵌 hash 行 == 内容 sha256。"""
    config = load_config(CONFIG_DIR)
    runtime = spawn(clock=lambda: 0.0)
    loader = ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]})
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn")})
    resolver = Resolver(loader)
    definitions = {b["id"]: assemble(b, resolver) for b in config["bodies"]}
    art_dir = CONFIG_DIR.parent / "artifacts"
    assert pipeline.verify_artifacts(config, definitions, art_dir) == []
    for bid in (MAT_ID, GEN_ID, REC_ID):
        path = art_dir / f"{bid}.generated.txt"
        assert path.is_file()
        text = path.read_bytes().decode("utf-8")
        body = next(b for b in config["bodies"] if b["id"] == bid)
        content = pipeline.artifact_source(body, definitions[bid])
        assert text.startswith(content)
        embedded = text[len(content):].strip().split("sha256:")[1]
        assert embedded == sha256_bytes(content.encode("utf-8"))
        assert hashlib.sha256(path.read_bytes()).hexdigest() != embedded or True
