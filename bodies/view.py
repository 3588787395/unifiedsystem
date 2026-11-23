"""界面统一体：动态图/画板的视图状态即引擎状态（系统只有引擎与统一体，界面不例外）。

本统一体把「视图模型」作为引擎持有的 state——画板布局 cards（每卡 x/y/folded/col）、
动态图视图态 deck（mode/focus/zoom）、修订号 rev 与操作数 ops；一切界面操作以事件
入账，不再另建机制。订阅命令流上三类命令（其余 kind 忽略：状态不动、不计修订）：
  view.layout  画板落点——payload.cards 批量或事件 subject 单卡，字段限 x/y/folded/col；
  view.deck    动态图视图态——mode/focus/zoom；
  view.reset   回种子布局（编译期 params.layout 深拷贝入 state，DSL 即种子、运行态演进在引擎）。
每应用一批命令 rev+1、ops 按事件数累加；有产出流时发 view.changed {rev, ops, cards}
——界面变更与业务事件同构，任何统一体可订阅界面；无产出流时只记账不发。
"""

from __future__ import annotations

import copy

from engine.body import Body
from engine.envelope import new_event

_LAYOUT_FIELDS = ("x", "y", "folded", "col")
_DECK_FIELDS = ("mode", "focus", "zoom")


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
                 layout=None, label=""):
        self.command_stream = str(command_stream)
        self.change_stream = str(change_stream)
        self.seed_cards = _seed_cards(layout)
        super().__init__(
            id=str(body_id),
            subscribe=[self.command_stream] if self.command_stream else [],
            produce=[self.change_stream] if self.change_stream else [],
            state=self._initial_state(),
            fn=self._view,
            label=str(label or "界面视图"),
        )
        self.out_kinds = ["view.changed"]

    def _initial_state(self):
        return {
            "revisions": 0,
            "ops": 0,
            "cards": copy.deepcopy(self.seed_cards),
            "deck": {"mode": "columns", "focus": "", "zoom": 1.0},
        }

    def _view(self, state, events):
        """收：命令流事件；算：三类 view 命令入账（未知 kind 忽略）；发：view.changed。"""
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
