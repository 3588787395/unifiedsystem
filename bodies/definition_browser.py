# -*- coding: utf-8 -*-
"""任务 11（P1-11 审查+diff+审计+协作）：DefinitionBrowserBody——定义浏览器体
（doc C §9:347「定义浏览器 DefinitionBrowserBody（视图角色）」；spec.md:114
「视图角色，订阅注册表事件」）。

sys.lifecycle 上的视图角色体（spec 九体表）：订阅注册体产出事件
（definition.changed）维护定义索引镜像，产出 index.updated 索引更新事件
（任务 12.7 ⑤ 端到端链 DefinitionChanged→Registry→IndexUpdated→
DefinitionBrowser——state 计数与镜像均可断言）。零 I/O 构造（镜像来自事件流，
不读盘；磁盘索引另有 DefinitionStore.read_index 只读出口）、零写（definitions/
唯一写者=DefinitionStore 经 RegistryBody；audit.jsonl 唯一写者=AuditBody；本类
不触碰任一落盘路径——m6 快照确定性同 tester 先例）。

事件口径：
  Evt definition.changed（registry 体产出）ok=True → 镜像更新＋index.updated
    事件（payload {id, change, status, version, rev, count}；meta.request
    关联原请求——请求-结果链同 test.result 先例）；
  ok=False（拒绝同样审计留痕）→ 镜像不动（拒绝不产生索引变更）；
  其余 kind（audit.record/gate.result/test.result 等）非本域忽略。

装配（run.py _mount，audit 后位——链序 registry→tester→gate→audit→
definition_browser）与 DSL 工厂（config/graph.py _factory_definition_browser）
同形同构：纯事件镜像无装配差异，两实例行为一致（无 store 注入面）。
"""

from __future__ import annotations

from config.graph import LIFECYCLE_STREAM
from engine.body import Body
from engine.envelope import new_event


class DefinitionBrowserBody(Body):
    """定义浏览器体：视图角色（doc C §9:347）——definition.changed → 镜像＋index.updated。"""

    def __init__(self):
        super().__init__(
            id="definition_browser",
            subscribe=[LIFECYCLE_STREAM],
            produce=[LIFECYCLE_STREAM],
            state={
                "received": 0,  # 承接的 definition.changed 事件数（含拒绝留痕）
                "indexed": 0,   # ok=True 镜像更新数（=index.updated 产出数）
                "skipped": 0,   # ok=False 跳过数（拒绝不改镜像）
                "index": {},    # def_id → {id, change, status, version, rev, ts}
                "last": None,   # 最近一次镜像更新摘要
            },
            fn=self._apply,
            label="定义浏览器",
        )
        self.dsl_role = "视图角色"

    # ---- 批处理（engine 契约：fn(state, events) -> (new_state, out_events)） ----

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat != "Evt" or event.kind != "definition.changed":
                continue  # 视图角色只承接注册体产出（doc C §9:347 订阅注册表事件）
            new_state["received"] = int(new_state.get("received") or 0) + 1
            payload = dict(event.payload or {})
            meta = dict(event.meta or {})
            def_id = str(payload.get("id") or "")
            if not payload.get("ok"):
                new_state["skipped"] = int(new_state.get("skipped") or 0) + 1
                continue
            entry = {
                "id": def_id,
                "change": str(payload.get("change") or ""),
                "status": str(payload.get("status") or ""),
                "version": str(payload.get("version") or ""),
                "rev": int(payload.get("rev") or 0),
                "ts": float(event.ts or 0.0),
            }
            index = dict(new_state.get("index") or {})
            index[def_id] = entry
            new_state["index"] = index
            new_state["last"] = dict(entry)
            new_state["indexed"] = int(new_state.get("indexed") or 0) + 1
            out.append(new_event(
                "Evt",
                "index.updated",
                def_id,
                {
                    "id": def_id,
                    "change": entry["change"],
                    "status": entry["status"],
                    "version": entry["version"],
                    "rev": entry["rev"],
                    "count": len(index),
                },
                {
                    "source": "definition_browser",
                    "operator": str(meta.get("operator") or ""),
                    "request": str(meta.get("request") or ""),
                },
                ts=event.ts,
            ))
        return (new_state, out)

    # ---- 只读出口（视图数据面；零写零 I/O） ----

    def index_view(self) -> dict:
        """镜像视图：{count, records}（def_id 升序；UI/探针只读出口）。"""
        index = self.state.get("index") or {}
        records = [dict(index[def_id]) for def_id in sorted(index)]
        return {"count": len(records), "records": records}
