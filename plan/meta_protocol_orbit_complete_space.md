# 元协议：统一体约束完备空间（Orbital Constraint Space）

> 定位：协议的协议（Meta-Protocol）。  
> 目标：设计一套严密但可更换的协议，使得**完成协议的功能 = 自然文档所有要求自然得到满足**。  
> 系统分解为：**最小单元（协议原子）** + **约束规则的完备空间（轨道壳层）**。  
> 暗涵：黄金级数加法、八卦迭代乘法、原子电子分布与元素性质关系。  
> 表达形式：元驱动 / 表驱动 / bit 位掩码，三者等价，可相互替换。  
> 本文档填满 K/L/M/N 四壳层全部 60 个轨道电子，对应 `docs/` 全部 23 个文档（v0.7 → v18.0）的全部强制条款。

---

## 0. 核心命题

| 命题 | 内容 |
|------|------|
| C1 | 自然文档中的每一条强制规则、禁止项、验收标准、F-*/V-*/N-*/R-*/I-* 条款，都有且仅有一个**协议原子**占据唯一轨道。 |
| C2 | 所有协议原子填入壳层空间后，若壳层电子分布合法，则自然文档全部要求自动满足；反之亦然。 |
| C3 | 协议严密（bit 位掩码 + 壳层容量 + 谓词断言），但可更换（更换协议表即更换协议，元统一体零改动）。 |
| C4 | 增长遵循黄金级数加法；组合遵循八卦迭代乘法；结构契合原子电子分布原理。 |

形式化等价：

```
完成协议的功能
  ⟺ ∀轨道 t ∈ 壳层空间：电子分布(t) 合法
  ⟺ ∀协议原子 a：predicate(a) 成立
  ⟺ 自然文档所有强制要求满足
```

---

## 1. 壳层空间总图（60 轨道）

| 壳层 | n | 符号 | 亚层 | 轨道 | 容量 | 填充状态 | 名称 | 约束硬度 |
|------|---|------|------|------|------|----------|------|----------|
| K | 1 | K壳 | 1s | 1s↑, 1s↓ | 2 | ✅ 满 | 引擎核 | 极硬（架构错误不可恢复） |
| L | 2 | L壳 | 2s, 2p | 2s↑, 2s↓, 2p×6 | 8 | ✅ 满 | 统一体骨 | 硬（结构性错误） |
| M | 3 | M壳 | 3s, 3p, 3d | 3s×2, 3p×6, 3d×10 | 18 | ✅ 满 | 模块开关/运行时 | 中（CI 阻断，可回滚） |
| N | 4 | N壳 | 4s, 4p, 4d, 4f | 4s×2, 4p×6, 4d×10, 4f×14 | 32 | ✅ 满 | 配置资源/界面/测试/生成 | 软（配置/评审层面） |

**总计：60 / 60 轨道全部填满。**

---

## 2. 最小单元：协议原子（Protocol Atom）结构

```
ProtocolAtom {
  id:          PA-{domain}-{nn}        // 例如 PA-ENG-01
  domain:      ENG | STR | OP | POOL | VIS | NON | RISK | CI | UI | TEST | GEN | LOCK | META | HEX | GOLD | DOC | DEL
  shell:       ℕ                       // 壳层主量子数 1-4
  subshell:    {s, p, d, f}            // 角量子数 l
  orbital:     ℕ                       // 磁量子数 m（轨道编号，同亚层内唯一）
  spin:        {up, down}              // 自旋，对应启用/禁用或阴阳
  bit_mask:    uint64                  // 第 i 位（0-59），对应第 i 个轨道
  predicate:   (system_state) → bool   // 约束谓词（元驱动表达）
  verify:      (evidence) → pass/fail  // 验证方法（CI / linter / 运行时断言）
  golden_w:    float                   // 黄金权重 φ^shell
  hexagram:    uint3 (0..7)            // 八卦爻位（3-bit），用于迭代乘法
  doc_refs:    [string]                // 对应自然文档条款
  priority:    {hard, medium, soft}    // 违反后果等级
}
```

**bit_mask 分配**：轨道索引 `i = 0..59`，bit_mask = `1 << i`。第 0 位对应 K 壳 1s↑，第 59 位对应 N 壳 4f↓(6)。

---

## 3. K 壳 n=1：引擎核（1s²，容量 2 / 2，已满）

K 壳是系统的“宪法”，两个轨道不可违反，违反即架构根本错误。

### 3.1 轨道 1s↑（索引 0）

| 字段 | 值 |
|------|-----|
| id | PA-ENG-01 |
| domain | ENG |
| shell | 1 |
| subshell | s |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 0` = `0b000...0001` |
| predicate | `engine.count == 1` 且 `engine.five_tasks_only()` |
| verify | CI R6：引擎核心 diff 为空；代码扫描确认只有一个引擎实例 |
| golden_w | φ¹ ≈ 1.618 |
| hexagram | 0b111 (乾，三阳) |
| doc_refs | ["F-ENG-01", "I1", "A2", "R5"] |
| 含义 | 系统只有一个引擎、一个事件循环、一个统一体签名；引擎只做 5 件事（投递/背压/字节级快照/图版本切换/唯一定时器） |

### 3.2 轨道 1s↓（索引 1）

| 字段 | 值 |
|------|-----|
| id | PA-ENG-02 |
| domain | ENG |
| shell | 1 |
| subshell | s |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 1` = `0b000...0010` |
| predicate | `∀b ∈ Bodies: signature(fn_b) == (S × E) → (S × E)` 且无第二签名 |
| verify | CI：所有 Body 签名一致性检查；引擎调用点不按 kind/role 分派 |
| golden_w | φ¹ ≈ 1.618 |
| hexagram | 0b000 (坤，三阴) |
| doc_refs | ["F-ENG-02", "I2", "F-OP-12", "v1.4 §2.5"] |
| 含义 | 统一体签名唯一，无第二签名、无例外；引擎不解析 state 内容 |

---

## 4. L 壳 n=2：统一体骨（2s² + 2p⁶，容量 8 / 8，已满）

L 壳对应 8 个固定协议 FP1–FP8，2s 占 2 个，2p 占 6 个，刚好填满 8 个轨道。

### 4.1 2s 亚层（l=0，单一约束）

#### 轨道 2s↑（索引 2）—— FP1 身份

