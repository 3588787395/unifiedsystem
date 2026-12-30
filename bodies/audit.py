# -*- coding: utf-8 -*-
"""任务 4（P0-6 生命周期）：AuditBody——审计体（audit.jsonl 唯一写者）。

订阅内部生命周期流 sys.lifecycle 的全部事件（请求 + 产出），逐事件产出
审计记录事件（audit.record）并追加审计层 artifacts/audit.jsonl（七层存储
路径表第 7 层，任务 4.6；每行 {"recordedAt", "operator", "event": 信封八字段}）。

约束：
- 自身产出的 audit.record 不再入账（防自激级联）；
- 按事件 id 去重（重放/重投不重复落盘，幂等）；
- 文件惰性创建（首条记录时建目录与文件——服务器启动迁移后即存在）；
- 初始状态恒零（构造零 I/O、无墙钟——快照确定性，tests/test_m6.py 恢复
  逐字节一致约束）；
- 本类不得暴露 audit_records/entity_summary/pool_summary 属性名
  （run.telemetry 按 hasattr 聚合遥测装配体，golden 基线冻结该口径）——
  读取接口为 recent(limit)。
"""

from __future__ import annotations

import json
import os
import time
from collections import deque

from config.graph import LIFECYCLE_STREAM
from engine.body import Body
from engine.envelope import event_to_dict, new_event

AUDIT_TAIL_LIMIT = 200  # 状态内尾部摘要上限（完整记录在 audit.jsonl）


class AuditBody(Body):
    """审计体：sys.lifecycle 事件 → audit.jsonl 落盘 + audit.record 事件。"""

    def __init__(self, audit_path="artifacts/audit.jsonl"):
        self.audit_path = os.path.abspath(str(audit_path))
        # 事件 id 去重窗口（不入状态：状态须 JSON 可序列化且初始恒空）
        self._seen = deque(maxlen=10000)
        super().__init__(
            id="audit",
            subscribe=[LIFECYCLE_STREAM],
            produce=[LIFECYCLE_STREAM],
            state={
                "received": 0,  # 累计入账事件数
                "count": 0,     # 累计落盘行数（含重放前史不计，本装配口径）
                "tail": [],     # 最近记录摘要（内存索引，上限 AUDIT_TAIL_LIMIT）
            },
            fn=self._apply,
            label="审计体",
        )
        # 任务 12.7（③a）：DSL role 字面值（doc C §9:345「视图角色，订阅所有变更事件」）
        self.dsl_role = "视图角色，订阅所有变更事件"

    # ---- 批处理（engine 契约：返回 (new_state, out_events)） ----

    def _apply(self, state, events):
        new_state = dict(state)
        tail = list(new_state.get("tail") or [])
        out = []
        for event in events:
            if event.kind == "audit.record":
                continue  # 自身产出不再入账（防自激级联）
            if event.id in self._seen:
                continue  # 幂等：已入账事件不重复落盘
            self._seen.append(event.id)
            operator = str((event.meta or {}).get("operator") or "")
            record = {
                "recordedAt": time.time(),
                "operator": operator,
                "event": event_to_dict(event),
            }
            self._append(record)
            new_state["received"] = int(new_state.get("received") or 0) + 1
            new_state["count"] = int(new_state.get("count") or 0) + 1
            tail.append({
                "id": str(event.id),
                "cat": str(event.cat),
                "kind": str(event.kind),
                "subject": str(event.subject),
                "operator": operator,
                "ts": float(event.ts or 0.0),
            })
            out.append(new_event(
                "Evt",
                "audit.record",
                str(event.subject or ""),
                {
                    "target": self.audit_path,
                    "recordedId": str(event.id),
                    "kind": str(event.kind),
                    "ts": float(event.ts or 0.0),
                },
                {"source": "audit", "operator": operator, "request": event.id},
                ts=event.ts,
            ))
        if len(tail) > AUDIT_TAIL_LIMIT:
            tail = tail[-AUDIT_TAIL_LIMIT:]
        new_state["tail"] = tail
        return (new_state, out)

    # ---- 落盘（审计层唯一写者） ----

    def _append(self, record) -> None:
        """追加一行审计记录（JSONL）；目录惰性创建。"""
        directory = os.path.dirname(self.audit_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.audit_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")

    # ---- 读取（不落 golden 冻结的遥测装配体属性名） ----

    def recent(self, limit=50) -> list:
        """最近审计记录摘要（内存尾部；完整记录读 audit.jsonl）。"""
        return list(self.state.get("tail") or [])[-int(limit):]

    def line_count(self) -> int:
        """audit.jsonl 当前行数（文件口径；不存在为 0）。"""
        if not os.path.isfile(self.audit_path):
            return 0
        with open(self.audit_path, encoding="utf-8") as handle:
            return sum(1 for _ in handle)
