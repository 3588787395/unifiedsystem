"""延迟统一体：L 槽按帧批缓冲，frames 帧后整批透传（反馈环显式延迟，v2.0 §4.5/§11.3）。

每帧收到的本流事件批次（可能为空）先经 keep_kinds 过滤（None=全保留），
作为一帧单位追加进 L 槽待发缓冲 buf；当缓冲帧批数超过 frames 时弹出最旧
帧批 emit 到产出流：保序、保 cat/kind/subject/payload/meta/ts 业务字段，
不合并不丢弃。无自建定时、不返回 next_trigger、纯事件驱动；透传沿
ForwardBody 惯例重建信封（新 id、seq 由引擎分配），产出 kind 由 DSL 流
schema 约束，不在体上静态声明（out_kinds=[]）。

缓冲状态仅含上述六个业务字段——引擎分配的 id/seq 在透传重建时被替换，
属死数据不入状态，保证字节级状态快照确定性（R-F01-071 复放等价：同输入
两次全新构建 StateStore.digest 逐字节相等）。
"""

from __future__ import annotations

from collections import deque

from engine.body import Body
from engine.envelope import new_event


class DelayBody(Body):
    """帧批延迟体：in_stream 批次延迟 frames 帧后原样发到 out_stream。"""

    def __init__(self, body_id, in_stream, out_stream, frames=1,
                 keep_kinds=None, label=""):
        self.in_stream = str(in_stream)
        self.out_stream = str(out_stream)
        self.frames = int(frames)
        if self.frames < 1:
            raise ValueError("frames 必须为正整数: %r" % (frames,))
        if keep_kinds is None:
            self.keep_kinds = None
        else:
            if isinstance(keep_kinds, (str, bytes)) or not isinstance(
                keep_kinds, (list, tuple, set, frozenset)
            ):
                # 裸字符串会被逐字符迭代成多个 kind，必须显式拒绝
                raise ValueError("keep_kinds 必须是非空 kind 列表（不过滤请传 None）")
            kinds = tuple(str(kind) for kind in keep_kinds)
            if not kinds or any(not kind for kind in kinds):
                raise ValueError("keep_kinds 必须是非空 kind 列表（不过滤请传 None）")
            self.keep_kinds = frozenset(kinds)
        super().__init__(
            id=str(body_id),
            subscribe=[self.in_stream],
            produce=[self.out_stream],
            state={"buf": []},
            fn=self._delay,
            label=str(label or "帧批延迟"),
        )
        self.out_kinds = []

    def _delay(self, state, events):
        """收：本帧批次并入缓冲；算：keep_kinds 过滤；发：弹超龄帧批透传。

        缓冲条目仅存透传所需的六个业务字段（cat/kind/subject/payload/
        meta/ts）——引擎分配的 id/seq 在 _passthrough 重建时被替换，属
        死数据不入状态（字节级快照确定性，R-F01-071 复放等价）。
        """
        buf = deque(state.get("buf") or [])
        batch = []
        for event in events:
            if self.keep_kinds is not None and event.kind not in self.keep_kinds:
                continue
            batch.append({
                "cat": event.cat,
                "kind": event.kind,
                "subject": event.subject,
                "payload": dict(event.payload),
                "meta": dict(event.meta),
                "ts": event.ts,
            })
        buf.append(batch)
        out = []
        while len(buf) > self.frames:
            for data in buf.popleft():
                out.append(self._passthrough(data))
        return {"buf": [list(item) for item in buf]}, out

    def _passthrough(self, data):
        """缓冲帧批重建信封：业务字段原样，id/seq 由引擎重新分配。"""
        return new_event(
            str(data.get("cat") or "Evt"),
            str(data.get("kind") or ""),
            str(data.get("subject") or ""),
            data.get("payload") or {},
            data.get("meta") or {},
            ts=float(data.get("ts") or 0.0),
        )