| 字段 | 值 |
|------|-----|
| id | PA-FP1 |
| domain | OP |
| shell | 2 |
| subshell | s |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 2` |
| predicate | `body.id ≠ ∅ && body.role ≠ ∅ && body.version ≠ ∅`（身份不可为空） |
| verify | BodyDefinition schema 校验；id 全局唯一 |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b111 (乾) |
| doc_refs | ["v10.0 FP1", "v1.4 §2.1", "F-OP-01"] |

#### 轨道 2s↓（索引 3）—— FP2 契约

| 字段 | 值 |
|------|-----|
| id | PA-FP2 |
| domain | OP |
| shell | 2 |
| subshell | s |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 3` |
| predicate | `body.contract.fnRef` 存在 且 `signature == (S × E) → (S × E)` |
| verify | 引擎调用入口检查；空实现返回 `(state, [])` |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b000 (坤) |
| doc_refs | ["v10.0 FP2", "v1.4 §2.4/2.5", "F-OP-12"] |

### 4.2 2p 亚层（l=1，三元约束，6 轨道）

#### 轨道 2p↑(1)（索引 4）—— FP3 状态

| 字段 | 值 |
|------|-----|
| id | PA-FP3 |
| domain | OP |
| shell | 2 |
| subshell | p |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 4` |
| predicate | `body.state` 为六槽 `⟨L,E,C,B,S,V⟩` 或空；槽固定不增减 |
| verify | 六槽结构校验；引擎不解析 state 内容（I5） |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b010 (屯) |
| doc_refs | ["v10.0 FP3", "v1.4 §2.2/3.1", "I5"] |

#### 轨道 2p↓(1)（索引 5）—— FP4 订阅

| 字段 | 值 |
|------|-----|
| id | PA-FP4 |
| domain | OP |
| shell | 2 |
| subshell | p |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 5` |
| predicate | `body.subscribe` 为流集合；跨体只经事件流，禁止共享可变状态 |
| verify | 订阅表校验；无跨体直接读写 L/E/S/V 槽 |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b100 (蒙) |
| doc_refs | ["v10.0 FP4", "F-OP-16", "R1/R2"] |

#### 轨道 2p↑(2)（索引 6）—— FP5 产出

| 字段 | 值 |
|------|-----|
| id | PA-FP5 |
| domain | OP |
| shell | 2 |
| subshell | p |
| orbital | 1 |
| spin | up |
| bit_mask | `1 << 6` |
| predicate | `body.produce` 为声明的流集合；不产出未声明的流 |
| verify | 产出端口与 declare 一致；linter E-PORT-06 |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b001 (需) |
| doc_refs | ["v10.0 FP5", "F-OP-23", "v1.4 §4.5"] |

#### 轨道 2p↓(2)（索引 7）—— FP6 定时

| 字段 | 值 |
|------|-----|
| id | PA-FP6 |
| domain | OP |
| shell | 2 |
| subshell | p |
| orbital | 1 |
| spin | down |
| bit_mask | `1 << 7` |
| predicate | `body.timers` 注册 `(body_id, kind, interval, end_time)`；触发先续订再发布；不返回 next_trigger |
| verify | 定时器堆单一；续订日志顺序正确；T-类调试面板可见 |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b101 (訟) |
| doc_refs | ["v10.0 FP6", "F-ENG-15", "R3", "v1.4 §8"] |

#### 轨道 2p↑(3)（索引 8）—— FP7 描述

| 字段 | 值 |
|------|-----|
| id | PA-FP7 |
| domain | OP |
| shell | 2 |
| subshell | p |
| orbital | 1 |
| spin | up |
| bit_mask | `1 << 8` |
| predicate | `body.describe` 包含 paramSchema/inputSchema/outputSchema/editorHint；设计器可渲染 |
| verify | FP7 描述结构校验；设计器表单可生成 |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b011 (师) |
| doc_refs | ["v10.0 FP7", "v1.4 §15.2", "16.12"] |

#### 轨道 2p↓(3)（索引 9）—— FP8 自测

| 字段 | 值 |
|------|-----|
| id | PA-FP8 |
| domain | OP |
| shell | 2 |
| subshell | p |
| orbital | 1 |
| spin | down |
| bit_mask | `1 << 9` |
| predicate | `body.selftest` 至少包含 contract/snapshot/property 一类测试 |
| verify | FP8 自测用例存在；元测试统一体可测试本测试体 |
| golden_w | φ² ≈ 2.618 |
| hexagram | 0b110 (比) |
| doc_refs | ["v10.0 FP8", "v13.0 V1/V10", "v1.4 §1.2"] |

---

## 5. M 壳 n=3：模块开关与运行时约束（3s² + 3p⁶ + 3d¹⁰，容量 18 / 18，已满）

### 5.1 3s 亚层（l=0，容量 2）

#### 轨道 3s↑（索引 10）—— PA-MOD-01：11 模块开关零成本

| 字段 | 值 |
|------|-----|
| id | PA-MOD-01 |
| domain | MOD |
| shell | 3 |
| subshell | s |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 10` |
| predicate | `∀m ∈ {subscribe,produce,timers,children,snapshot,migration,observe,view,ui,persist,control}: open/off 编译期决定，关闭即零运行时开销` |
| verify | CI：关闭模块的代码不出现在产物中；运行时无对应字段 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b111 |
| doc_refs | ["v4.0 §3", "F-OP-17", "N-11", "v1.4 §11"] |

#### 轨道 3s↓（索引 11）—— PA-TMR-01：唯一定时器先续订再发布

| 字段 | 值 |
|------|-----|
| id | PA-TMR-01 |
| domain | TMR |
| shell | 3 |
| subshell | s |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 11` |
| predicate | `timer.renew_before_publish == true` 且 `!timer.waits_for_result` 且 `!body.returns_next_trigger` |
| verify | TimerHeap 续订日志顺序为“续订 → 发布”；T-类面板可见 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-ENG-15", "R3", "v1.4 §8.3/8.5", "N-27/N-28"] |

### 5.2 3p 亚层（l=1，容量 6）

#### 轨道 3p↑(1)（索引 12）—— PA-OP-16：跨体只经事件流/禁止共享可变状态

