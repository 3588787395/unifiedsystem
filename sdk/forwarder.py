"""纯组织转发统一体：S=∅ ∧ prod=∅ ∧ Tm=∅ ∧ f=forward。

只做事件转发，不改变 cat/kind/subject/payload/meta/ts，也不维护本层 state。
图编译期可在订阅表层面被消除（见 ``config.graph.eliminate_pure_bodies``）。
"""

from __future__ import annotations

from engine.body import Body
from engine.envelope import new_event


class ForwardBody(Body):
    """纯组织转发叶子统一体：逐事件原样转发到 out_stream。"""

    def __init__(self, body_id, in_stream, out_stream, label=""):
        self.forward_only = True
        self.in_stream = str(in_stream)
        self.out_stream = str(out_stream)
        super().__init__(
            id=str(body_id),
            subscribe=[self.in_stream],
            produce=[self.out_stream],
            state={},
            fn=self._forward,
            label=str(label or ""),
        )
        self.out_kinds = []

    def _forward(self, state, events):
        """复制信封字段转发；state 始终等于输入（空 dict）。"""
        out = []
        for event in events:
            out.append(
                new_event(
                    event.cat,
                    event.kind,
                    event.subject,
                    event.payload,
                    event.meta,
                    ts=float(event.ts),
                )
            )
        return dict(state), out
