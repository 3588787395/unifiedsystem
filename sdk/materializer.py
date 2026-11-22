"""物化统一体：订阅 Delta 流，经实体状态原语维护全量，产出一条 Snapshot。"""

from __future__ import annotations

from engine.body import Body
from engine.bus import SEM_SNAPSHOT
from engine.envelope import new_event
from sdk.entity_store import (
    SCHEMA,
    apply_delta,
    entity_count,
    new_state,
    snapshot,
)


class MaterializerBody(Body):
    """普通叶子统一体：delta → snapshot 的语义桥。"""

    def __init__(
        self,
        body_id,
        input_stream,
        output_stream,
        out_kind,
        label="",
        subject=None,
    ):
        self.input_stream = str(input_stream)
        self.output_stream = str(output_stream)
        self.out_kind = str(out_kind)
        self.subject = None if subject is None else str(subject)
        # 产出流必须声明 Snapshot 语义（由图编译期复核）
        self.output_semantics = SEM_SNAPSHOT
        super().__init__(
            id=body_id,
            subscribe=[self.input_stream],
            produce=[self.output_stream],
            state={"store": new_state(), "applied": 0},
            fn=self._materialize,
            label=label,
        )

    def _materialize(self, state, events):
        """逐事件只经 apply_delta 更新实体，整批产出一条快照事件。"""
        store = state.get("store") or new_state()
        applied = int(state.get("applied", 0))
        last_subject = None
        for event in events:
            store = apply_delta(store, event.payload or {})
            applied += 1
            last_subject = event.subject
        new_state_ = {"store": store, "applied": applied}
        if not events:
            return new_state_, []
        snap = snapshot(store)
        payload = {
            "entities": snap.get("entities", {}),
            "version": snap.get("version", 0),
            "schema": snap.get("schema", SCHEMA),
        }
        subject = self.subject if self.subject is not None else (last_subject or self.id)
        return new_state_, [new_event("Evt", self.out_kind, subject, payload)]

    def entity_summary(self) -> dict:
        """实体状态摘要：版本号、实体数、已应用 delta 条数。"""
        store = self.state.get("store") or {}
        return {
            "version": int(store.get("version", 0)),
            "count": entity_count(store) if store else 0,
            "applied": int(self.state.get("applied", 0)),
        }