| 字段 | 值 |
|------|-----|
| id | PA-OP-16 |
| domain | OP |
| shell | 3 |
| subshell | p |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 12` |
| predicate | `∀b1,b2: b1→b2 iff ∃s ∈ prod_b1 ∩ sub_b2`；禁止跨体直接读写 L/E/S/V |
| verify | linter E-PORT-08；删除检验（删任一顶层体，其余仍运行） |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b111 |
| doc_refs | ["F-OP-16", "R1", "R2", "I9", "I10", "v1.4 §4.4"] |

#### 轨道 3p↓(1)（索引 13）—— PA-OP-13：引擎无角色/类型分派

| 字段 | 值 |
|------|-----|
| id | PA-OP-13 |
| domain | ENG |
| shell | 3 |
| subshell | p |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 13` |
| predicate | `engine.has_no_switch_on(kind, role)`；引擎循环内无按类型分支 |
| verify | 引擎代码扫描：无 `switch(kind)` / `switch(role)`；F-ENG-03/F-ENG-10 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-ENG-03", "F-ENG-10", "I4", "R5", "v1.4 §2.4"] |

#### 轨道 3p↑(2)（索引 14）—— PA-OP-29：折叠/展开是粒度选择

| 字段 | 值 |
|------|-----|
| id | PA-OP-29 |
| domain | OP |
| shell | 3 |
| subshell | p |
| orbital | 1 |
| spin | up |
| bit_mask | `1 << 14` |
| predicate | `fold(body) ≡ unfold(body)` 对外部行为等价；不引入第二套节点类型或引擎 |
| verify | 折叠/展开等价性测试；VU-02/VU-06 可视化验收 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b010 |
| doc_refs | ["F-OP-29", "N-24", "v1.4 §7", "V-CORE-13"] |

#### 轨道 3p↓(2)（索引 15）—— PA-OP-22：状态更新固定原语

| 字段 | 值 |
|------|-----|
| id | PA-OP-22 |
| domain | OP |
| shell | 3 |
| subshell | p |
| orbital | 1 |
| spin | down |
| bit_mask | `1 << 15` |
| predicate | 状态更新只能调用 `put/apply_delta/remove/upsert/transition`；禁止自造合并规则 |
| verify | 算段原语调用扫描；U-类 SixSlotViewer 变更来源可追溯 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-OP-22", "v1.4 §5.1/5.6", "17.3"] |

#### 轨道 3p↑(3)（索引 16）—— PA-POOL-30：池读写分离

| 字段 | 值 |
|------|-----|
| id | PA-POOL-30 |
| domain | POOL |
| shell | 3 |
| subshell | p |
| orbital | 2 |
| spin | up |
| bit_mask | `1 << 16` |
| predicate | 池读接口多对多（PoolEvent 订阅）；池写接口单一入口（PoolCommand）；多写者经同一流汇入 |
| verify | PoolWrite 端口单一入口校验（E-PORT-08）；PoolCommand 应用顺序一致 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b100 |
| doc_refs | ["F-OP-30", "F-POOL-15", "v1.4 §3.4.4/10.4"] |

#### 轨道 3p↓(3)（索引 17）—— PA-LIFE-27：生命周期状态机定义在 E 槽

| 字段 | 值 |
|------|-----|
| id | PA-LIFE-27 |
| domain | POOL |
| shell | 3 |
| subshell | p |
| orbital | 2 |
| spin | down |
| bit_mask | `1 << 17` |
| predicate | 池角色的 M_b = ⟨Φ,A,→,φ₀,Φ_F⟩ 定义在 E 槽 schema 内；由 TimerEvent 驱动；业务激活不影响 |
| verify | E 槽阶段分布与 transition 记录一致；业务节点静默时池生命周期仍推进 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-OP-27", "F-POOL-11/12", "N-21", "v1.4 §3.2"] |

### 5.3 3d 亚层（l=2，容量 10）

#### 轨道 3d↑(1)（索引 18）—— PA-ENG-23：树形快照按 body_id 字节级

| 字段 | 值 |
|------|-----|
| id | PA-ENG-23 |
| domain | ENG |
| shell | 3 |
| subshell | d |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 18` |
| predicate | `snapshot` 按 `body_id` 独立存取；引擎不解析六槽内容 |
| verify | 快照面板 body_id 级大小；字节级恢复一致 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b111 |
| doc_refs | ["F-ENG-23", "I5", "I7", "v1.4 §3.6/11.8"] |

#### 轨道 3d↓(1)（索引 19）—— PA-ENG-24：定时器堆无业务状态，不快照

| 字段 | 值 |
|------|-----|
| id | PA-ENG-24 |
| domain | ENG |
| shell | 3 |
| subshell | d |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 19` |
| predicate | 定时器堆不参与快照；回放靠重放 TimerEvent 或重建注册堆 |
| verify | F-BT-12；回放确定性等价；N-30 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-ENG-24", "N-30", "v1.4 §8.7"] |

#### 轨道 3d↑(2)（索引 20）—— PA-ENG-25：无每体独立定时器

| 字段 | 值 |
|------|-----|
| id | PA-ENG-25 |
| domain | ENG |
| shell | 3 |
| subshell | d |
| orbital | 1 |
| spin | up |
| bit_mask | `1 << 20` |
| predicate | 单一定时器堆；无“每体独立定时器”或“查询所有 next_trigger”机制 |
| verify | F-ENG-25；定时器唯一性检查 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b010 |
| doc_refs | ["F-ENG-25", "N-27", "v1.4 §8.5"] |

#### 轨道 3d↓(2)（索引 21）—— PA-NON-01：确定性

| 字段 | 值 |
|------|-----|
| id | PA-NON-01 |
| domain | NON |
| shell | 3 |
| subshell | d |
| orbital | 1 |
| spin | down |
| bit_mask | `1 << 21` |
| predicate | 同输入 + 同图版本 + 同池快照 → 同输出；Replay ≡ Exec |
| verify | 回放字节一致测试；R10 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["N-01", "I13", "v4.0", "R10"] |

#### 轨道 3d↑(3)（索引 22）—— PA-STR-02：有界队列与背压

| 字段 | 值 |
|------|-----|
| id | PA-STR-02 |
| domain | STR |
| shell | 3 |
| subshell | d |
| orbital | 2 |
| spin | up |
| bit_mask | `1 << 22` |
| predicate | `∀stream: |Q| ≤ cap`；背压反向传导，不波及其他流 |
| verify | 队列水位不无界增长；A0-2；N-04 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b111 |
| doc_refs | ["F-STR-02/03", "I14", "v1.4 §12.3"] |

#### 轨道 3d↓(3)（索引 23）—— PA-STR-04：行情可丢弃/订单不可

| 字段 | 值 |
|------|-----|
| id | PA-STR-04 |
| domain | STR |
| shell | 3 |
| subshell | d |
| orbital | 2 |
| spin | down |
| bit_mask | `1 << 23` |
| predicate | 行情旧快照可丢弃；订单/成交不可丢失；不可丢端口不配置可丢弃策略 |
| verify | E-PORT-07；F-STR-04 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-STR-04", "v1.4 §12.2.3"] |

