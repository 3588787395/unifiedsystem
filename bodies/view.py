"""界面统一体：动态图/画板的视图状态即引擎状态（系统只有引擎与统一体，界面不例外）。

本统一体把「视图模型」作为引擎持有的 state——画板布局 cards（每卡 x/y/folded/col）、
动态图视图态 deck（mode/focus/zoom）、修订号 rev 与操作数 ops；一切界面操作以事件
入账，不再另建机制。订阅命令流上三类命令（其余 kind 忽略：状态不动、不计修订）：
  view.layout  画板落点——payload.cards 批量或事件 subject 单卡，字段限 x/y/folded/col；
  view.deck    动态图视图态——mode/focus/zoom；
  view.reset   回种子布局（编译期 params.layout 深拷贝入 state，DSL 即种子、运行态演进在引擎）。
每应用一批命令 rev+1、ops 按事件数累加；有产出流时发 view.changed {rev, ops, cards}
——界面变更与业务事件同构，任何统一体可订阅界面；无产出流时只记账不发。

视图角色模式（doc A §7.1-§7.3；任务 8/P8-H24 三视图体）：view_role 实例参数取
"dashboard"/"log"/"dynamic_graph" 之一（缺省空串＝画板命令模式，行为逐字节不变）。
角色模式消费订阅流上的真实事件入账，按角色落状态、按角色产事件：
  dashboard     指标看板——state 记指标快照（metric_snapshot：kind|subject 键入账，
                超上限按插入序淘汰最旧）与布局配置（layout_config：params.layout 种子）；
                产 RenderSnapshotEvent（payload 含指标快照与布局配置投影）；
  log           审计日志——state 记日志缓冲（log_buffer：每事件一行 ts/kind/subject/
                event）与轮转策略（rotation：params.rotation 上限，默认 200）；
                产 LogRecordEvent（payload 含本批新增记录）；
  dynamic_graph 行情动态图——state 记图形布局（graph_layout）、粒子位置
                （particle_positions：subject 键入账）、动画状态（animation_state：
                frames 随真实事件递增——不随机动画，消费真实事件）；
                产 RenderSnapshotEvent（payload 含布局/粒子/动画投影）。
无事件输入时状态原对象返回：不动、不复制、不产出（doc A:271「动态图不随机动画。
它消费真实事件，纯视觉状态不影响回测。」对三角色一致成立）。有产出流时每批产
一枚角色事件；无产出流（M8=off 编译期把 ViewBody.change_stream 置空并从产出摘除）
时只记账不发。产出 kind 为体层字面（RenderSnapshotEvent/LogRecordEvent），引擎零涉。
"""

from __future__ import annotations

import copy

from engine.body import Body
from engine.envelope import new_event

_LAYOUT_FIELDS = ("x", "y", "folded", "col")
_DECK_FIELDS = ("mode", "focus", "zoom")

# 视图角色 → 产出事件 kind（体层字面，任务 10 落 RenderSnapshot/外露口径）。
VIEW_ROLE_KINDS = {
    "dashboard": "RenderSnapshotEvent",
    "log": "LogRecordEvent",
    "dynamic_graph": "RenderSnapshotEvent",
}
_VIEW_ROLE_LABELS = {
    "dashboard": "指标看板",
    "log": "审计日志",
    "dynamic_graph": "行情动态图",
}
# 快照入账上限：超上限按插入序淘汰最旧（防无界增长；键集以 kind|subject 组合）。
_SNAPSHOT_HIGH = 1024
_SNAPSHOT_KEEP = 512
# 引擎级 Mtr（payload.source=="engine"，engine/core.py _publish_metrics）入账白
# 名单：看板展示指标（时钟/迭代/背压/水位/定时器/事件计数）。运行时自省字段
# ——fn_ms＝实测耗时、digest/store_bytes/snapshot_bytes＝随耗时漂移的摘要/字节
# 数、stream_pushed＝总线累计推送计数（恢复不重建）——天然漂移或运行时计数，
# 入账将破坏恢复重放逐字节一致（tests/test_m6 RestoreReplayTests），白名单口径
# 使未来新增自省字段永不入账。体级/业务指标 payload 不在白名单过滤范围。
# 水位行保留白名单（bus.watermarks() 行 / XProcBus TransportStream 行）：
# 只保留流契约与帧末确定值——累计/传输统计（pushed、dropped、watermark、
# received、relayed 等）不入账，总线实现新增统计字段也不破坏快照一致性。
_WATERMARK_KEEP_KEYS = frozenset(
    {
        "stream",
        "buffer",
        "capacity",
        "depth",
        "order",
        "semantics",
        "backpressure",
    }
)

