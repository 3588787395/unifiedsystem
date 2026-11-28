# -*- coding: utf-8 -*-
"""生成器统一体（doc C §6.3:242-249）：定义 → 产物 → 产出产物事件。

平台同构（doc C §9:343）：生成器是统一体（生成角色），不是外挂脚本——
订阅 GenerateRequestEvent（generate.request）/ DefinitionChangedEvent
（definition.changed），产出 ArtifactEvent（artifact.generated，含哈希）。
生成走 config.generate.generate_artifact 同一条确定性管线（doc C §6.1：
同一定义 + 同一生成器版本 → 同一产物字节），产物头四行原文见 doc C
§6.4:253-257。未知目标/坏定义按异常计入 failed 并产出 artifact.error
（不吞错、不崩引擎）。

System._mount 的平台装配（任务 12.7：体 id=generator）负责把本体挂入引擎
并注册流契约；DSL 工厂（config/graph.py _factory_generator）同构装配。
本模块只定义体——平台流契约/白名单归装配侧。
"""

from __future__ import annotations

from engine.body import Body
from engine.envelope import new_event

GENERATOR_BODY_ID = "sys.generator"
GENERATOR_STREAM = "sys.artifacts"
GENERATOR_CONTROL_STREAM = "ctl"
GENERATOR_KINDS = ("generate.request", "definition.changed")
ARTIFACT_KIND = "artifact.generated"
ARTIFACT_ERROR_KIND = "artifact.error"
DEFAULT_TARGET = "headless-script"


class GeneratorBody(Body):
    """生成器统一体：定义 → 产物 → 产出产物事件（ArtifactEvent 含哈希）。

    modules {subscribe:on, produce:on, snapshot:on}（doc C §6.3:246）；
    状态计数 generated/failed；产出流契约由装配侧（任务 12.7）注册为
    sys.artifacts[artifact.generated, artifact.error]。
    """

    def __init__(self, control_stream=GENERATOR_CONTROL_STREAM, produce=GENERATOR_STREAM,
                 body_id=GENERATOR_BODY_ID):
        super().__init__(
            id=str(body_id),
            subscribe=[str(control_stream)],
            produce=[str(produce)],
            state={"generated": 0, "failed": 0},
            fn=self._generate,
            label="生成器体（生成角色）",
        )
        self.role = "生成角色"
        self.dsl_role = "生成角色"  # 任务 12.7（③a）：DSL role 字面值（doc C §9:343）
        self.modules = {"subscribe": True, "produce": True, "snapshot": True}

    def _generate(self, state, events):
        """逐事件处理：合法请求生成产物事件（含 sha256/hash），异常走 error 通道。"""
        new_state = dict(state)
        out = []
        for event in events:
            if event.kind not in GENERATOR_KINDS:
                continue
            payload = dict(event.payload or {})
            definition = payload.get("definition")
            target = str(payload.get("target") or DEFAULT_TARGET)
            if not isinstance(definition, dict):
                new_state["failed"] = int(new_state.get("failed", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        ARTIFACT_ERROR_KIND,
                        event.subject or self.id,
                        {
                            "target": target,
                            "error": "生成请求缺少定义（payload.definition 必须是 JSON 对象）",
                            "request_id": event.id,
                        },
                        {"source": "generator"},
                        ts=event.ts,
                    )
                )
                continue
            from config.generate import generate_artifact

            try:
                artifact = generate_artifact(definition, target)
            except Exception as exc:  # 未知目标/坏定义：计入 failed，不崩引擎
                new_state["failed"] = int(new_state.get("failed", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        ARTIFACT_ERROR_KIND,
                        event.subject or self.id,
                        {"target": target, "error": str(exc), "request_id": event.id},
                        {"source": "generator"},
                        ts=event.ts,
                    )
                )
                continue
            new_state["generated"] = int(new_state.get("generated", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    ARTIFACT_KIND,
                    artifact["target"],
                    {
                        "target": artifact["target"],
                        "name": artifact["name"],
                        "version": artifact["version"],
                        "generator": artifact["generator"],
                        "sha256": artifact["sha256"],
                        "hash": artifact["hash"],
                        "bytes": artifact["bytes"],
                        "source_digest": artifact["source_digest"],
                    },
                    {"source": "generator", "request_id": event.id},
                    ts=event.ts,
                )
            )
        return new_state, out