#### 轨道 3d↑(4)（索引 24）—— PA-DYN-11：动态机制不进引擎

| 字段 | 值 |
|------|-----|
| id | PA-DYN-11 |
| domain | DYN |
| shell | 3 |
| subshell | d |
| orbital | 3 |
| spin | up |
| bit_mask | `1 << 24` |
| predicate | 所有动态机制（热点/场/反馈/惯性/折叠）表达为体/事件/SDK；引擎零内建 |
| verify | 引擎代码中无对具体事件 kind 的判断；F-ENG-10 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b100 |
| doc_refs | ["F-DYN-11", "v0.7 §4.9", "F-ENG-10"] |

#### 轨道 3d↓(4)（索引 25）—— PA-ENG-18：新增实体不改引擎

| 字段 | 值 |
|------|-----|
| id | PA-ENG-18 |
| domain | ENG |
| shell | 3 |
| subshell | d |
| orbital | 3 |
| spin | down |
| bit_mask | `1 << 25` |
| predicate | 新增实体类型/状态原语/载荷语义/体形态，不修改引擎代码 |
| verify | 引擎核心 diff 为空；R6 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-ENG-18", "N-11", "v1.4 §14"] |

#### 轨道 3d↑(5)（索引 26）—— PA-OP-14：编译期执行计划

| 字段 | 值 |
|------|-----|
| id | PA-OP-14 |
| domain | OP |
| shell | 3 |
| subshell | d |
| orbital | 4 |
| spin | up |
| bit_mask | `1 << 26` |
| predicate | 执行计划在编译期生成；运行时只执行，不判断顺序 |
| verify | F-OP-17/F-ENG-06；B 槽预展开为固定跳转表 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b111 |
| doc_refs | ["F-OP-17", "F-ENG-06", "v1.4 §11.4/10.2"] |

#### 轨道 3d↓(5)（索引 27）—— PA-RISK-01：风控拦截可审计

| 字段 | 值 |
|------|-----|
| id | PA-RISK-01 |
| domain | RISK |
| shell | 3 |
| subshell | d |
| orbital | 4 |
| spin | down |
| bit_mask | `1 << 27` |
| predicate | 风控拦截事件可审计到事件级；审计时间线可追溯 |
| verify | A6-4；E-类 EventTracer 拦截链可见 |
| golden_w | φ³ ≈ 4.236 |
| hexagram | 0b000 |
| doc_refs | ["F-RISK-03", "N-06", "v13.0 V17"] |

---

## 6. N 壳 n=4：配置资源/界面/测试/生成（4s² + 4p⁶ + 4d¹⁰ + 4f¹⁴，容量 32 / 32，已满）

### 6.1 4s 亚层（l=0，容量 2）

#### 轨道 4s↑（索引 28）—— PA-CFG-01：定义即数据/单一事实源

| 字段 | 值 |
|------|-----|
| id | PA-CFG-01 |
| domain | CFG |
| shell | 4 |
| subshell | s |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 28` |
| predicate | `BodyDefinition` 是结构化数据（YAML/JSON）；可 schema 校验、可 diff、可版本化 |
| verify | 定义 schema 校验；定义库目录结构合规 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v5.0 P1/P2", "v7.0", "v9.0 §2.2"] |

#### 轨道 4s↓（索引 29）—— PA-GEN-01：元统一体唯一手写实体

| 字段 | 值 |
|------|-----|
| id | PA-GEN-01 |
| domain | GEN |
| shell | 4 |
| subshell | s |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 29` |
| predicate | 代码库中只有一个手写体骨架（元统一体）；其他体由它生成 |
| verify | S1：代码库扫描仅 1 个手写骨架；S2：L3 无手写定义 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v7.0 S1", "v12.0 A5", "v9.0 V1"] |

### 6.2 4p 亚层（l=1，容量 6）

#### 轨道 4p↑(1)（索引 30）—— PA-UI-01：ui 字段必填

| 字段 | 值 |
|------|-----|
| id | PA-UI-01 |
| domain | UI |
| shell | 4 |
| subshell | p |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 30` |
| predicate | `body.ui` 非空；不填 ui 不生成；模板体有 ui 才能继承 |
| verify | v17.0 V8/V9；生成失败时拒绝 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v17.0 V8/V9", "v18.0 V1"] |

#### 轨道 4p↓(1)（索引 31）—— PA-UI-02：功能字段与 ui 元素一一对应

| 字段 | 值 |
|------|-----|
| id | PA-UI-02 |
| domain | UI |
| shell | 4 |
| subshell | p |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 31` |
| predicate | 每个功能字段（subscribe/produce/fn/state/timer/children）在 ui 有对应位置；缺一不可 |
| verify | v17.0 V4/V5/V10 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v17.0 V4/V5", "v18.0 V5"] |

#### 轨道 4p↑(2)（索引 32）—— PA-VIS-01：一个视图显示所有关系

| 字段 | 值 |
|------|-----|
| id | PA-VIS-01 |
| domain | VIS |
| shell | 4 |
| subshell | p |
| orbital | 1 |
| spin | up |
| bit_mask | `1 << 32` |
| predicate | 单一视图同时显示体、池角色、股票、流关系；无第二套视图 |
| verify | V-CORE-01；VU-01；11 列布局完整 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b100 |
| doc_refs | ["V-CORE-01", "v16.0 V1", "v0.7 §6.1"] |

#### 轨道 4p↓(2)（索引 33）—— PA-VIS-13：折叠展开同一卡片语法

| 字段 | 值 |
|------|-----|
| id | PA-VIS-13 |
| domain | VIS |
| shell | 4 |
| subshell | p |
| orbital | 1 |
| spin | down |
| bit_mask | `1 << 33` |
| predicate | 折叠/展开/提升/降合是同一卡片语法的粒度变化；不新增图形语法 |
| verify | VU-06；无专用图形体系 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["V-CORE-13", "v16.0 V2", "V-NO-17"] |

#### 轨道 4p↑(3)（索引 34）—— PA-TEST-01：测试体 8 协议

| 字段 | 值 |
|------|-----|
| id | PA-TEST-01 |
| domain | TEST |
| shell | 4 |
| subshell | p |
| orbital | 2 |
| spin | up |
| bit_mask | `1 << 34` |
| predicate | 测试体与被测体同构，具有 8 个固定协议 FP1–FP8 |
| verify | v13.0 V1；测试体 8 协议填充 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v13.0 V1", "v10.0 FP1-FP8"] |