_ENGINE_METRIC_KEYS = frozenset(
    {
        "source",
        "iteration",
        "graph_version",
        "now",
        "backpressure",
        "watermarks",
        "timer_entries",
        "events_in",
        "deliveries",
        "timer_fired",
    }
)


def _bounded(snapshot):
    """快照入账后防无界：超过高位线时保留最新插入的低位线键数。"""
    if len(snapshot) > _SNAPSHOT_HIGH:
        return dict(list(snapshot.items())[-_SNAPSHOT_KEEP:])
    return snapshot


def _seed_cards(layout):
    """校验并复制种子布局：{卡片id: {x/y/folded/col 子集}}，非法即报错。"""
    if layout is None:
        return {}
    if not isinstance(layout, dict):
        raise ValueError("layout 必须是 {卡片id: {x/y/folded/col}} 字典: %r" % (layout,))
    cards = {}
    for card_id, pos in layout.items():
        if not isinstance(pos, dict):
            raise ValueError("layout[%r] 必须是 {x/y/folded/col} 字典: %r" % (card_id, pos))
        cards[str(card_id)] = {field: pos[field] for field in _LAYOUT_FIELDS if field in pos}
    return cards


class ViewBody(Body):
    """界面统一体：命令事件入账为视图状态，产出 view.changed 可被任意统一体订阅。"""

    def __init__(self, body_id, command_stream="", change_stream="",
                 layout=None, label="", view_role="", rotation=200):
        self.command_stream = str(command_stream)
        self.change_stream = str(change_stream)
        self.view_role = str(view_role or "")
        if self.view_role and self.view_role not in VIEW_ROLE_KINDS:
            raise ValueError("未知视图角色 view_role: %r" % (self.view_role,))
        self.rotation = max(1, int(rotation or 200))
        if self.view_role:
            # 角色模式：布局配置/图形布局种子为任意 JSON 字典，不做画板式校验。
            self.seed_cards = {}
            self.seed_layout = copy.deepcopy(layout) if layout is not None else None
        else:
            self.seed_cards = _seed_cards(layout)
            self.seed_layout = None
        super().__init__(
            id=str(body_id),
            subscribe=[self.command_stream] if self.command_stream else [],
            produce=[self.change_stream] if self.change_stream else [],
            state=self._initial_state(),
            fn=self._view,
            label=str(label or _VIEW_ROLE_LABELS.get(self.view_role, "界面视图")),
        )
        self.out_kinds = (
            [VIEW_ROLE_KINDS[self.view_role]]
            if self.view_role
            else ["view.changed"]
        )

    def _initial_state(self):
        if self.view_role == "dashboard":
            return {
                "revisions": 0,
                "ops": 0,
                "metric_snapshot": {},
                "layout_config": copy.deepcopy(self.seed_layout) or {},
            }
        if self.view_role == "log":
            return {
                "revisions": 0,
                "ops": 0,
                "log_buffer": [],
                "rotation": self.rotation,
            }
        if self.view_role == "dynamic_graph":
            return {
                "revisions": 0,
                "ops": 0,
                "graph_layout": copy.deepcopy(self.seed_layout) or {},
                "particle_positions": {},
                "animation_state": {"frames": 0, "last_kind": "", "last_ts": 0.0},
            }
        return {
            "revisions": 0,
            "ops": 0,
            "cards": copy.deepcopy(self.seed_cards),
            "deck": {"mode": "columns", "focus": "", "zoom": 1.0},
        }

    def _view(self, state, events):
        """收：命令流事件；算：三类 view 命令入账（未知 kind 忽略）；发：view.changed。"""
        if self.view_role:
            return self._role_view(state, events)
        cards = copy.deepcopy(state.get("cards") or {})
        deck = copy.deepcopy(state.get("deck") or {})
        revisions = int(state.get("revisions") or 0)
        ops = int(state.get("ops") or 0)
        applied = 0
        last_ts = 0.0
        for event in events:
            kind = str(getattr(event, "kind", "") or "")
            payload = getattr(event, "payload", None)
            payload = payload if isinstance(payload, dict) else {}
            if kind == "view.layout":
                patch = payload.get("cards")
                if isinstance(patch, dict):
                    for card_id, pos in patch.items():
                        if isinstance(pos, dict):
                            entry = cards.setdefault(str(card_id), {})
                            for field in _LAYOUT_FIELDS:
                                if field in pos:
                                    entry[field] = pos[field]
                else:
                    entry = cards.setdefault(str(getattr(event, "subject", "") or ""), {})
                    for field in _LAYOUT_FIELDS:
                        if field in payload:
                            entry[field] = payload[field]
            elif kind == "view.deck":
                for field in _DECK_FIELDS:
                    if field in payload:
                        deck[field] = payload[field]
            elif kind == "view.reset":
                cards = copy.deepcopy(self.seed_cards)
                deck = {"mode": "columns", "focus": "", "zoom": 1.0}
            else:
                continue
            applied += 1
            last_ts = float(getattr(event, "ts", 0.0) or 0.0)
        if not applied:
            return state, []
        new_state = {
            "revisions": revisions + 1,
            "ops": ops + applied,
            "cards": cards,
            "deck": deck,
        }
        out = []
        if self.change_stream:
            out.append(new_event(
                "Evt",
                "view.changed",
                str(self.id),
                {
                    "revisions": new_state["revisions"],
                    "ops": new_state["ops"],
                    "card_count": len(cards),
                },
                {"source": "view"},
                ts=last_ts,
            ))
        return new_state, out

    def _role_view(self, state, events):
        """视图角色模式（doc A §7.1-§7.3）：消费真实事件入账，产角色渲染/日志事件。

        无事件输入时状态原对象返回：不动、不复制、不产出——不随机动画，消费真实
        事件（doc A:271，三角色一致成立）。有产出流时每批产一枚角色事件；无产出流
        （M8=off 编译期置空 change_stream）时只记账不发。产出 kind 为体层字面
        （RenderSnapshotEvent/LogRecordEvent），引擎零涉。
        """
        if not events:
            return state, []
        role = self.view_role
        revisions = int(state.get("revisions") or 0)
        ops = int(state.get("ops") or 0)
        last_ts = 0.0
        if role == "dashboard":
            # 指标快照按 kind|subject 键入账（覆盖式更新），超上限按插入序淘汰最旧；
            # 引擎级 Mtr 走 _ENGINE_METRIC_KEYS 白名单投影——运行时自省字段
            # （实测耗时/随耗时漂移的摘要字节数/总线累计计数，恢复不重建）不入
            # 账，只存确定指标值——保证快照可恢复重放逐字节一致。
            metrics = copy.deepcopy(state.get("metric_snapshot") or {})
            layout = copy.deepcopy(state.get("layout_config") or {})
            for event in events:
                payload = getattr(event, "payload", None)
                if not isinstance(payload, dict) or payload.get("source") != "engine":
                    # 只入账引擎级 Mtr（doc A §7.1 MetricEvent 的引擎级快照面）；
                    # 体级 Mtr 的 stats 是业务体状态投影，含恢复边界瞬态
                    # （如数据源 bars 随 timer 相位补推），不入账——保证快照
                    # 可恢复重放逐字节一致（tests/test_m6 RestoreReplayTests）。
                    last_ts = max(
                        last_ts, float(getattr(event, "ts", 0.0) or 0.0)
                    )
                    continue
                key = "%s|%s" % (
                    str(getattr(event, "kind", "") or ""),
                    str(getattr(event, "subject", "") or ""),
                )
                payload = {
                    name: value
                    for name, value in payload.items()
                    if name in _ENGINE_METRIC_KEYS
                }
                marks = payload.get("watermarks")
                if isinstance(marks, list):
                    # 水位行走保留白名单（见 _WATERMARK_KEEP_KEYS）：帧末确定值
                    # 与流契约；累计/传输统计剔除（恢复不重建、总线实现差异）。
                    payload["watermarks"] = [
                        {
                            name: value
                            for name, value in row.items()
                            if name in _WATERMARK_KEEP_KEYS
                        }
                        if isinstance(row, dict)
                        else row
                        for row in marks
                    ]
                metrics[key] = payload
                last_ts = max(last_ts, float(getattr(event, "ts", 0.0) or 0.0))
            metrics = _bounded(metrics)
            core = {"metric_snapshot": metrics, "layout_config": layout}
            out_extra = {"metric_snapshot": metrics, "layout_config": layout}
        elif role == "log":
            # 日志缓冲：每事件一行（ts/kind/subject/event），rotation 上限轮转。
            buffer = list(state.get("log_buffer") or [])
            maxlen = max(1, int(state.get("rotation") or self.rotation))
            fresh = []
            for event in events:
                ts = float(getattr(event, "ts", 0.0) or 0.0)
                kind = str(getattr(event, "kind", "") or "")
                subject = str(getattr(event, "subject", "") or "")
                row = {
                    "ts": ts,
                    "kind": kind,
                    "subject": subject,
                    "event": getattr(event, "payload", None),
                }
                buffer.append(row)
                fresh.append(row)
                last_ts = max(last_ts, ts)
            buffer = buffer[-maxlen:]
            core = {"log_buffer": buffer, "rotation": maxlen}
            out_extra = {"records": fresh, "buffer_size": len(buffer)}
        else:
            # 行情动态图：粒子位置按 subject 键入账，动画状态随真实事件更新
            # （frames＝修订数，见下方内容修订计数；一修订渲染一帧，
            # doc A:271 不随机动画）。
            layout = copy.deepcopy(state.get("graph_layout") or {})
            particles = copy.deepcopy(state.get("particle_positions") or {})
            animation = dict(state.get("animation_state") or {})
            for event in events:
                kind = str(getattr(event, "kind", "") or "")
                subject = str(getattr(event, "subject", "") or "")
                ts = float(getattr(event, "ts", 0.0) or 0.0)
                if subject:
                    particles[subject] = {
                        "kind": kind,
                        "ts": ts,
                        "event": getattr(event, "payload", None),
                    }
                animation["last_kind"] = kind
                animation["last_ts"] = max(
                    float(animation.get("last_ts") or 0.0), ts
                )
                last_ts = max(last_ts, ts)
            particles = _bounded(particles)
            core = {
                "graph_layout": layout,
                "particle_positions": particles,
                "animation_state": animation,
            }
            out_extra = dict(core)
        # 内容修订计数：实质内容（剔除 revisions/ops）变化才计修订——与总线
        # 残留事件的调用/重放次数解耦（总线不参与恢复，恢复重放逐字节一致的
        # 前提，tests/test_m6 RestoreReplayTests）。重复事件（残留重放）幂等：
        # 同内容不计修订。动画帧数＝修订数。
        prev_core = {k: v for k, v in state.items() if k not in ("revisions", "ops")}
        if core != prev_core:
            revisions += 1
            ops += len(events)
        if role == "dynamic_graph":
            animation["frames"] = revisions
        new_state = {"revisions": revisions, "ops": ops}
        new_state.update(core)
        out_payload = {"revisions": revisions, "ops": ops}
        out_payload.update(out_extra)
        out = []
        if self.change_stream:
            out.append(new_event(
                "Evt",
                VIEW_ROLE_KINDS[role],
                str(self.id),
                out_payload,
                {"source": "view", "view_role": role},
                ts=last_ts,
            ))
        return new_state, out
