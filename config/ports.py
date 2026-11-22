"""端口与流匹配契约（§15）与端口族注册表（§16）：纯编译期视图。

端口是流在统一体一侧的编译期切面：In 端口描述订阅面（kind 集、subject 集、
期望语义、版本区间、顺序要求、可丢性），Out 端口描述产出面（schema、语义、
key、顺序、版本、优先级类）。本模块只读取统一体公共面与编译结果的流规格 /
消除记录 / 端口声明，不运行图、不修改统一体（引擎红线不动）。

模块边界：不 import config.graph / config.linter / sdk.container / run，
避免 linter 接入（linter → ports 单向依赖）造成环。
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.bus import (
    BUFFER_BOUNDED,
    BUFFER_LATEST,
    ORDER_CAUSAL,
    ORDER_FIFO,
    SEM_COMMAND,
    SEM_DELTA,
    SEM_SNAPSHOT,
)
from sdk.composite import CompositeBody

# ---- 流锚点常量（§15.2） ----
TIMER_STREAM = "timer.ticks"          # 定时到时流：subject=统一体 id
CONTROL_STREAM = "ctl"                # 控制面流：命令即事件
POOL_WRITE_STREAM = "pool.command"    # 池写接口：池体的命令入口
POOL_READ_STREAMS = ("pool.snapshot", "pool.sorted", "pool.alert")
POOL_DELTA_STREAMS = ("pool.delta",)
METRIC_PREFIX = "metrics."
ALERT_STREAMS = ("risk.alert",)

# ---- 方向与语义常量 ----
DIRECTION_PAIRED = "paired"           # 两侧均可出现
DIRECTION_IN = "in-only"              # 只能作为 In 端口
DIRECTION_OUT = "out-only"            # 只能作为 Out 端口
SEM_INHERIT = "inherit"               # 跨进程端口：语义继承对端

# ---- 端口角色（§15.2 port_role） ----
ROLE_NORMAL = "Normal"
ROLE_TIMER_IN = "TimerIn"
ROLE_POOL_READ = "PoolRead"
ROLE_POOL_WRITE = "PoolWrite"
ROLE_CONTROL = "Control"
ROLE_OBSERVATION = "Observation"
ROLES = (
    ROLE_NORMAL,
    ROLE_TIMER_IN,
    ROLE_POOL_READ,
    ROLE_POOL_WRITE,
    ROLE_CONTROL,
    ROLE_OBSERVATION,
)


@dataclass(frozen=True)
class InPort:
    """In 端口（§15.2）：统一体订阅面的编译期切面。"""

    stream: str
    kinds: frozenset
    subjects: tuple
    expect_sem: str
    version_range: tuple
    key: str = "subject"
    order_req: str = "Causal"
    droppable: bool = True
    family: str = "Normal"
    role: str = "Normal"

    def to_dict(self) -> dict:
        """端口序列化视图（UI / 测试用）。"""
        return {
            "stream": self.stream,
            "kinds": sorted(self.kinds),
            "subjects": list(self.subjects),
            "expect_sem": self.expect_sem,
            "version_range": list(self.version_range),
            "key": self.key,
            "order_req": self.order_req,
            "droppable": self.droppable,
            "family": self.family,
            "role": self.role,
        }


@dataclass(frozen=True)
class OutPort:
    """Out 端口（§15.2）：统一体产出面的编译期切面。"""

    stream: str
    schema: frozenset
    sem: str
    key: str = "subject"
    order: str = "FIFO"
    version: str = "1"
    pri_class: str = ""
    family: str = "Normal"
    role: str = "Normal"

    def to_dict(self) -> dict:
        """端口序列化视图（UI / 测试用）。"""
        return {
            "stream": self.stream,
            "schema": sorted(self.schema),
            "sem": self.sem,
            "key": self.key,
            "order": self.order,
            "version": self.version,
            "pri_class": self.pri_class,
            "family": self.family,
            "role": self.role,
        }


@dataclass(frozen=True)
class PortFamily:
    """端口族（§16.1）：一组共享默认端口参数与 linter 锚点的端口集合。"""

    name: str
    direction: str            # paired / in-only / out-only
    sem: str                  # 默认（期望）语义；CrossProcess 为 inherit
    schema_domain: str        # 族内 kind/流名约定说明
    allowed_roles: tuple
    forbidden_roles: tuple
    default_match: tuple      # 匹配维度（§16.1）：S/K/M/V + 族附加维度
    linter_rule: tuple        # 族锚定的 E-PORT 规则
    visual_mark: str          # UI 标记：dot / ring / converge / diverge / badge（缺口 7）＋缺口 10 细分 funnel / ring-arrow / square / diverge-red / backpressure

    def to_dict(self) -> dict:
        """端口族序列化视图（UI / 测试用）。"""
        return {
            "name": self.name,
            "direction": self.direction,
            "sem": self.sem,
            "schema_domain": self.schema_domain,
            "allowed_roles": list(self.allowed_roles),
            "forbidden_roles": list(self.forbidden_roles),
            "default_match": list(self.default_match),
            "linter_rule": list(self.linter_rule),
            "visual_mark": self.visual_mark,
        }


FAMILIES = {
    "Normal": PortFamily(
        name="Normal",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="常规业务流：无特殊锚点，kind 集即流 schema",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Filtered": PortFamily(
        name="Filtered",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="带 filter 的常规订阅：kind/subject 子集收敛",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "F"),
        linter_rule=("E-PORT-02",),
        visual_mark="funnel",
    ),
    "Timer": PortFamily(
        name="Timer",
        direction=DIRECTION_IN,
        sem=SEM_SNAPSHOT,
        schema_domain="定时到时输入：timer.ticks，subject=统一体 id",
        allowed_roles=(ROLE_TIMER_IN,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "T", "K"),
        linter_rule=("E-PORT-13", "E-PORT-15"),
        visual_mark="ring",
    ),
    "TimerTrigger": PortFamily(
        name="TimerTrigger",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="定时触发产出：由定时器驱动，统一体不得产出 timer.ticks",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(ROLE_TIMER_IN,),
        default_match=("S",),
        linter_rule=("E-PORT-13",),
        visual_mark="ring-arrow",
    ),
    "Control": PortFamily(
        name="Control",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="控制面命令流：ctl，命令即事件",
        allowed_roles=(ROLE_CONTROL,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "M", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="square",
    ),
    "Snapshot": PortFamily(
        name="Snapshot",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="快照流：*.snapshot，全量状态投影",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Delta": PortFamily(
        name="Delta",
        direction=DIRECTION_PAIRED,
        sem=SEM_DELTA,
        schema_domain="增量流：*.delta / Delta 语义，last-wins",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Command": PortFamily(
        name="Command",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="命令流：Command 语义兜底族",
        allowed_roles=(ROLE_NORMAL, ROLE_CONTROL),
        forbidden_roles=(),
        default_match=("S", "M", "C"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="dot",
    ),
    "PoolRead": PortFamily(
        name="PoolRead",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="池读接口：pool.snapshot / pool.sorted / pool.alert，池体产出",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V", "W"),
        linter_rule=("E-PORT-08",),
        visual_mark="diverge",
    ),
    "PoolWrite": PortFamily(
        name="PoolWrite",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="池写接口：pool.command，池体订阅入口",
        allowed_roles=(ROLE_POOL_WRITE,),
        forbidden_roles=(ROLE_OBSERVATION, ROLE_POOL_READ),
        default_match=("S", "M", "C"),
        linter_rule=("E-PORT-08",),
        visual_mark="converge",
    ),
    "PoolCommand": PortFamily(
        name="PoolCommand",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="业务侧池命令产出：非池体产出 pool.command",
        allowed_roles=(ROLE_NORMAL, ROLE_CONTROL),
        forbidden_roles=(),
        default_match=("S", "M"),
        linter_rule=("E-PORT-08",),
        visual_mark="dot",
    ),
    "Metric": PortFamily(
        name="Metric",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="指标流：metrics.*",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Alert": PortFamily(
        name="Alert",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="告警流：risk.alert",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "CrossProcess": PortFamily(
        name="CrossProcess",
        direction=DIRECTION_PAIRED,
        sem=SEM_INHERIT,
        schema_domain="跨进程端口：需 DSL processes 边界声明",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION, ROLE_CONTROL),
        forbidden_roles=(ROLE_TIMER_IN,),
        default_match=("S", "K", "M", "V", "X"),
        linter_rule=("E-PORT-17",),
        visual_mark="badge",
    ),
    # ---- §16.2 基础事件流端口（Task 6 Phase 2 批1 新增） ----
    "Keyed": PortFamily(
        name="Keyed",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="按分区键收发（P 维对齐）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P"),
        linter_rule=("E-PORT-05", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Ordered": PortFamily(
        name="Ordered",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="要求 FIFO/因果序",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Causal": PortFamily(
        name="Causal",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="只要求因果序",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Reliable": PortFamily(
        name="Reliable",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="不可丢、可阻塞/告警",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "BestEffort": PortFamily(
        name="BestEffort",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="可采样/可降级",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Discardable": PortFamily(
        name="Discardable",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="允许丢旧快照",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D", "R"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Blocking": PortFamily(
        name="Blocking",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="下游满则阻塞上游",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Priority": PortFamily(
        name="Priority",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="按 (pri,seq) 出队",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Idempotent": PortFamily(
        name="Idempotent",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="幂等键去重输入（K 并入基维）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Dedup": PortFamily(
        name="Dedup",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="去重后输出（K 并入基维）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "RateLimited": PortFamily(
        name="RateLimited",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="限速输出",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Sampled": PortFamily(
        name="Sampled",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="采样输出",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Broadcast": PortFamily(
        name="Broadcast",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="一→多广播",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P"),
        linter_rule=("E-PORT-13", "E-PORT-05"),
        visual_mark="diverge",
    ),
    "Anycast": PortFamily(
        name="Anycast",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="一→一按负载选",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P"),
        linter_rule=("E-PORT-13", "E-PORT-05"),
        visual_mark="dot",
    ),
    "Barrier": PortFamily(
        name="Barrier",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="批次屏障/同步点",
        allowed_roles=(ROLE_NORMAL, ROLE_CONTROL),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    # ---- §16.3 定时、时钟与控制端口（批1 新增） ----
    "TimerUpdate": PortFamily(
        name="TimerUpdate",
        direction=DIRECTION_IN,
        sem=SEM_COMMAND,
        schema_domain="动态改周期/end_time",
        allowed_roles=(ROLE_TIMER_IN, ROLE_CONTROL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C", "T"),
        linter_rule=("E-PORT-13", "E-PORT-15"),
        visual_mark="ring",
    ),
    "TimerCancel": PortFamily(
        name="TimerCancel",
        direction=DIRECTION_IN,
        sem=SEM_COMMAND,
        schema_domain="取消定时注册",
        allowed_roles=(ROLE_TIMER_IN, ROLE_CONTROL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C", "T"),
        linter_rule=("E-PORT-13", "E-PORT-15"),
        visual_mark="ring",
    ),
    "ClockTick": PortFamily(
        name="ClockTick",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="回测/实盘时钟推进",
        allowed_roles=(ROLE_NORMAL, ROLE_TIMER_IN),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "T"),
        linter_rule=("E-PORT-15",),
        visual_mark="ring",
    ),
    "TimeSource": PortFamily(
        name="TimeSource",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="时间源适配输出",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(ROLE_TIMER_IN,),
        default_match=("S", "K", "M", "V", "T"),
        linter_rule=("E-PORT-13", "E-PORT-15"),
        visual_mark="ring",
    ),
    "GraphVersion": PortFamily(
        name="GraphVersion",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="图版本切换",
        allowed_roles=(ROLE_CONTROL,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Config": PortFamily(
        name="Config",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="配置下发/确认",
        allowed_roles=(ROLE_CONTROL,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "ControlAck": PortFamily(
        name="ControlAck",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="控制命令确认",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Ack": PortFamily(
        name="Ack",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="通用确认",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Nack": PortFamily(
        name="Nack",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="通用拒绝",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "ResyncRequest": PortFamily(
        name="ResyncRequest",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="请求全量重同步",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "ResyncResponse": PortFamily(
        name="ResyncResponse",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="全量重同步响应",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "ReplayControl": PortFamily(
        name="ReplayControl",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="暂停/单步/变速",
        allowed_roles=(ROLE_CONTROL,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "BarrierControl": PortFamily(
        name="BarrierControl",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="批次边界屏障",
        allowed_roles=(ROLE_CONTROL,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    # ---- §16.4 池、实体与生命周期端口（批1 新增） ----
    "PoolSnapshot": PortFamily(
        name="PoolSnapshot",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="池全量（M=Snapshot 并入 sem）",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-08",),
        visual_mark="diverge",
    ),
    "PoolDelta": PortFamily(
        name="PoolDelta",
        direction=DIRECTION_PAIRED,
        sem=SEM_DELTA,
        schema_domain="池增量（M=Delta 并入 sem）",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-08", "E-PORT-03"),
        visual_mark="diverge",
    ),
    "PoolSorted": PortFamily(
        name="PoolSorted",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="池排序结果",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-08", "E-PORT-06"),
        visual_mark="diverge",
    ),
    "PoolAlert": PortFamily(
        name="PoolAlert",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="池告警",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-08",),
        visual_mark="diverge-red",
    ),
    "PoolCapacity": PortFamily(
        name="PoolCapacity",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="容量/占用",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V", "B"),
        linter_rule=("E-PORT-08",),
        visual_mark="diverge",
    ),
    "PoolPassRate": PortFamily(
        name="PoolPassRate",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="通过率/拒收",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-08",),
        visual_mark="diverge",
    ),
    "PoolResync": PortFamily(
        name="PoolResync",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="池基线重同步",
        allowed_roles=(ROLE_POOL_READ, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_POOL_WRITE,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-08",),
        visual_mark="diverge",
    ),
    "LifecycleTransition": PortFamily(
        name="LifecycleTransition",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="生命周期转换通知",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "LifecycleCommand": PortFamily(
        name="LifecycleCommand",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="生命周期命令（W 写入口声明位）",
        allowed_roles=(ROLE_NORMAL, ROLE_CONTROL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "W"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="converge",
    ),
    "CandidateAdmit": PortFamily(
        name="CandidateAdmit",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="候选→入池",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "ResidentExpire": PortFamily(
        name="ResidentExpire",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="停留→到期/离开",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "SectorChange": PortFamily(
        name="SectorChange",
        direction=DIRECTION_PAIRED,
        sem=SEM_DELTA,
        schema_domain="板块字段变更",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Watchlist": PortFamily(
        name="Watchlist",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="观察列表",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "EntityDelta": PortFamily(
        name="EntityDelta",
        direction=DIRECTION_PAIRED,
        sem=SEM_DELTA,
        schema_domain="实体增量（M=Delta 并入 sem）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P"),
        linter_rule=("E-PORT-03", "E-PORT-05"),
        visual_mark="dot",
    ),
    "EntitySnapshot": PortFamily(
        name="EntitySnapshot",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="实体全量（M=Snapshot 并入 sem）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "EntityRemove": PortFamily(
        name="EntityRemove",
        direction=DIRECTION_PAIRED,
        sem=SEM_DELTA,
        schema_domain="实体删除",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="dot",
    ),
    "EntityUpsert": PortFamily(
        name="EntityUpsert",
        direction=DIRECTION_PAIRED,
        sem=SEM_DELTA,
        schema_domain="实体部分更新",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="dot",
    ),
    "EntityResync": PortFamily(
        name="EntityResync",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="实体基线重同步",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    # ---- §16.5 状态、快照、物化与迁移端口（批1 新增） ----
    "MaterializedSnapshot": PortFamily(
        name="MaterializedSnapshot",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="delta→snapshot 桥接输出（M=Snapshot 并入 sem）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-13", "E-PORT-12"),
        visual_mark="dot",
    ),
    "DeltaApply": PortFamily(
        name="DeltaApply",
        direction=DIRECTION_IN,
        sem=SEM_DELTA,
        schema_domain="应用 delta 的输入（M=Delta 并入 sem）",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-13", "E-PORT-03"),
        visual_mark="dot",
    ),
    "SnapshotRestore": PortFamily(
        name="SnapshotRestore",
        direction=DIRECTION_IN,
        sem=SEM_SNAPSHOT,
        schema_domain="快照恢复输入（M=Snapshot 并入 sem）",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-13", "E-PORT-12"),
        visual_mark="dot",
    ),
    "SnapshotRequest": PortFamily(
        name="SnapshotRequest",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="请求快照",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-01", "E-PORT-12"),
        visual_mark="dot",
    ),
    "SnapshotResponse": PortFamily(
        name="SnapshotResponse",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="返回快照",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "StateDiff": PortFamily(
        name="StateDiff",
        direction=DIRECTION_PAIRED,
        sem=SEM_DELTA,
        schema_domain="state 前后差异",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Checkpoint": PortFamily(
        name="Checkpoint",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="检查点",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "VersionMigration": PortFamily(
        name="VersionMigration",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="schema 版本迁移",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-04", "E-PORT-12"),
        visual_mark="dot",
    ),
    "SchemaMigrate": PortFamily(
        name="SchemaMigrate",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="schema 迁移指令",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-04", "E-PORT-12"),
        visual_mark="dot",
    ),
    # ---- §16.6 路由、分发、合流与容器端口（Task 6 Phase 2 批2 新增） ----
    "Shard": PortFamily(
        name="Shard",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="按 key 分片",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P"),
        linter_rule=("E-PORT-05", "E-PORT-12"),
        visual_mark="diverge",
    ),
    "Join": PortFamily(
        name="Join",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="多流按 key 连接",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P", "O"),
        linter_rule=("E-PORT-05", "E-PORT-06"),
        visual_mark="converge",
    ),
    "Fanout": PortFamily(
        name="Fanout",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="一→多广播",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P"),
        linter_rule=("E-PORT-13", "E-PORT-05"),
        visual_mark="diverge",
    ),
    "Fanin": PortFamily(
        name="Fanin",
        direction=DIRECTION_IN,
        sem=SEM_SNAPSHOT,
        schema_domain="多→一合并",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-13", "E-PORT-06"),
        visual_mark="converge",
    ),
    "Router": PortFamily(
        name="Router",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="条件路由",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "F"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="diverge",
    ),
    "Splitter": PortFamily(
        name="Splitter",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="一→N 分流",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-13", "E-PORT-12"),
        visual_mark="diverge",
    ),
    "Merger": PortFamily(
        name="Merger",
        direction=DIRECTION_IN,
        sem=SEM_SNAPSHOT,
        schema_domain="N→一合流",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-13", "E-PORT-06"),
        visual_mark="converge",
    ),
    "Balancer": PortFamily(
        name="Balancer",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="负载均衡分发",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "P"),
        linter_rule=("E-PORT-13", "E-PORT-05"),
        visual_mark="diverge",
    ),
    "Switch": PortFamily(
        name="Switch",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="配置/Control 切换路径",
        allowed_roles=(ROLE_NORMAL, ROLE_CONTROL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Conditional": PortFamily(
        name="Conditional",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="payload 条件分支",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "F"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="diverge",
    ),
    "GroupForward": PortFamily(
        name="GroupForward",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="群组容器转发",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "LayerForward": PortFamily(
        name="LayerForward",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="层容器转发",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "StrategyForward": PortFamily(
        name="StrategyForward",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="策略容器转发",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "StageForward": PortFamily(
        name="StageForward",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="阶段容器转发",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "PipelineForward": PortFamily(
        name="PipelineForward",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="流水线串联",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "PureOrganizerEliminated": PortFamily(
        name="PureOrganizerEliminated",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="消除后端口重写标记（额外匹配「等价性校验」）",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-10",),
        visual_mark="badge",
    ),
    # ---- §16.7 缓冲、批处理与控制流端口（批2 新增） ----
    "Buffer": PortFamily(
        name="Buffer",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="有界缓冲/背压",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "QueueWatermark": PortFamily(
        name="QueueWatermark",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="队列水位",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B"),
        linter_rule=("E-PORT-13", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Backpressure": PortFamily(
        name="Backpressure",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="下游→上游反压",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B"),
        linter_rule=("E-PORT-12",),
        visual_mark="backpressure",
    ),
    "Batch": PortFamily(
        name="Batch",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="攒批",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O", "B"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Window": PortFamily(
        name="Window",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="时间/数量窗口",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Delay": PortFamily(
        name="Delay",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="显式延迟",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Throttle": PortFamily(
        name="Throttle",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="令牌桶限速",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Sampler": PortFamily(
        name="Sampler",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="降频采样",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Cache": PortFamily(
        name="Cache",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="缓存命中/未命中",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Retry": PortFamily(
        name="Retry",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="失败重试",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "B"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "CircuitBreaker": PortFamily(
        name="CircuitBreaker",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="熔断/短路",
        allowed_roles=(ROLE_NORMAL, ROLE_CONTROL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Timeout": PortFamily(
        name="Timeout",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="超时降级",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Sequencer": PortFamily(
        name="Sequencer",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="顺序执行",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Parallel": PortFamily(
        name="Parallel",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="并行后合并",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "ConditionalExec": PortFamily(
        name="ConditionalExec",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="条件执行",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "F"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "History": PortFamily(
        name="History",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="本层历史",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "SnapshotHolder": PortFamily(
        name="SnapshotHolder",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="周期快照持有",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "C"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Counter": PortFamily(
        name="Counter",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="计数旁路",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-13", "E-PORT-12"),
        visual_mark="dot",
    ),
    # ---- §16.8 统计、观测、告警与审计端口（批2 新增，Metric/Alert 存族跳过） ----
    "Attention": PortFamily(
        name="Attention",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="注意力/服务数",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Field": PortFamily(
        name="Field",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="场/热点",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Health": PortFamily(
        name="Health",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="健康状态",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Audit": PortFamily(
        name="Audit",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="审计日志（W 写入口声明位）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "W"),
        linter_rule=("E-PORT-12",),
        visual_mark="converge",
    ),
    "Trace": PortFamily(
        name="Trace",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="全链路追踪",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "Log": PortFamily(
        name="Log",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="结构化日志",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-13", "E-PORT-07"),
        visual_mark="dot",
    ),
    "Probe": PortFamily(
        name="Probe",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="调试采样",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-13", "E-PORT-07"),
        visual_mark="dot",
    ),
    "TCA": PortFamily(
        name="TCA",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="交易成本分析",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "PnL": PortFamily(
        name="PnL",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="盈亏",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "RiskMetrics": PortFamily(
        name="RiskMetrics",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="风险指标",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Drawdown": PortFamily(
        name="Drawdown",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="回撤",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "VolTarget": PortFamily(
        name="VolTarget",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="波动率目标",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Liquidity": PortFamily(
        name="Liquidity",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="流动性",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Correlation": PortFamily(
        name="Correlation",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="相关性",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Exposure": PortFamily(
        name="Exposure",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="敞口",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Compliance": PortFamily(
        name="Compliance",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="合规（W 写入口声明位）",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "W"),
        linter_rule=("E-PORT-12",),
        visual_mark="converge",
    ),
    "StressReport": PortFamily(
        name="StressReport",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="压力测试",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "RiskBudget": PortFamily(
        name="RiskBudget",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="风险预算",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    # ---- §16.9 业务域端口（Task 6 Phase 2 批3 新增） ----
    "MarketData": PortFamily(
        name="MarketData",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="行情接入/分发",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D", "R"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Fundamental": PortFamily(
        name="Fundamental",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="基本面",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-04", "E-PORT-12"),
        visual_mark="dot",
    ),
    "AltData": PortFamily(
        name="AltData",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="另类数据",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-04", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Macro": PortFamily(
        name="Macro",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="宏观",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-04", "E-PORT-12"),
        visual_mark="dot",
    ),
    "CorporateAction": PortFamily(
        name="CorporateAction",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="公司行为",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-04", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Calendar": PortFamily(
        name="Calendar",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="交易日历",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "T"),
        linter_rule=("E-PORT-15", "E-PORT-12"),
        visual_mark="ring",
    ),
    "IndexMembership": PortFamily(
        name="IndexMembership",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="指数成分",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-04", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Bar": PortFamily(
        name="Bar",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="K 线",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Tick": PortFamily(
        name="Tick",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="逐笔",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O", "D"),
        linter_rule=("E-PORT-06", "E-PORT-07"),
        visual_mark="dot",
    ),
    "OrderBookSnapshot": PortFamily(
        name="OrderBookSnapshot",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="盘口快照",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Feature": PortFamily(
        name="Feature",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="特征",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Factor": PortFamily(
        name="Factor",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="因子",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Signal": PortFamily(
        name="Signal",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="信号",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "TargetWeight": PortFamily(
        name="TargetWeight",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="目标权重",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Constraint": PortFamily(
        name="Constraint",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="约束",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "RiskDecision": PortFamily(
        name="RiskDecision",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="风控通过/拦截（W 写入口声明位）",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "W"),
        linter_rule=("E-PORT-12",),
        visual_mark="converge",
    ),
    "OrderRequest": PortFamily(
        name="OrderRequest",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="订单请求（W 写入口声明位）",
        allowed_roles=(ROLE_NORMAL,),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "W"),
        linter_rule=("E-PORT-03", "E-PORT-12"),
        visual_mark="converge",
    ),
    "OrderState": PortFamily(
        name="OrderState",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="订单状态",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "ExecutionReport": PortFamily(
        name="ExecutionReport",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="执行回报",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Fill": PortFamily(
        name="Fill",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="成交",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-06", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Position": PortFamily(
        name="Position",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="持仓",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Cash": PortFamily(
        name="Cash",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="资金",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Margin": PortFamily(
        name="Margin",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="保证金",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "AccountRecon": PortFamily(
        name="AccountRecon",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="对账",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Performance": PortFamily(
        name="Performance",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="绩效",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Return": PortFamily(
        name="Return",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="收益",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "Attribution": PortFamily(
        name="Attribution",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="归因",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    # ---- §16.10 部署、回放、测试与故障端口（批3 新增，CrossProcess 存族跳过） ----
    "ProcessBoundary": PortFamily(
        name="ProcessBoundary",
        direction=DIRECTION_PAIRED,
        sem=SEM_INHERIT,
        schema_domain="进程边界内外",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION, ROLE_CONTROL),
        forbidden_roles=(ROLE_TIMER_IN,),
        default_match=("S", "K", "M", "V", "X"),
        linter_rule=("E-PORT-17", "E-PORT-12"),
        visual_mark="badge",
    ),
    "Replica": PortFamily(
        name="Replica",
        direction=DIRECTION_PAIRED,
        sem=SEM_INHERIT,
        schema_domain="副本同步",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION, ROLE_CONTROL),
        forbidden_roles=(ROLE_TIMER_IN,),
        default_match=("S", "K", "M", "V", "X"),
        linter_rule=("E-PORT-17", "E-PORT-12"),
        visual_mark="badge",
    ),
    "Migration": PortFamily(
        name="Migration",
        direction=DIRECTION_PAIRED,
        sem=SEM_COMMAND,
        schema_domain="图/数据迁移",
        allowed_roles=(ROLE_CONTROL, ROLE_NORMAL),
        forbidden_roles=(ROLE_OBSERVATION,),
        default_match=("S", "K", "M", "V", "C", "X"),
        linter_rule=("E-PORT-17", "E-PORT-12"),
        visual_mark="badge",
    ),
    "Synthetic": PortFamily(
        name="Synthetic",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="合成事件源",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-13", "E-PORT-07"),
        visual_mark="dot",
    ),
    "ReplaySource": PortFamily(
        name="ReplaySource",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="历史回放源",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "O"),
        linter_rule=("E-PORT-13", "E-PORT-06"),
        visual_mark="dot",
    ),
    "SimFill": PortFamily(
        name="SimFill",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="模拟撮合回报",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V"),
        linter_rule=("E-PORT-02", "E-PORT-12"),
        visual_mark="dot",
    ),
    "StressScenario": PortFamily(
        name="StressScenario",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="压力场景注入",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "FaultInjection": PortFamily(
        name="FaultInjection",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="故障注入",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "D"),
        linter_rule=("E-PORT-07", "E-PORT-12"),
        visual_mark="dot",
    ),
    "HealthProbe": PortFamily(
        name="HealthProbe",
        direction=DIRECTION_PAIRED,
        sem=SEM_SNAPSHOT,
        schema_domain="健康探针",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-12",),
        visual_mark="dot",
    ),
    "MetricsExport": PortFamily(
        name="MetricsExport",
        direction=DIRECTION_OUT,
        sem=SEM_SNAPSHOT,
        schema_domain="指标导出",
        allowed_roles=(ROLE_NORMAL, ROLE_OBSERVATION),
        forbidden_roles=(),
        default_match=("S", "K", "M", "V", "R"),
        linter_rule=("E-PORT-13", "E-PORT-12"),
        visual_mark="dot",
    ),
}


# ---- 任务 17 缺口 10：35 端口代表 A-I 分组（规范第 5 章 L983-1017；族名=FAMILIES 注册名） ----
# 经 graph_port_view "groups" 键下发，run.py :918 原样透传；TimerIn 代表＝注册族名 "Timer"，
# ResyncRequest/Response、Fanout/Fanin 各拆两族名（35 代表＝37 族名）。VU-10：A-I 分组可浏览。
FAMILY_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("A 基础", ("Normal", "Filtered", "Reliable", "Broadcast")),
    ("B 定时", ("Timer", "TimerTrigger", "Control", "ResyncRequest", "ResyncResponse")),
    ("C 池", ("PoolRead", "PoolWrite", "PoolAlert", "LifecycleTransition")),
    ("D 快照", ("Snapshot", "Delta", "Command", "MaterializedSnapshot")),
    ("E 分片", ("Shard", "Join", "Fanout", "Fanin")),
    ("F 缓冲", ("Buffer", "Backpressure", "Delay")),
    ("G 统计", ("Metric", "Attention", "Field", "Alert", "Audit")),
    ("H 业务", ("MarketData", "Factor", "Signal", "OrderRequest", "Fill")),
    ("I 部署", ("CrossProcess", "ProcessBoundary", "ReplaySource")),
)


# ---- 任务 17 缺口 8b：函数四族注册表声明（S22/VU-22 F 半；矩阵 ⑤ S13-S16 全 17 代表） ----
# formulas 包按 §13.5 无运行时函数注册表：此处为静态声明＋运行时行号反射
# （formula_registry_view 读 __code__.co_firstlineno，锚随源码漂移自动勘正），
# 经 run.py graph() "formulas" 键下发，UI 侧镜像缺口 8 端口族注册表浏览（FormulaRegistry 面板）。
FORMULA_FAMILIES: tuple[dict, ...] = (
    {
        "key": "family_a",
        "name": "函数族 A（形态 A 无状态纯函数）",
        "module": "formulas/family_a.py",
        "desc": "无状态纯函数，事件热点路径可直调（§13 形态 A）。",
        "functions": (
            {"name": "winsorize", "desc": "缩尾：按分位截断极端值"},
            {"name": "zscore", "desc": "标准化（F-FEAT-3 独立截面归一算子）"},
            {"name": "ma", "desc": "移动平均"},
            {"name": "max_drawdown", "desc": "最大回撤"},
        ),
    },
    {
        "key": "family_b",
        "name": "函数族 B（形态 B 增量滚动）",
        "module": "formulas/family_b.py",
        "desc": "增量滚动函数，签名 (window_state, x, params) -> (window_state', y)；window_state 由调用方存 L 槽（§13.5）。",
        "functions": (
            {"name": "rolling_var", "desc": "滚动方差（Welford 增删）"},
            {"name": "rolling_max", "desc": "滚动最大值"},
            {"name": "ema", "desc": "指数移动平均（增量）"},
            {"name": "vwap", "desc": "成交量加权均价（增量）"},
            {"name": "p2_quantile", "desc": "P² 分位数估计"},
        ),
    },
    {
        "key": "family_c",
        "name": "函数族 C（形态 C 横截面）",
        "module": "formulas/family_c.py",
        "desc": "横截面函数，视图为 list 或 dict（§13 形态 C）。",
        "functions": (
            {"name": "cross_rank", "desc": "截面排名"},
            {"name": "cross_zscore", "desc": "截面标准化"},
            {"name": "industry_neutralize", "desc": "行业中性化"},
            {"name": "size_neutralize", "desc": "市值中性化"},
        ),
    },
    {
        "key": "family_d",
        "name": "函数族 D（形态 D 优化矩阵）",
        "module": "formulas/family_d.py",
        "desc": "优化与矩阵函数，仅周期性调用，绝不放事件热点路径（§13 形态 D）。",
        "functions": (
            {"name": "cov_shrinkage", "desc": "协方差收缩"},
            {"name": "risk_parity", "desc": "风险平价权重"},
            {"name": "simplex_project", "desc": "单纯形投影"},
            {"name": "min_variance", "desc": "最小方差组合"},
        ),
    },
)


# ---- 内部工具 ----
def _issue(rule: str, body: str, stream: str, message: str, fix: str) -> dict:
    """构造与 config.linter._issue 同形的问题条目（E-PORT 恒为 error 级）。"""
    return {
        "rule": rule,
        "level": "error",
        "body": str(body or ""),
        "stream": str(stream or ""),
        "message": str(message),
        "fix": str(fix),
    }


def _is_pool_body(body) -> bool:
    """池体判定：dsl_type 或池公共面（与结构 linter 口径一致）。"""
    return getattr(body, "dsl_type", "") == "pool" or hasattr(body, "pool_summary")


def _timer_regs(body) -> list:
    """统一体的定时注册清单：timer_registrations() 优先，退回 timer_specs。"""
    regs = []
    if hasattr(body, "timer_registrations"):
        regs.extend(list(body.timer_registrations() or []))
    if not regs:
        for spec in getattr(body, "timer_specs", None) or []:
            regs.append({"body_id": getattr(body, "id", ""), "kind": str(spec.get("kind"))})
    return regs


def _collect_decls(dsl) -> dict:
    """从 DSL 体节点收集 ports 声明：{body_id: ports_dict}。"""
    if not isinstance(dsl, dict):
        return {}
    out = {}
    for node in dsl.get("bodies") or []:
        if isinstance(node, dict) and isinstance(node.get("ports"), dict):
            out[str(node.get("id"))] = node["ports"]
    return out


def _decl_map(compiled, dsl=None) -> dict:
    """端口声明表：优先编译结果 port_decls，缺省回读 DSL（含 compiled.dsl）。"""
    decls = getattr(compiled, "port_decls", None)
    if decls:
        return decls
    for source in (dsl, getattr(compiled, "dsl", None)):
        if isinstance(source, dict):
            collected = _collect_decls(source)
            if collected:
                return collected
    return {}


def infer_family(stream: str, sem: str, direction: str) -> str:
    """端口族推断（§16.2）：流名锚点 → 语义锚点回退，未命中归 Normal。

    推断链：timer.ticks（按方向）→ ctl → pool.command（按方向）→
    pool.snapshot/sorted/alert → pool.delta → metrics.* → risk.alert →
    *.snapshot → *.delta → Delta 语义 → Command 语义 → Normal。
    """
    name = str(stream or "")
    sem = str(sem or SEM_SNAPSHOT)
    if name == TIMER_STREAM:
        return "Timer" if str(direction) == "in" else "TimerTrigger"
    if name == CONTROL_STREAM:
        return "Control"
    if name == POOL_WRITE_STREAM:
        return "PoolWrite" if str(direction) == "in" else "PoolCommand"
    if name in POOL_READ_STREAMS:
        return "PoolRead"
    if name in POOL_DELTA_STREAMS:
        return "Delta"
    if name.startswith(METRIC_PREFIX):
        return "Metric"
    if name in ALERT_STREAMS:
        return "Alert"
    if name.endswith(".snapshot"):
        return "Snapshot"
    if name.endswith(".delta") or sem == SEM_DELTA:
        return "Delta"
    if sem == SEM_COMMAND:
        return "Command"
    return "Normal"


def _infer_in_role(stream: str, body) -> str:
    """In 端口角色推断（§15.2）：定时/控制/池读/池写锚点，其余 Normal。"""
    name = str(stream or "")
    if name == TIMER_STREAM:
        return ROLE_TIMER_IN
    if name == CONTROL_STREAM:
        return ROLE_CONTROL
    if name in POOL_READ_STREAMS:
        return ROLE_POOL_READ
    if name == POOL_WRITE_STREAM and _is_pool_body(body):
        return ROLE_POOL_WRITE
    return ROLE_NORMAL


def _infer_out_role(stream: str, body) -> str:
    """Out 端口角色推断：池读/池增量流按池体归属，控制面按 Control。"""
    name = str(stream or "")
    if name in POOL_READ_STREAMS or name in POOL_DELTA_STREAMS:
        return ROLE_POOL_READ if _is_pool_body(body) else ROLE_NORMAL
    if name == CONTROL_STREAM:
        return ROLE_CONTROL
    return ROLE_NORMAL


# ---- 端口推导（§15.2 / §15.7） ----
def derive_in_ports(body, stream_map, decl=None) -> list:
    """推导统一体的 In 端口列表：显式声明键优先于结构推断。"""
    decl = decl if isinstance(decl, dict) else {}
    in_decls = decl.get("in") if isinstance(decl.get("in"), dict) else {}
    ports = []
    for name in body.subscribe:
        spec = stream_map.get(name)
        entry = in_decls.get(name) if isinstance(in_decls.get(name), dict) else {}
        rule = (getattr(body, "filters", None) or {}).get(name) or {}
        kinds = entry.get("kinds")
        if kinds is None:
            kinds = rule.get("kind") if isinstance(rule, dict) else None
        if kinds is None:
            kinds = sorted(spec.schema) if spec is not None else []
        subjects = entry.get("subjects")
        if subjects is None:
            subjects = rule.get("subject") if isinstance(rule, dict) else None
        if subjects is None:
            subjects = []
        sem = str(entry.get("expect_sem") or (spec.semantics if spec is not None else SEM_SNAPSHOT))
        ports.append(InPort(
            stream=str(name),
            kinds=frozenset(str(item) for item in kinds),
            subjects=tuple(str(item) for item in subjects),
            expect_sem=sem,
            version_range=tuple(str(item) for item in (entry.get("version_range") or ("1",))),
            key=str(entry.get("key") or (spec.key if spec is not None else "subject")),
            order_req=str(entry.get("order_req") or "Causal"),
            droppable=bool(entry.get("droppable", True)),
            family=str(entry.get("family") or infer_family(name, sem, "in")),
            role=str(entry.get("role") or _infer_in_role(name, body)),
        ))
    return ports


def derive_out_ports(body, stream_map, decl=None) -> list:
    """推导统一体的 Out 端口列表：显式声明键优先于流规格。"""
    decl = decl if isinstance(decl, dict) else {}
    out_decls = decl.get("out") if isinstance(decl.get("out"), dict) else {}
    ports = []
    for name in body.produce:
        spec = stream_map.get(name)
        entry = out_decls.get(name) if isinstance(out_decls.get(name), dict) else {}
        sem = str(spec.semantics if spec is not None else SEM_SNAPSHOT)
        ports.append(OutPort(
            stream=str(name),
            schema=frozenset(str(item) for item in (spec.schema if spec is not None else ())),
            sem=sem,
            key=str(entry.get("key") or (spec.key if spec is not None else "subject")),
            order=str(entry.get("order") or (spec.order if spec is not None else ORDER_FIFO)),
            version=str(entry.get("version") or "1"),
            pri_class=str(entry.get("pri_class") or ""),
            family=str(entry.get("family") or infer_family(name, sem, "out")),
            role=str(entry.get("role") or _infer_out_role(name, body)),
        ))
    return ports


def match_ports(out_port, in_port) -> tuple:
    """端口匹配四维（§15.3）：S 流 / K kind / M 语义 / V 版本。

    返回 (是否匹配, 失配维)；失配维为空串表示匹配。CrossProcess 的
    inherit 语义豁免 M 维。
    """
    if in_port.stream != out_port.stream:
        return False, "S"
    if in_port.kinds or out_port.schema:
        if not (set(in_port.kinds) & set(out_port.schema)):
            return False, "K"
    if in_port.expect_sem != out_port.sem and SEM_INHERIT not in (in_port.expect_sem, out_port.sem):
        return False, "M"
    if out_port.version not in in_port.version_range and SEM_INHERIT not in (in_port.expect_sem, out_port.sem):
        return False, "V"
    return True, ""


def derive_ports(compiled, dsl=None) -> dict:
    """全图端口视图（§15.7）：每体 in/out 端口 + 生产方×订阅方端口级边。"""
    stream_map = {spec.name: spec for spec in compiled.streams}
    decls = _decl_map(compiled, dsl)
    in_ports = {}
    out_ports = {}
    bodies = {}
    for body in compiled.bodies:
        decl = decls.get(body.id) or {}
        in_list = derive_in_ports(body, stream_map, decl)
        out_list = derive_out_ports(body, stream_map, decl)
        in_ports[body.id] = {port.stream: port for port in in_list}
        out_ports[body.id] = {port.stream: port for port in out_list}
        bodies[body.id] = {
            "in": [port.to_dict() for port in in_list],
            "out": [port.to_dict() for port in out_list],
        }
    edges = []
    for spec in compiled.streams:
        name = spec.name
        for src in compiled.bodies:
            out_port = out_ports[src.id].get(name)
            if out_port is None:
                continue
            for dst in compiled.bodies:
                in_port = in_ports[dst.id].get(name)
                if in_port is None:
                    continue
                valid, dim = match_ports(out_port, in_port)
                edges.append({
                    "stream": name,
                    "from": src.id,
                    "to": dst.id,
                    "family": out_port.family,
                    "valid": bool(valid),
                    "dim": dim,
                })
    return {"bodies": bodies, "edges": edges}


# ---- E-PORT 检查（§15.5）：E-PORT-01..17（11 见 refactor 记录校验） ----
def port_issues(compiled, dsl=None) -> list:
    """端口契约检查：返回与结构 linter 同形的问题列表（均 error 级）。

    E-PORT-11 在版本切换记录侧（sdk.refactor.port_map / tools.refactor）校验，
    不在本函数产出。
    """
    stream_map = {spec.name: spec for spec in compiled.streams}
    decls = _decl_map(compiled, dsl)
    body_table = {body.id: body for body in compiled.bodies}
    issues = []
    _eport01(body_table, stream_map, decls, issues)
    _eport02(body_table, stream_map, decls, issues)
    _eport03(body_table, stream_map, decls, issues)
    _eport04(body_table, stream_map, decls, issues)
    _eport05(body_table, stream_map, decls, issues)
    _eport06(body_table, stream_map, decls, issues)
    _eport07(body_table, stream_map, decls, issues)
    _eport08(body_table, stream_map, issues)
    _eport09(body_table, stream_map, issues)
    _eport10(compiled, body_table, stream_map, issues)
    _eport12(body_table, stream_map, decls, issues)
    _eport13(body_table, stream_map, decls, issues)
    _eport14(body_table, stream_map, decls, issues)
    _eport15(body_table, stream_map, decls, issues)
    _eport16(body_table, stream_map, decls, issues)
    _eport17(compiled, body_table, stream_map, decls, dsl, issues)
    return issues


def _eport01(body_table, stream_map, decls, issues) -> None:
    """E-PORT-01 端口声明流不一致：未知流或不在本侧订阅/产出列表。"""
    for body_id in sorted(decls):
        body = body_table.get(body_id)
        if body is None:
            continue  # 折叠父等不在当前图内的声明不判
        decl = decls[body_id] or {}
        for side, names in (("in", body.subscribe), ("out", body.produce)):
            side_decls = decl.get(side)
            if not isinstance(side_decls, dict):
                continue
            for stream in sorted(side_decls):
                if stream not in stream_map:
                    issues.append(_issue(
                        "E-PORT-01", body_id, stream,
                        "声明的 %s 端口流 %s 未在图中注册" % (side, stream),
                        "核对 streams 定义或删除该端口声明",
                    ))
                elif stream not in names:
                    issues.append(_issue(
                        "E-PORT-01", body_id, stream,
                        "声明的 %s 端口流 %s 不在该统一体的 %s 列表" % (side, stream, side),
                        "让声明与 subscribe/produce 对齐",
                    ))


def _eport02(body_table, stream_map, decls, issues) -> None:
    """E-PORT-02 kind 集合与流 schema 不兼容（显式声明与 filter 结构两面）。"""
    for body_id in sorted(body_table):
        body = body_table[body_id]
        decl = decls.get(body_id) or {}
        in_decls = decl.get("in")
        if isinstance(in_decls, dict):
            for stream in sorted(in_decls):
                entry = in_decls[stream]
                kinds = entry.get("kinds") if isinstance(entry, dict) else None
                spec = stream_map.get(stream)
                if not kinds or spec is None:
                    continue
                bad = sorted(str(item) for item in kinds if str(item) not in spec.schema)
                if bad:
                    issues.append(_issue(
                        "E-PORT-02", body_id, stream,
                        "In 端口声明 kind %s 不在流 schema %s 内" % (",".join(bad), ",".join(sorted(spec.schema))),
                        "按流 schema 修正 kinds 或扩展流定义",
                    ))
        for stream, rule in sorted((getattr(body, "filters", None) or {}).items()):
            spec = stream_map.get(stream)
            if spec is None or not isinstance(rule, dict):
                continue
            bad = sorted(str(item) for item in (rule.get("kind") or []) if str(item) not in spec.schema)
            if bad:
                issues.append(_issue(
                    "E-PORT-02", body_id, stream,
                    "filter kind %s 不在流 schema %s 内" % (",".join(bad), ",".join(sorted(spec.schema))),
                    "按流 schema 修正 filter.kind",
                ))


def _eport03(body_table, stream_map, decls, issues) -> None:
    """E-PORT-03 语义不一致：显式 expect_sem 与流 semantics 不符。"""
    for body_id in sorted(decls):
        body = body_table.get(body_id)
        if body is None:
            continue
        in_decls = (decls[body_id] or {}).get("in")
        if not isinstance(in_decls, dict):
            continue
        for stream in sorted(in_decls):
            entry = in_decls[stream]
            sem = entry.get("expect_sem") if isinstance(entry, dict) else None
            if not sem:
                continue
            spec = stream_map.get(stream)
            if spec is None or str(sem) in (spec.semantics, SEM_INHERIT):
                continue
            issues.append(_issue(
                "E-PORT-03", body_id, stream,
                "In 端口显式语义 %s 与流语义 %s 不一致" % (sem, spec.semantics),
                "对齐 expect_sem 或改声明流",
            ))


def _eport04(body_table, stream_map, decls, issues) -> None:
    """E-PORT-04 版本迁移缺位：显式版本不在对端区间且无 adapter 声明。"""
    for stream in sorted(stream_map):
        out_versions = []
        in_ranges = []
        for body_id in sorted(decls):
            if body_id not in body_table:
                continue
            decl = decls[body_id] or {}
            out_entry = decl.get("out") if isinstance(decl.get("out"), dict) else None
            out_stream = (out_entry or {}).get(stream) if isinstance(out_entry, dict) else None
            if isinstance(out_stream, dict) and out_stream.get("version") is not None:
                out_versions.append((body_id, str(out_stream.get("version"))))
            in_entry = decl.get("in") if isinstance(decl.get("in"), dict) else None
            in_stream = (in_entry or {}).get(stream) if isinstance(in_entry, dict) else None
            if isinstance(in_stream, dict) and in_stream.get("version_range"):
                in_ranges.append((
                    body_id,
                    tuple(str(item) for item in in_stream.get("version_range")),
                    bool(in_stream.get("adapter")),
                ))
        for producer_id, version in out_versions:
            for consumer_id, version_range, adapter in in_ranges:
                if producer_id == consumer_id or adapter:
                    continue
                if version not in version_range:
                    issues.append(_issue(
                        "E-PORT-04", consumer_id, stream,
                        "生产方 %s 声明版本 %s 不在本体版本区间 %s 且无 adapter" % (producer_id, version, list(version_range)),
                        "补版本迁移器（adapter=true）或对齐 version_range",
                    ))


def _eport05(body_table, stream_map, decls, issues) -> None:
    """E-PORT-05 分区键错位：显式 key 与流 key 不一致且无 Sharder/Join 声明。"""
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        in_decls = (decls[body_id] or {}).get("in")
        if not isinstance(in_decls, dict):
            continue
        for stream in sorted(in_decls):
            entry = in_decls[stream]
            key = entry.get("key") if isinstance(entry, dict) else None
            if not key:
                continue
            spec = stream_map.get(stream)
            if spec is None:
                continue
            if str(key) != spec.key and not (entry.get("sharder") or entry.get("join")):
                issues.append(_issue(
                    "E-PORT-05", body_id, stream,
                    "In 端口显式 key %s 与流 key %s 不一致且无 Sharder/Join 声明" % (key, spec.key),
                    "对齐 key 或声明 sharder/join",
                ))


def _eport06(body_table, stream_map, decls, issues) -> None:
    """E-PORT-06 顺序要求不满足：显式 order_req=FIFO 落在 Causal 流。"""
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        in_decls = (decls[body_id] or {}).get("in")
        if not isinstance(in_decls, dict):
            continue
        for stream in sorted(in_decls):
            entry = in_decls[stream]
            order_req = str(entry.get("order_req") or "") if isinstance(entry, dict) else ""
            spec = stream_map.get(stream)
            if spec is None or order_req != ORDER_FIFO:
                continue
            if spec.order == ORDER_CAUSAL:
                issues.append(_issue(
                    "E-PORT-06", body_id, stream,
                    "In 端口要求 %s 但流为 %s，不可满足" % (ORDER_FIFO, ORDER_CAUSAL),
                    "放宽 order_req 或改造流为 FIFO",
                ))


def _eport07(body_table, stream_map, decls, issues) -> None:
    """E-PORT-07 不可丢端口落在可丢流：显式 droppable=false 落在 Latest 流。"""
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        in_decls = (decls[body_id] or {}).get("in")
        if not isinstance(in_decls, dict):
            continue
        for stream in sorted(in_decls):
            entry = in_decls[stream]
            spec = stream_map.get(stream)
            if spec is None or not isinstance(entry, dict):
                continue
            if entry.get("droppable") is False and spec.buffer == BUFFER_LATEST:
                issues.append(_issue(
                    "E-PORT-07", body_id, stream,
                    "不可丢 In 端口落在 Latest 可丢流 %s" % stream,
                    "改流为 Bounded 或允许 droppable",
                ))


def _eport08(body_table, stream_map, issues) -> None:
    """E-PORT-08 池接口错用（每个违规统一体一条）：

    a) 非池体订阅 pool.command；b) 池体产出 pool.command；
    c) 非池体产出 pool.snapshot / pool.sorted / pool.alert。
    """
    for body_id in sorted(body_table):
        body = body_table[body_id]
        is_pool = _is_pool_body(body)
        for stream in sorted(set(body.subscribe)):
            if stream == POOL_WRITE_STREAM and not is_pool:
                issues.append(_issue(
                    "E-PORT-08", body_id, stream,
                    "非池体订阅池写接口 %s" % stream,
                    "移除该订阅或改由池体消费",
                ))
        for stream in sorted(set(body.produce)):
            if stream == POOL_WRITE_STREAM and is_pool:
                issues.append(_issue(
                    "E-PORT-08", body_id, stream,
                    "池体不得产出池写接口 %s" % stream,
                    "删除该产出声明",
                ))
            elif stream in POOL_READ_STREAMS and not is_pool:
                issues.append(_issue(
                    "E-PORT-08", body_id, stream,
                    "非池体产出池读流 %s" % stream,
                    "池读流只能由池体产出",
                ))


def _eport09(body_table, stream_map, issues) -> None:
    """E-PORT-09 折叠调用参数不匹配：dispatch kind 不可达或子体无路由覆盖。"""
    for body_id in sorted(body_table):
        body = body_table[body_id]
        if not getattr(body, "folded", False):
            continue
        routable = set()
        for name in body.subscribe:
            spec = stream_map.get(name)
            if spec is not None:
                routable |= set(spec.schema)
        proxy = getattr(body, "timer_proxy", None) or {}
        proxy_kinds = set(proxy) | {str(info.get("kind")) for info in proxy.values()}
        routed = set()
        for rule in getattr(body, "dispatch", None) or []:
            kinds = rule.get("kinds") or []
            bad = sorted(str(item) for item in kinds
                         if str(item) not in routable and str(item) not in proxy_kinds)
            if bad:
                issues.append(_issue(
                    "E-PORT-09", body_id, "",
                    "折叠 dispatch 规则 kind %s 不可达（不在父订阅 schema ∪ 定时代理）" % ",".join(bad),
                    "修正 dispatch.kinds 或补父订阅",
                ))
            routed.add(str(rule.get("child")))
        timed = {str(info.get("child")) for info in proxy.values()}
        for child in getattr(body, "children", None) or []:
            if child.subscribe and child.id not in routed and child.id not in timed:
                issues.append(_issue(
                    "E-PORT-09", body_id, child.id,
                    "折叠子体 %s 有订阅但无 dispatch/定时路由覆盖" % child.id,
                    "补 dispatch 规则或清空子体订阅",
                ))


def _eport10(compiled, body_table, stream_map, issues) -> None:
    """E-PORT-10 消除后不等价：等价标记缺失 / 重接消费者未接 / 清空流仍有产出。"""
    records = list(getattr(compiled, "eliminations", None) or [])
    removed_ids = {str(record.get("removed")) for record in records}
    for record in records:
        removed = str(record.get("removed") or "")
        in_stream = str(record.get("in_stream") or "")
        out_stream = str(record.get("out_stream") or "")
        if record.get("equivalent") is not True:
            issues.append(_issue(
                "E-PORT-10", removed, in_stream,
                "消除记录缺少等价标记（equivalent≠True）",
                "消除必须满足 S=∅ ∧ f=forward 等价条件",
            ))
        for row in record.get("rewired") or []:
            consumer = str(row.get("body") or "")
            if consumer in removed_ids:
                continue  # 链式消除：该消费者随后也被消除
            body = body_table.get(consumer)
            if body is None or in_stream not in body.subscribe:
                issues.append(_issue(
                    "E-PORT-10", consumer, in_stream,
                    "消除记录的重接消费者未订阅 %s" % in_stream,
                    "重接消费者必须保持对 %s 的订阅" % in_stream,
                ))
        if record.get("stream_cleared") and out_stream in stream_map:
            for body_id in sorted(body_table):
                if out_stream in body_table[body_id].produce:
                    issues.append(_issue(
                        "E-PORT-10", body_id, out_stream,
                        "流 %s 声明已清空但仍有统一体产出" % out_stream,
                        "核对消除记录与产出面",
                    ))


def _eport12(body_table, stream_map, decls, issues) -> None:
    """E-PORT-12 未注册端口族：声明 family 不在注册表内。"""
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        decl = decls[body_id] or {}
        for side in ("in", "out"):
            side_decls = decl.get(side)
            if not isinstance(side_decls, dict):
                continue
            for stream in sorted(side_decls):
                entry = side_decls[stream]
                family = entry.get("family") if isinstance(entry, dict) else None
                if family and str(family) not in FAMILIES:
                    issues.append(_issue(
                        "E-PORT-12", body_id, stream,
                        "声明的端口族 %s 未注册" % family,
                        "使用注册表内的端口族或先注册新族",
                    ))


def _eport13(body_table, stream_map, decls, issues) -> None:
    """E-PORT-13 端口方向错用：统一体产出 timer.ticks 或族方向与声明侧不符。"""
    for body_id in sorted(body_table):
        body = body_table[body_id]
        if TIMER_STREAM in body.produce:
            issues.append(_issue(
                "E-PORT-13", body_id, TIMER_STREAM,
                "统一体不得产出定时流 %s（定时由定时器驱动）" % TIMER_STREAM,
                "删除该产出声明",
            ))
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        decl = decls[body_id] or {}
        in_decls = decl.get("in")
        if isinstance(in_decls, dict):
            for stream in sorted(in_decls):
                entry = in_decls[stream]
                family = FAMILIES.get(str(entry.get("family"))) if isinstance(entry, dict) else None
                if family is not None and family.direction == DIRECTION_OUT:
                    issues.append(_issue(
                        "E-PORT-13", body_id, stream,
                        "out-only 端口族 %s 不得声明为 In 端口" % family.name,
                        "改用方向匹配的端口族",
                    ))
        out_decls = decl.get("out")
        if isinstance(out_decls, dict):
            for stream in sorted(out_decls):
                entry = out_decls[stream]
                family = FAMILIES.get(str(entry.get("family"))) if isinstance(entry, dict) else None
                if family is not None and family.direction == DIRECTION_IN:
                    issues.append(_issue(
                        "E-PORT-13", body_id, stream,
                        "in-only 端口族 %s 不得声明为 Out 端口" % family.name,
                        "改用方向匹配的端口族",
                    ))


def _eport14(body_table, stream_map, decls, issues) -> None:
    """E-PORT-14 双向端口未拆：声明 direction=inout/both。"""
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        decl = decls[body_id] or {}
        for side in ("in", "out"):
            side_decls = decl.get(side)
            if not isinstance(side_decls, dict):
                continue
            for stream in sorted(side_decls):
                entry = side_decls[stream]
                direction = str(entry.get("direction") or "") if isinstance(entry, dict) else ""
                if direction in ("inout", "both"):
                    issues.append(_issue(
                        "E-PORT-14", body_id, stream,
                        "端口声明 direction=%s 未拆分为 in/out 两侧" % direction,
                        "按流方向拆成 in 与 out 两条声明",
                    ))


def _eport15(body_table, stream_map, decls, issues) -> None:
    """E-PORT-15 TimerIn 来源非定时注册（§15.2）。

    合法 TimerIn 形态两种：自带注册（timer_registrations / timer_specs，
    池体与复合体代理/展开态子体），或声明自址消费面（filter/端口声明
    subjects 非空，注册由装配层注入，如 clock.heartbeat 的心跳）。
    全量订阅 timer.ticks 且两者皆无才是违规。
    """
    for body_id in sorted(body_table):
        body = body_table[body_id]
        if TIMER_STREAM not in body.subscribe:
            continue
        if _timer_regs(body):
            continue
        rule = (getattr(body, "filters", None) or {}).get(TIMER_STREAM) or {}
        subjects = rule.get("subject") if isinstance(rule, dict) else None
        if not subjects:
            entry = ((decls.get(body_id) or {}).get("in") or {}).get(TIMER_STREAM)
            subjects = entry.get("subjects") if isinstance(entry, dict) else None
        if subjects:
            continue
        issues.append(_issue(
            "E-PORT-15", body_id, TIMER_STREAM,
            "订阅定时流 %s 但无定时注册且未声明消费面（timer_registrations/timer_specs 与 filter/端口 subjects 均空）" % TIMER_STREAM,
            "补定时注册或声明 subjects 消费面",
        ))


def _eport16(body_table, stream_map, decls, issues) -> None:
    """E-PORT-16 Observation 落在 Bounded 主路径（仅显式声明触发）。"""
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        in_decls = (decls[body_id] or {}).get("in")
        if not isinstance(in_decls, dict):
            continue
        for stream in sorted(in_decls):
            entry = in_decls[stream]
            spec = stream_map.get(stream)
            if spec is None or not isinstance(entry, dict):
                continue
            if str(entry.get("role") or "") == ROLE_OBSERVATION and spec.buffer == BUFFER_BOUNDED:
                issues.append(_issue(
                    "E-PORT-16", body_id, stream,
                    "Observation 端口落在 Bounded 主路径流 %s（背压约束下不可旁路）" % stream,
                    "改 Latest 旁路流或移除 Observation 角色",
                ))


def _eport17(compiled, body_table, stream_map, decls, dsl, issues) -> None:
    """E-PORT-17 跨进程缺边界容器：CrossProcess 声明无 DSL processes 边界。"""
    source = dsl if isinstance(dsl, dict) else (getattr(compiled, "dsl", None) or {})
    has_boundary = bool(source.get("processes"))
    if has_boundary:
        return
    for body_id in sorted(decls):
        if body_id not in body_table:
            continue
        decl = decls[body_id] or {}
        for side in ("in", "out"):
            side_decls = decl.get(side)
            if not isinstance(side_decls, dict):
                continue
            for stream in sorted(side_decls):
                entry = side_decls[stream]
                if isinstance(entry, dict) and str(entry.get("family") or "") == "CrossProcess":
                    issues.append(_issue(
                        "E-PORT-17", body_id, stream,
                        "CrossProcess 端口声明缺少 DSL processes 边界",
                        "在 DSL 顶层声明 processes 边界或改用进程内端口族",
                    ))


# ---- PortMap（§15.4）：版本切换的端口级迁移记录 ----
def _port_surface(bodies) -> dict:
    """统一体列表 → 端口面：{body_id: {"in": [...], "out": [...]}}。"""
    surface = {}
    for body in bodies:
        surface[body.id] = {
            "in": sorted(str(name) for name in body.subscribe),
            "out": sorted(str(name) for name in body.produce),
        }
    return surface


def _filter_merge(source_bodies, target_bodies) -> dict:
    """两侧 filter 规则对比：仅保留键集有差异的流。"""
    def side_map(bodies):
        out = {}
        for body in bodies:
            for stream, rule in sorted((getattr(body, "filters", None) or {}).items()):
                if isinstance(rule, dict) and rule:
                    out.setdefault(str(stream), {})[body.id] = sorted(str(key) for key in rule)
        return out

    left = side_map(source_bodies)
    right = side_map(target_bodies)
    merge = {}
    for stream in sorted(set(left) | set(right)):
        if left.get(stream) != right.get(stream):
            merge[stream] = {"source": left.get(stream) or {}, "target": right.get(stream) or {}}
    return merge


def _version_migration(before, after) -> dict:
    """端口成员迁移：in/out 端口归属发生变化的流（默认 version=1）。"""
    streams = set()
    for surface in (before, after):
        for entry in surface.values():
            streams |= set(entry["in"]) | set(entry["out"])
    moved = {}
    for stream in sorted(streams):
        src_in = sorted(bid for bid, entry in before.items() if stream in entry["in"])
        dst_in = sorted(bid for bid, entry in after.items() if stream in entry["in"])
        src_out = sorted(bid for bid, entry in before.items() if stream in entry["out"])
        dst_out = sorted(bid for bid, entry in after.items() if stream in entry["out"])
        if (src_in, src_out) != (dst_in, dst_out):
            moved[stream] = {
                "in": {"from": src_in, "to": dst_in},
                "out": {"from": src_out, "to": dst_out},
                "default_version": "1",
            }
    return moved


def _snapshot_boundary(source_bodies, target_bodies) -> dict:
    """快照边界：两侧复合体（多 part）与叶子（单 part）的归属。"""
    def side(bodies):
        return {
            "composite_parts": sorted(body.id for body in bodies if isinstance(body, CompositeBody)),
            "leaf_parts": sorted(body.id for body in bodies if not isinstance(body, CompositeBody)),
        }

    return {
        "source": side(source_bodies),
        "target": side(target_bodies),
        "note": "折叠态子体快照位于父 state.children；展开态子体为独立 part",
    }


def _replay_compatibility(before, after) -> dict:
    """重放兼容性：生产者集合不变的流可原流重放，变更流需语义评估。"""
    streams = set()
    for surface in (before, after):
        for entry in surface.values():
            streams |= set(entry["in"]) | set(entry["out"])
    stable = []
    risky = []
    for stream in sorted(streams):
        src_out = {bid for bid, entry in before.items() if stream in entry["out"]}
        dst_out = {bid for bid, entry in after.items() if stream in entry["out"]}
        (stable if src_out == dst_out else risky).append(stream)
    return {
        "stable_producers": stable,
        "producer_changed": risky,
        "policy": "生产者集合不变的流可按原流重放；变更流需经版本切换语义评估",
    }


def port_map(source_bodies, target_bodies, action="") -> dict:
    """版本切换的端口迁移记录（§15.4）：六字段纯推导，不抛错。

    from/to 为两侧端口面；filter_merge / version_migration /
    snapshot_boundary / replay_compatibility 为四个专项视图。
    action 仅随记录透传上下文，不参与推导。
    """
    source_bodies = list(source_bodies or [])
    target_bodies = list(target_bodies or [])
    before = _port_surface(source_bodies)
    after = _port_surface(target_bodies)
    return {
        "from": before,
        "to": after,
        "filter_merge": _filter_merge(source_bodies, target_bodies),
        "version_migration": _version_migration(before, after),
        "snapshot_boundary": _snapshot_boundary(source_bodies, target_bodies),
        "replay_compatibility": _replay_compatibility(before, after),
    }


PORT_MAP_KEYS = (
    "from",
    "to",
    "filter_merge",
    "version_migration",
    "snapshot_boundary",
    "replay_compatibility",
)


def validate_port_map(entry) -> tuple:
    """校验端口迁移记录六字段完整（E-PORT-11）：返回 (是否通过, 说明)。"""
    if not isinstance(entry, dict):
        return False, "port_map 必须是 dict"
    for key in PORT_MAP_KEYS:
        if key not in entry:
            return False, "port_map 缺少字段: %s" % key
    return True, ""


# ---- 图端口视图（§15.6）：/api/graph 的 ports 键 ----
def graph_port_view(compiled, dsl=None) -> dict:
    """给 System.graph() 的端口视图：端口表 + 端口边 + 族表 + A-I 分组（缺口 10）+ 问题清单。"""
    ports = derive_ports(compiled, dsl)
    issues = port_issues(compiled, dsl)
    return {
        "bodies": ports["bodies"],
        "edges": ports["edges"],
        "families": {name: family.to_dict() for name, family in FAMILIES.items()},
        "groups": dict(FAMILY_GROUPS),
        "issues": issues,
        "summary": {
            "families": len(FAMILIES),
            "edges": len(ports["edges"]),
            "issues": len(issues),
        },
    }


# ---- 函数四族注册表视图（任务 17 缺口 8b，S22/VU-22 F 半）：/api/graph 的 formulas 键 ----
def formula_registry_view() -> dict:
    """函数四族注册表：代表函数行号运行时反射（formulas 按 §13.5 无运行时注册表，此处静态声明）。"""
    import formulas.family_a as _fa
    import formulas.family_b as _fb
    import formulas.family_c as _fc
    import formulas.family_d as _fd

    modules = {"family_a": _fa, "family_b": _fb, "family_c": _fc, "family_d": _fd}
    families = []
    total = 0
    for spec in FORMULA_FAMILIES:
        module = modules[spec["key"]]
        functions = []
        for item in spec["functions"]:
            fn = getattr(module, item["name"], None)
            if fn is None:
                raise ValueError("FORMULA_FAMILIES 声明了不存在的函数: %s.%s" % (spec["key"], item["name"]))
            line = int(getattr(getattr(fn, "__code__", None), "co_firstlineno", 0))
            functions.append({
                "name": item["name"],
                "line": line,
                "anchor": "%s:%d" % (spec["module"], line),
                "desc": item["desc"],
            })
        families.append({
            "key": spec["key"],
            "name": spec["name"],
            "module": spec["module"],
            "desc": spec["desc"],
            "functions": functions,
        })
        total += len(functions)
    return {
        "families": families,
        "summary": {"families": len(families), "functions": total},
    }