#### 轨道 4p↓(3)（索引 35）—— PA-TEST-03：5 层测试能力齐全

| 字段 | 值 |
|------|-----|
| id | PA-TEST-03 |
| domain | TEST |
| shell | 4 |
| subshell | p |
| orbital | 2 |
| spin | down |
| bit_mask | `1 << 35` |
| predicate | L1 黑盒/L2 镜像/L3 注入/L4 白盒/L5 时间旅行 5 层能力齐全 |
| verify | V-TEST-01；5 层测试产物可演示 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v13.0 V3", "2.1 五层测试"] |

### 6.3 4d 亚层（l=2，容量 10）

#### 轨道 4d↑(1)（索引 36）—— PA-GEN-02：产物不可手改/哈希锁定

| 字段 | 值 |
|------|-----|
| id | PA-GEN-02 |
| domain | GEN |
| shell | 4 |
| subshell | d |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 36` |
| predicate | 产物带 GENERATED 标记 + sha256 哈希头；CI 重新生成比对一致 |
| verify | R2；预提交钩子拦截手改 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v5.0 P4", "v14.0 L2", "R2"] |

#### 轨道 4d↓(1)（索引 37）—— PA-AI-01：AI 只改配置不碰代码

| 字段 | 值 |
|------|-----|
| id | PA-AI-01 |
| domain | AI |
| shell | 4 |
| subshell | d |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 37` |
| predicate | AI 产出 BodySpec/OperatorResource/模板，不直接写产物代码；白名单工具 |
| verify | v15.0 V1；AI 五层门禁链完整 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v15.0 V1", "v14.0 4.1 AI 门禁"] |

#### 轨道 4d↑(2)（索引 38）—— PA-CI-01：CI 门禁 R1–R12 全过

| 字段 | 值 |
|------|-----|
| id | PA-CI-01 |
| domain | CI |
| shell | 4 |
| subshell | d |
| orbital | 1 |
| spin | up |
| bit_mask | `1 << 38` |
| predicate | 12 条 CI 规则全部通过；任一失败即阻断 |
| verify | v12.0 CI 规则表；CI 报告 100% |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v12.0 CI 门禁", "v14.0 L5", "R1-R12"] |

#### 轨道 4d↓(2)（索引 39）—— PA-LOCK-01：五层互锁齐全

| 字段 | 值 |
|------|-----|
| id | PA-LOCK-01 |
| domain | LOCK |
| shell | 4 |
| subshell | d |
| orbital | 1 |
| spin | down |
| bit_mask | `1 << 39` |
| predicate | L1 编译/L2 链接/L3 测试/L4 运行/L5 审查五层互锁全部存在 |
| verify | v14.0 V1/V11；任何局部修改至少触发一层失败 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v14.0 V1", "2.1 五层互锁"] |

#### 轨道 4d↑(3)（索引 40）—— PA-SEED-01：种子核心 ≤ 800 行

| 字段 | 值 |
|------|-----|
| id | PA-SEED-01 |
| domain | META |
| shell | 4 |
| subshell | d |
| orbital | 2 |
| spin | up |
| bit_mask | `1 << 40` |
| predicate | 种子核心行数 ≤ 800（不含注释/测试）；能自举即冻结 |
| verify | 工具行数统计；S0 退出条件 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v8.0 §0.2", "v9.0 §1.3", "T0 退出条件"] |

#### 轨道 4d↓(3)（索引 41）—— PA-META-01：元统一体 ≤ 660 行

| 字段 | 值 |
|------|-----|
| id | PA-META-01 |
| domain | META |
| shell | 4 |
| subshell | d |
| orbital | 2 |
| spin | down |
| bit_mask | `1 << 41` |
| predicate | 元统一体代码行数 ≤ 660；不因新增业务增长 |
| verify | v10.0 F7；CI R7/R8 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v10.0 F7", "v9.0 §1.3", "R7/R8"] |

#### 轨道 4d↑(4)（索引 42）—— PA-RES-01：资源库四类/统一结构

| 字段 | 值 |
|------|-----|
| id | PA-RES-01 |
| domain | RES |
| shell | 4 |
| subshell | d |
| orbital | 3 |
| spin | up |
| bit_mask | `1 << 42` |
| predicate | 算子/模板/schema/流契约/规则库有统一 Resource 结构；元统一体只依赖结构 |
| verify | v9.0 §2.2/2.3；V7 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b100 |
| doc_refs | ["v9.0 §2.2", "v10.0 ResourceProtocol"] |

#### 轨道 4d↓(4)（索引 43）—— PA-BODY-01：BodySpec 三层/只引用不内联

| 字段 | 值 |
|------|-----|
| id | PA-BODY-01 |
| domain | BODY |
| shell | 4 |
| subshell | d |
| orbital | 3 |
| spin | down |
| bit_mask | `1 << 43` |
| predicate | BodySpec 只引用资源、只声明组合、只含数据；禁止内联实现 |
| verify | v9.0 §3.3 R1-R3；linter 拦截内联 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v9.0 §3.2/3.3", "R1-R3"] |

#### 轨道 4d↑(5)（索引 44）—— PA-BT-01：回测实盘同构

| 字段 | 值 |
|------|-----|
| id | PA-BT-01 |
| domain | BT |
| shell | 4 |
| subshell | d |
| orbital | 4 |
| spin | up |
| bit_mask | `1 << 44` |
| predicate | 同一份体图代码，回测与实盘同构；只换时间源与执行适配器 |
| verify | F-BT-01；回测/实盘定时序列一致 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["F-BT-01", "N-18", "v1.4 §8.9"] |

#### 轨道 4d↓(5)（索引 45）—— PA-TMR-08：定时序列一致

| 字段 | 值 |
|------|-----|
| id | PA-TMR-08 |
| domain | TMR |
| shell | 4 |
| subshell | d |
| orbital | 4 |
| spin | down |
| bit_mask | `1 << 45` |
| predicate | 回测与实盘的定时器触发序列一致；差异仅在时间源适配器 |
| verify | F-BT-09；R11；V-M0-3 定时序列对比图 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["F-BT-09", "N-18", "R11"] |

### 6.4 4f 亚层（l=3，容量 14）

#### 轨道 4f↑(1)（索引 46）—— PA-VIS-UI-01：界面只消费渲染快照

| 字段 | 值 |
|------|-----|
| id | PA-VIS-UI-01 |
| domain | VIS-UI |
| shell | 4 |
| subshell | f |
| orbital | 0 |
| spin | up |
| bit_mask | `1 << 46` |
| predicate | 界面层只消费 RenderSnapshotEvent；不读代码，不执行业务计算，不另建数据通道 |
| verify | v15.0 V7；v18.0 V13/V15；V12 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v15.0 V7", "v18.0 V13/V15", "v17.0 V15"] |

#### 轨道 4f↓(1)（索引 47）—— PA-VIS-UI-02：配置变更 100ms 内画布更新

| 字段 | 值 |
|------|-----|
| id | PA-VIS-UI-02 |
| domain | VIS-UI |
| shell | 4 |
| subshell | f |
| orbital | 0 |
| spin | down |
| bit_mask | `1 << 47` |
| predicate | 配置变更事件驱动画布同步更新；延迟 ≤ 100ms |
| verify | v17.0 V13；v18.0 V4；同一事件驱动两条路 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v17.0 V13", "v18.0 V4"] |

#### 轨道 4f↑(2)（索引 48）—— PA-VIS-UI-03：无新概念/ui 继承模板

| 字段 | 值 |
|------|-----|
| id | PA-VIS-UI-03 |
| domain | VIS-UI |
| shell | 4 |
| subshell | f |
| orbital | 1 |
| spin | up |
| bit_mask | `1 << 48` |
| predicate | ui 是体字段，继承自模板体；无“可视化模板”新资源类型，无共性/个性层新名字 |
| verify | v17.0 V17；v18.0 V17 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b010 |
| doc_refs | ["v17.0 V17", "v18.0 V17"] |

#### 轨道 4f↓(2)（索引 49）—— PA-DES-01：设计器也是体/自举

| 字段 | 值 |
|------|-----|
| id | PA-DES-01 |
| domain | DES |
| shell | 4 |
| subshell | f |
| orbital | 1 |
| spin | down |
| bit_mask | `1 << 49` |
| predicate | 设计器本身是统一体，画布是其 state，用户操作是其事件，渲染是其产出；自举 B1–B4 成立 |
| verify | v8.0 §0.1/0.3；自举环通过；V-S1-1~3 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v8.0 §0.1", "v13.0 §6.3", "B1-B4"] |

#### 轨道 4f↑(3)（索引 50）—— PA-HEAL-01：自查自纠闭环 5 环节

| 字段 | 值 |
|------|-----|
| id | PA-HEAL-01 |
| domain | HEAL |
| shell | 4 |
| subshell | f |
| orbital | 2 |
| spin | up |
| bit_mask | `1 << 50` |
| predicate | 检测/诊断/决策/执行/验证 5 环节齐全；产出 ProblemEvent/DiagnosisEvent/DecisionEvent/RepairEvent/VerifyEvent |
| verify | v13.0 V6；V-TEST-02 闭环图 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v13.0 V6", "3.1 自查自纠闭环"] |

#### 轨道 4f↓(3)（索引 51）—— PA-HEAL-06：6 级自愈留审计

| 字段 | 值 |
|------|-----|
| id | PA-HEAL-06 |
| domain | HEAL |
| shell | 4 |
| subshell | f |
| orbital | 2 |
| spin | down |
| bit_mask | `1 << 51` |
| predicate | 自动重试/降级/隔离/回滚/告警/暂停 6 级自愈；留审计；有次数上限和回退点 |
| verify | v13.0 V7；3.3/3.4；自愈动作可追溯 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v13.0 V7", "3.3/3.4"] |

#### 轨道 4f↑(4)（索引 52）—— PA-META-02：元自锁/最小基线 ≤ 200 行

| 字段 | 值 |
|------|-----|
| id | PA-META-02 |
| domain | META |
| shell | 4 |
| subshell | f |
| orbital | 3 |
| spin | up |
| bit_mask | `1 << 52` |
| predicate | 最小自锁基线 ≤ 200 行，是信任根；8 不变量/协议/引擎/CI 规则变更需 ≥2 人审批 |
| verify | v14.0 §5.3；V13；元自锁审计记录 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v14.0 §5.3", "V13"] |

#### 轨道 4f↓(4)（索引 53）—— PA-LOCK-12：8 不变量冻结/≥2 人审批

| 字段 | 值 |
|------|-----|
| id | PA-LOCK-12 |
| domain | LOCK |
| shell | 4 |
| subshell | f |
| orbital | 3 |
| spin | down |
| bit_mask | `1 << 53` |
| predicate | 8 项不变量（I1–I8）冻结；变更需 ≥2 人审批；独立仓库 |
| verify | v14.0 V9；5.2 元自锁机制 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v14.0 V9", "5.2 元自锁", "I1-I8"] |

#### 轨道 4f↑(5)（索引 54）—— PA-GOLD-01：黄金级数权重/约束密度 ≥ 1.0

| 字段 | 值 |
|------|-----|
| id | PA-GOLD-01 |
| domain | GOLD |
| shell | 4 |
| subshell | f |
| orbital | 4 |
| spin | up |
| bit_mask | `1 << 54` |
| predicate | 约束密度 = (编译期+链接期+测试期约束) / 代码行数 ≥ 1.0；新增原子按 φ^n 黄金权重累加，总和不超阈值 |
| verify | v14.0 §3.2；V8；新增 10 个算子元统一体行数 diff = 0 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v14.0 §3.2", "V8", "v9.0 5.1"] |

#### 轨道 4f↓(5)（索引 55）—— PA-HEX-01：八卦迭代乘法/无第 9 协议

| 字段 | 值 |
|------|-----|
| id | PA-HEX-01 |
| domain | HEX |
| shell | 4 |
| subshell | f |
| orbital | 4 |
| spin | down |
| bit_mask | `1 << 55` |
| predicate | 8 协议完备；任何第 9 协议都能被 8 协议表达；禁止协议膨胀 |
| verify | v10.0 F5；完备性表；v1.4 §17.50 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v10.0 F5", "v1.4 §17.50", "2.3 为什么不多不少"] |

#### 轨道 4f↑(6)（索引 56）—— PA-DOC-01：术语统一无混用

| 字段 | 值 |
|------|-----|
| id | PA-DOC-01 |
| domain | DOC |
| shell | 4 |
| subshell | f |
| orbital | 5 |
| spin | up |
| bit_mask | `1 << 56` |
| predicate | 文档、代码、可视化中术语表用法一致，无混用（事件≠标的，流≠事件，场≠路径，算子/池≠节点类型等） |
| verify | v0.7 强制规则；v1.4 强制规则；术语表一致性检查 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b111 |
| doc_refs | ["v0.7 §1 强制规则", "v1.4 §1 强制规则"] |

#### 轨道 4f↓(6)（索引 57）—— PA-DEL-01：删除检验

| 字段 | 值 |
|------|-----|
| id | PA-DEL-01 |
| domain | DEL |
| shell | 4 |
| subshell | f |
| orbital | 5 |
| spin | down |
| bit_mask | `1 << 57` |
| predicate | 删除任一顶层体/产出者/展开态子体，其余体仍编译运行；解耦可检验 |
| verify | N-16；v4.0 T1；v12.0 R8；M2-5 删除检验报告 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["N-16", "v4.0 T1", "v12.0 R8"] |

#### 轨道 4f↑(7)（索引 58）—— PA-VIS-06：运行时无数据标红/不算完成

| 字段 | 值 |
|------|-----|
| id | PA-VIS-06 |
| domain | VIS |
| shell | 4 |
| subshell | f |
| orbital | 6 |
| spin | up |
| bit_mask | `1 << 58` |
| predicate | 功能字段配了但运行时无真实数据 → 标红；标红体在完成看板标“未完成”；不看 AI 声明 |
| verify | v17.0 V11；v18.0 V7；C6 六件事验收 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b100 |
| doc_refs | ["v17.0 V11", "v18.0 V7", "U4"] |

#### 轨道 4f↓(7)（索引 59）—— PA-VIS-12：六件事完成看

| 字段 | 值 |
|------|-----|
| id | PA-VIS-12 |
| domain | VIS |
| shell | 4 |
| subshell | f |
| orbital | 6 |
| spin | down |
| bit_mask | `1 << 59` |
| predicate | 产物文件存在 / 重新生成哈希一致 / 测试通过 / 端到端跑出数据 / 快照能恢复 / 删除检验 六件事全部真发生，卡片全绿才算完成 |
| verify | v17.0 V12；v18.0 V8；C1-C6 |
| golden_w | φ⁴ ≈ 6.854 |
| hexagram | 0b000 |
| doc_refs | ["v17.0 V12", "v18.0 V8", "6.3 六件事"] |

---

## 7. bit 位掩码完整映射表（60 位）

| 索引 | 壳层 | 轨道 | 原子 id | bit_mask (1<<i) | 状态 |
|------|------|------|---------|-----------------|------|
| 0 | K | 1s↑ | PA-ENG-01 | `1 << 0` | ✅ |
| 1 | K | 1s↓ | PA-ENG-02 | `1 << 1` | ✅ |
| 2 | L | 2s↑ | PA-FP1 | `1 << 2` | ✅ |
| 3 | L | 2s↓ | PA-FP2 | `1 << 3` | ✅ |
| 4 | L | 2p↑(1) | PA-FP3 | `1 << 4` | ✅ |
| 5 | L | 2p↓(1) | PA-FP4 | `1 << 5` | ✅ |
| 6 | L | 2p↑(2) | PA-FP5 | `1 << 6` | ✅ |
| 7 | L | 2p↓(2) | PA-FP6 | `1 << 7` | ✅ |
| 8 | L | 2p↑(3) | PA-FP7 | `1 << 8` | ✅ |
| 9 | L | 2p↓(3) | PA-FP8 | `1 << 9` | ✅ |
| 10 | M | 3s↑ | PA-MOD-01 | `1 << 10` | ✅ |
| 11 | M | 3s↓ | PA-TMR-01 | `1 << 11` | ✅ |
| 12 | M | 3p↑(1) | PA-OP-16 | `1 << 12` | ✅ |
| 13 | M | 3p↓(1) | PA-OP-13 | `1 << 13` | ✅ |
| 14 | M | 3p↑(2) | PA-OP-29 | `1 << 14` | ✅ |
| 15 | M | 3p↓(2) | PA-OP-22 | `1 << 15` | ✅ |
| 16 | M | 3p↑(3) | PA-POOL-30 | `1 << 16` | ✅ |
| 17 | M | 3p↓(3) | PA-LIFE-27 | `1 << 17` | ✅ |
| 18 | M | 3d↑(1) | PA-ENG-23 | `1 << 18` | ✅ |
| 19 | M | 3d↓(1) | PA-ENG-24 | `1 << 19` | ✅ |
| 20 | M | 3d↑(2) | PA-ENG-25 | `1 << 20` | ✅ |
| 21 | M | 3d↓(2) | PA-NON-01 | `1 << 21` | ✅ |
| 22 | M | 3d↑(3) | PA-STR-02 | `1 << 22` | ✅ |
| 23 | M | 3d↓(3) | PA-STR-04 | `1 << 23` | ✅ |
| 24 | M | 3d↑(4) | PA-DYN-11 | `1 << 24` | ✅ |
| 25 | M | 3d↓(4) | PA-ENG-18 | `1 << 25` | ✅ |
| 26 | M | 3d↑(5) | PA-OP-14 | `1 << 26` | ✅ |
| 27 | M | 3d↓(5) | PA-RISK-01 | `1 << 27` | ✅ |
| 28 | N | 4s↑ | PA-CFG-01 | `1 << 28` | ✅ |
| 29 | N | 4s↓ | PA-GEN-01 | `1 << 29` | ✅ |
| 30 | N | 4p↑(1) | PA-UI-01 | `1 << 30` | ✅ |
| 31 | N | 4p↓(1) | PA-UI-02 | `1 << 31` | ✅ |
| 32 | N | 4p↑(2) | PA-VIS-01 | `1 << 32` | ✅ |
| 33 | N | 4p↓(2) | PA-VIS-13 | `1 << 33` | ✅ |
| 34 | N | 4p↑(3) | PA-TEST-01 | `1 << 34` | ✅ |
| 35 | N | 4p↓(3) | PA-TEST-03 | `1 << 35` | ✅ |
| 36 | N | 4d↑(1) | PA-GEN-02 | `1 << 36` | ✅ |
| 37 | N | 4d↓(1) | PA-AI-01 | `1 << 37` | ✅ |
| 38 | N | 4d↑(2) | PA-CI-01 | `1 << 38` | ✅ |
| 39 | N | 4d↓(2) | PA-LOCK-01 | `1 << 39` | ✅ |
| 40 | N | 4d↑(3) | PA-SEED-01 | `1 << 40` | ✅ |
| 41 | N | 4d↓(3) | PA-META-01 | `1 << 41` | ✅ |
| 42 | N | 4d↑(4) | PA-RES-01 | `1 << 42` | ✅ |
| 43 | N | 4d↓(4) | PA-BODY-01 | `1 << 43` | ✅ |
| 44 | N | 4d↑(5) | PA-BT-01 | `1 << 44` | ✅ |
| 45 | N | 4d↓(5) | PA-TMR-08 | `1 << 45` | ✅ |
| 46 | N | 4f↑(1) | PA-VIS-UI-01 | `1 << 46` | ✅ |
| 47 | N | 4f↓(1) | PA-VIS-UI-02 | `1 << 47` | ✅ |
| 48 | N | 4f↑(2) | PA-VIS-UI-03 | `1 << 48` | ✅ |
| 49 | N | 4f↓(2) | PA-DES-01 | `1 << 49` | ✅ |
| 50 | N | 4f↑(3) | PA-HEAL-01 | `1 << 50` | ✅ |
| 51 | N | 4f↓(3) | PA-HEAL-06 | `1 << 51` | ✅ |
| 52 | N | 4f↑(4) | PA-META-02 | `1 << 52` | ✅ |
| 53 | N | 4f↓(4) | PA-LOCK-12 | `1 << 53` | ✅ |
| 54 | N | 4f↑(5) | PA-GOLD-01 | `1 << 54` | ✅ |
| 55 | N | 4f↓(5) | PA-HEX-01 | `1 << 55` | ✅ |
| 56 | N | 4f↑(6) | PA-DOC-01 | `1 << 56` | ✅ |
| 57 | N | 4f↓(6) | PA-DEL-01 | `1 << 57` | ✅ |
| 58 | N | 4f↑(7) | PA-VIS-06 | `1 << 58` | ✅ |
| 59 | N | 4f↓(7) | PA-VIS-12 | `1 << 59` | ✅ |

**全部 60 位填满，无空轨道。**

---

## 8. 协议合法性检查（机器可执行）

```python
# 伪代码：元协议合法性检查
def check_protocol_compliance(system_state, protocol_table):
    observed_bits = 0
    for atom in protocol_table.atoms:
        if atom.predicate(system_state):
            observed_bits |= atom.bit_mask
    
    required_mask = 0
    for atom in protocol_table.atoms:
        if atom.priority == "hard":
            required_mask |= atom.bit_mask
    
    # K 壳和 L 壳为 hard；M 壳 medium；N 壳 soft
    hard_mask = sum(1 << i for i in range(0, 10))   # 索引 0-9，K+L 壳
    medium_mask = sum(1 << i for i in range(10, 28)) # 索引 10-27，M 壳
    
    # 硬约束必须全部满足
    if (observed_bits & hard_mask) != hard_mask:
        missing = [protocol_table.atoms[i].id for i in range(10) if not (observed_bits & (1 << i))]
        raise ProtocolViolation(f"K/L 壳硬约束缺失: {missing}")
    
    # 中约束检查（CI 阻断）
    if (observed_bits & medium_mask) != medium_mask:
        missing = [protocol_table.atoms[i].id for i in range(10, 28) if not (observed_bits & (1 << i))]
        raise CIBlock(f"M 壳中约束缺失: {missing}")
    
    # 软约束（配置层面）记录警告
    soft_warnings = [protocol_table.atoms[i].id for i in range(28, 60) if not (observed_bits & (1 << i))]
    
    return {
        "valid": len(soft_warnings) == 0,
        "observed_bits": bin(observed_bits),
        "coverage": bin(observed_bits).count("1") + "/60",
        "soft_warnings": soft_warnings
    }
```

**合法等价**：`observed_bits == 0xFFFFFFFFFFFFFFFF`（60 位全 1） ⟺ 自然文档全部要求满足。

---

## 9. 元驱动引擎：从协议表生成约束

元统一体读取协议表，执行五层管线：

```
Layer 1 (编译): 协议表 → 类型系统（8 协议 enum / 6 骨架记录 / 11 模块 bool / 线性类型 / 效果系统）
Layer 2 (链接): 依赖白名单 / 符号表固定 / 产物哈希 / 生成签名 / 行数统计 / 标识符扫描
Layer 3 (测试): 8 不变量属性测试 / 自举 B1-B4 / 元测试 / 删除检验 / 回放一致 / 定时序列一致
Layer 4 (运行): 状态机断言 / 不变量断言 / 效果断言 / 线性断言 / 定时断言 / 快照断言
Layer 5 (审查): R1-R12 CI 规则 / 人工 diff 审查 / 风险分级审批
```

更换协议 = 更换协议表 YAML 文件，元统一体代码零改动。

---

## 10. 验收标准（60 轨道全部通过）

| 编号 | 验收项 | 对应轨道 |
|------|--------|----------|
| V1 | 60 个协议原子一一对应自然文档强制条款，无遗漏 | 所有索引 |
| V2 | bit 位掩码可机器校验；60 位全 1 即合规 | 所有索引 |
| V3 | 壳层容量不超标（泡利不相容/胡恩德规则） | K/L/M/N 壳 |
| V4 | 黄金权重累加不超阈值；新增算子元统一体行数 diff = 0 | PA-GOLD-01 |
| V5 | 协议更换后元统一体代码不变；仅配置/资源线变 | 协议表机制 |
| V6 | 任一协议原子缺失，CI 阻断生成并输出缺失条款 | 所有索引 |
| V7 | 八卦迭代乘法状态空间受壳层约束；无第 9 协议 | PA-HEX-01 |
| V8 | 约束密度 ≥ 1.0；平均每行代码 ≥ 1 个约束 | PA-GOLD-01 |

---

## 11. 一句话总结

元协议把 `docs/` 全部 23 个文档（v0.7 → v18.0）的全部强制要求拆分为 **60 个不可再分的协议原子**，填入 K/L/M/N 四壳层共 60 个轨道（K 壳引擎核 2、L 壳统一体骨 8 正好对应 8 协议、M 壳模块开关 18、N 壳配置资源/界面/测试/生成 32）。每个原子占据唯一轨道 `(shell, subshell, orbital, spin)`，受泡利不相容与胡恩德规则约束；增长遵循黄金级数加法（φⁿ 权重，总和不超阈值），组合遵循八卦迭代乘法（8 协议对应 8 基础卦，组合不超第 9 协议），结构契合原子电子分布原理。协议以 bit 位掩码（60 位）、表驱动（YAML 协议表）或元驱动（元统一体读表生成 CI/linter/测试）三种等价形式表达，可更换但元统一体零改动。**完成协议全部 60 个轨道的电子填充，等价于自然文档所有要求全部满足，无需额外检查清单。**