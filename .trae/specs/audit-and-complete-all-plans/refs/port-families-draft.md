# 端口族全量注册提取底稿（Task 6 Phase 1，待批准）

- 权威源：`docs/deepseek_text_20261109_27e47a.txt` §16（v1.4）L1185-1410；§16.12 九字段定义 L1396-1399；
  §16.11 最小必备端口集 L1390-1394；既有注册 `config/ports.py:148-303`（14 族先例）。
- 用途：Phase 2 分批注册的逐字段底稿。**本稿只提取不编码**；歧义处标注推导依据，待父代裁定。
- 角色缩写：N=Normal，TI=TimerIn，PR=PoolRead，PW=PoolWrite，C=Control，O=Observation。
- 方向缩写：成对→DIRECTION_PAIRED，仅In→DIRECTION_IN，仅Out→DIRECTION_OUT（D1，§16 表直给）。

## 字段来源与推导规则（图例）

- 表直给 4 项：name（端口族列）、direction（方向列，D1 映射）、schema_domain 底文（语义列）、
  default_match（额外匹配列，D2）。
- 推导 5 项：sem、schema_domain 定稿文（语义列＋流约定扩写）、allowed/forbidden_roles、
  linter_rule、visual_mark。推导规则：
  - D2 default_match ＝ 基维 (S,K,M,V) ＋ 表列额外匹配字母（§16.1 L1194「所有端口族默认至少匹配
    S/K/M/V，'额外匹配'只列额外项」）；额外项与基维重复（K/M/V）并入基维不加字母；
    「M=Snapshot / M=Delta」并入 sem 不加维；PureOrganizerEliminated 的「等价性校验」见 A6。
  - D3 sem：语义列含快照/全量→SEM_SNAPSHOT；增量/变更/差异→SEM_DELTA；命令/指令/请求→SEM_COMMAND；
    通用事件→SEM_SNAPSHOT（Normal/Metric/Alert 先例）；跨进程→SEM_INHERIT（CrossProcess 先例）。
    表列未用 sem 三值词表（自然语言），全 157 族 sem 均为推导；词表直证约 23 族，余按域先例；
    ※A3＝词表外依名称/域先例推导且存在备选的 sem 歧义标记（词表外推导读法唯一者不标）。
  - D4 roles：数据/观测域→(N,O)/()；控制域→(C…)/(O)（Control 先例）；定时器 In 域→(TI…)/(O)
    （Timer 先例）；定时器 Out 域→(N)/(TI)（TimerTrigger 先例）；池读域→(PR,N,O)/(PW)
    （PoolRead 先例）；写入口 W 非池族→单写侧、禁 O（PoolWrite 先例，仅声明位）；跨进程域→
    (N,O,C)/(TI)（CrossProcess 先例）。
  - D5 linter_rule（表列无数值，按维度锚定）：O→E-PORT-06；D→E-PORT-07；V→E-PORT-04；P→E-PORT-05；
    T→E-PORT-15；X→E-PORT-17；池域→E-PORT-08；仅In/仅Out→E-PORT-13；控制面→E-PORT-01（Control 先例）；
    非 snapshot sem→E-PORT-03（Delta/Command 先例）；K 主导→E-PORT-02（Normal 先例）；注册兜底→
    E-PORT-12（Metric/Alert 先例）；B/R/C/F/M/S 无专属码→12/02 兜底。
    E-PORT-14（双向未拆）/E-PORT-16（Observation 落 Bounded）为 DSL/角色级，无族锚先例，不分配。
    测试约束：每族 linter_rule 必须非空（test_ports.py:165 assertTrue）。
  - D6 visual_mark（无表列依据，五值 dot/ring/converge/diverge/badge）：定时/时钟域→ring（Timer 先例）；
    一→多→diverge（PoolRead 先例）；多→一/写入口→converge（PoolWrite 先例）；跨进程/特殊标记→badge
    （CrossProcess 先例）；默认→dot。测试约束：非空（test_ports.py:164）。
- 【存】＝既有注册逐字节保留（只增纪律，Phase 2 不动其九字段任何字节）；
  无【存】＝新增族按本稿提案值注册。

## A. 基础事件流端口（§16.2，L1197-1216，17 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 1 | Normal【存】 | 成对 | snapshot | 常规业务流：无特殊锚点，kind 集即流 schema | (N,O) | () | (S,K,M,V)※A2 | (02,12) | dot | L1200 |
| 2 | Filtered【存】 | 成对 | snapshot | 带 filter 的常规订阅：kind/subject 子集收敛 | (N,O) | () | (S,K,M,V,F) | (02,) | dot | L1201 |
| 3 | Keyed | 成对 | snapshot | 按分区键收发（P 维对齐） | (N,O) | () | (S,K,M,V,P) | (05,12) | dot | L1202 |
| 4 | Ordered | 成对 | snapshot | 要求 FIFO/因果序 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1203 |
| 5 | Causal | 成对 | snapshot | 只要求因果序 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1204 |
| 6 | Reliable | 成对 | snapshot | 不可丢、可阻塞/告警 | (N,O) | () | (S,K,M,V,B,D) | (07,12) | dot | L1205 |
| 7 | BestEffort | 成对 | snapshot | 可采样/可降级 | (N,O) | () | (S,K,M,V,D) | (07,12) | dot | L1206 |
| 8 | Discardable | 成对 | snapshot | 允许丢旧快照 | (N,O) | () | (S,K,M,V,D,R) | (07,12) | dot | L1207 |
| 9 | Blocking | 成对 | snapshot | 下游满则阻塞上游 | (N,O) | () | (S,K,M,V,B) | (12,) | dot | L1208 |
| 10 | Priority | 成对 | snapshot | 按 (pri,seq) 出队 | (N,O) | () | (S,K,M,V,R) | (12,) | dot | L1209 |
| 11 | Idempotent | 成对 | snapshot | 幂等键去重输入（K 并入基维） | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1210 |
| 12 | Dedup | 成对 | snapshot | 去重后输出（K 并入基维） | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1211 |
| 13 | RateLimited | 成对 | snapshot | 限速输出 | (N,O) | () | (S,K,M,V,B) | (12,) | dot | L1212 |
| 14 | Sampled | 成对 | snapshot | 采样输出 | (N,O) | () | (S,K,M,V,D) | (07,12) | dot | L1213 |
| 15 | Broadcast | 仅Out | snapshot | 一→多广播 | (N,O) | () | (S,K,M,V,P) | (13,05) | diverge | L1214 |
| 16 | Anycast | 仅Out | snapshot | 一→一按负载选 | (N,) | () | (S,K,M,V,P) | (13,05) | dot | L1215 |
| 17 | Barrier | 成对 | snapshot※A3 | 批次屏障/同步点 | (N,C) | () | (S,K,M,V,C) | (12,) | dot | L1216 |

## B. 定时、时钟与控制端口（§16.3，L1218-1235，15 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 18 | Timer【存】 | 仅In | snapshot | 定时到时输入：timer.ticks，subject=统一体 id | (TI) | (O) | (S,T,K)※A2 | (13,15) | ring | L1221 |
| 19 | TimerTrigger【存】 | 仅Out | snapshot | 定时触发产出：由定时器驱动，统一体不得产出 timer.ticks | (N) | (TI) | (S,)※A2 | (13,) | dot | L1222 |
| 20 | TimerUpdate | 仅In | command | 动态改周期/end_time | (TI,C)※A4 | (O) | (S,K,M,V,C,T) | (13,15) | ring | L1223 |
| 21 | TimerCancel | 仅In | command | 取消定时注册 | (TI,C)※A4 | (O) | (S,K,M,V,C,T) | (13,15) | ring | L1224 |
| 22 | ClockTick | 成对 | snapshot | 回测/实盘时钟推进 | (N,TI)※A4 | (O) | (S,K,M,V,T) | (15,) | ring | L1225 |
| 23 | TimeSource | 仅Out | snapshot | 时间源适配输出 | (N) | (TI) | (S,K,M,V,T) | (13,15) | ring | L1226 |
| 24 | GraphVersion | 成对 | command※A3 | 图版本切换 | (C) | (O) | (S,K,M,V,C) | (01,12) | dot | L1227 |
| 25 | Config | 成对 | command※A3 | 配置下发/确认 | (C) | (O) | (S,K,M,V,C) | (01,12) | dot | L1228 |
| 26 | ControlAck | 成对 | command※A3 | 控制命令确认 | (C,N) | (O) | (S,K,M,V,C) | (01,12) | dot | L1229 |
| 27 | Ack | 成对 | command※A3 | 通用确认 | (C,N) | (O) | (S,K,M,V,C) | (01,12) | dot | L1230 |
| 28 | Nack | 成对 | command※A3 | 通用拒绝 | (C,N) | (O) | (S,K,M,V,C) | (01,12) | dot | L1231 |
| 29 | ResyncRequest | 成对 | command | 请求全量重同步 | (C,N) | (O) | (S,K,M,V,C) | (01,12) | dot | L1232 |
| 30 | ResyncResponse | 成对 | snapshot※A3 | 全量重同步响应 | (C,N,O) | () | (S,K,M,V,C) | (12,) | dot | L1233 |
| 31 | ReplayControl | 成对 | command | 暂停/单步/变速 | (C) | (O) | (S,K,M,V,C) | (01,12) | dot | L1234 |
| 32 | BarrierControl | 成对 | command | 批次边界屏障 | (C) | (O) | (S,K,M,V,C) | (01,12) | dot | L1235 |

## C. 池、实体与生命周期端口（§16.4，L1237-1260，21 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 33 | PoolRead【存】 | 成对 | snapshot | 池读接口：pool.snapshot / pool.sorted / pool.alert，池体产出 | (PR,N,O) | (PW) | (S,K,M,V,W) | (08,) | diverge | L1240 |
| 34 | PoolWrite【存】 | 成对 | command | 池写接口：pool.command，池体订阅入口 | (PW) | (O,PR) | (S,M,C)※A2 | (08,) | converge | L1241 |
| 35 | PoolCommand【存】 | 成对 | command | 业务侧池命令产出：非池体产出 pool.command | (N,C) | () | (S,M)※A2 | (08,) | dot | L1242 |
| 36 | PoolSnapshot | 成对 | snapshot | 池全量（M=Snapshot 并入 sem） | (PR,N,O) | (PW) | (S,K,M,V) | (08,) | diverge | L1243 |
| 37 | PoolDelta | 成对 | delta | 池增量（M=Delta 并入 sem） | (PR,N,O) | (PW) | (S,K,M,V) | (08,03) | diverge | L1244 |
| 38 | PoolSorted | 成对 | snapshot | 池排序结果 | (PR,N,O) | (PW) | (S,K,M,V,O) | (08,06) | diverge | L1245 |
| 39 | PoolAlert | 成对 | snapshot | 池告警 | (PR,N,O) | (PW) | (S,K,M,V,R) | (08,) | diverge | L1246 |
| 40 | PoolCapacity | 成对 | snapshot | 容量/占用 | (PR,N,O) | (PW) | (S,K,M,V,B) | (08,) | diverge | L1247 |
| 41 | PoolPassRate | 成对 | snapshot | 通过率/拒收 | (PR,N,O) | (PW) | (S,K,M,V) | (08,) | diverge | L1248 |
| 42 | PoolResync | 成对 | snapshot※A3 | 池基线重同步 | (PR,N,O) | (PW) | (S,K,M,V,C) | (08,) | diverge | L1249 |
| 43 | LifecycleTransition | 成对 | snapshot | 生命周期转换通知 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1250 |
| 44 | LifecycleCommand | 成对 | command | 生命周期命令（W 写入口声明位） | (N,C) | (O)※A4 | (S,K,M,V,W) | (03,12) | converge | L1251 |
| 45 | CandidateAdmit | 成对 | snapshot | 候选→入池 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1252 |
| 46 | ResidentExpire | 成对 | snapshot | 停留→到期/离开 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1253 |
| 47 | SectorChange | 成对 | delta | 板块字段变更 | (N,O) | () | (S,K,M,V) | (03,12) | dot | L1254 |
| 48 | Watchlist | 成对 | snapshot | 观察列表 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1255 |
| 49 | EntityDelta | 成对 | delta | 实体增量（M=Delta 并入 sem） | (N,O) | () | (S,K,M,V,P) | (03,05) | dot | L1256 |
| 50 | EntitySnapshot | 成对 | snapshot | 实体全量（M=Snapshot 并入 sem） | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1257 |
| 51 | EntityRemove | 成对 | delta※A3 | 实体删除 | (N,O) | () | (S,K,M,V) | (03,12) | dot | L1258 |
| 52 | EntityUpsert | 成对 | delta | 实体部分更新 | (N,O) | () | (S,K,M,V) | (03,12) | dot | L1259 |
| 53 | EntityResync | 成对 | snapshot※A3 | 实体基线重同步 | (N,O) | () | (S,K,M,V,C) | (12,) | dot | L1260 |

## D. 状态、快照、物化与迁移端口（§16.5，L1262-1276，12 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 54 | Snapshot【存】 | 成对 | snapshot | 快照流：*.snapshot，全量状态投影 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1265 |
| 55 | Delta【存】 | 成对 | delta | 增量流：*.delta / Delta 语义，last-wins | (N,O) | () | (S,K,M,V) | (03,12) | dot | L1266 |
| 56 | Command【存】 | 成对 | command | 命令流：Command 语义兜底族 | (N,C) | () | (S,M,C)※A2 | (03,12) | dot | L1267 |
| 57 | MaterializedSnapshot | 仅Out | snapshot | delta→snapshot 桥接输出（M=Snapshot 并入 sem） | (N,O) | () | (S,K,M,V) | (13,12) | dot | L1268 |
| 58 | DeltaApply | 仅In | delta | 应用 delta 的输入（M=Delta 并入 sem） | (N) | () | (S,K,M,V) | (13,03) | dot | L1269 |
| 59 | SnapshotRestore | 仅In | snapshot | 快照恢复输入（M=Snapshot 并入 sem） | (N) | () | (S,K,M,V) | (13,12) | dot | L1270 |
| 60 | SnapshotRequest | 成对 | command | 请求快照 | (C,N) | (O) | (S,K,M,V,C) | (01,12) | dot | L1271 |
| 61 | SnapshotResponse | 成对 | snapshot | 返回快照 | (C,N,O) | () | (S,K,M,V,C) | (12,) | dot | L1272 |
| 62 | StateDiff | 成对 | delta | state 前后差异 | (N,O) | () | (S,K,M,V) | (03,12) | dot | L1273 |
| 63 | Checkpoint | 成对 | snapshot | 检查点 | (N,O) | () | (S,K,M,V,C) | (12,) | dot | L1274 |
| 64 | VersionMigration | 成对 | command※A3 | schema 版本迁移 | (C,N) | (O) | (S,K,M,V,C) | (04,12) | dot | L1275 |
| 65 | SchemaMigrate | 成对 | command | schema 迁移指令 | (C,N) | (O) | (S,K,M,V,C) | (04,12) | dot | L1276 |

## E. 路由、分发、合流与容器端口（§16.6，L1278-1296，16 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 66 | Shard | 成对 | snapshot | 按 key 分片 | (N,O) | () | (S,K,M,V,P) | (05,12) | diverge | L1281 |
| 67 | Join | 成对 | snapshot | 多流按 key 连接 | (N,O) | () | (S,K,M,V,P,O) | (05,06) | converge | L1282 |
| 68 | Fanout | 仅Out | snapshot | 一→多广播 | (N,O) | () | (S,K,M,V,P) | (13,05) | diverge | L1283 |
| 69 | Fanin | 仅In | snapshot | 多→一合并 | (N,O) | () | (S,K,M,V,O) | (13,06) | converge | L1284 |
| 70 | Router | 成对 | snapshot | 条件路由 | (N,O) | () | (S,K,M,V,F) | (02,12) | diverge | L1285 |
| 71 | Splitter | 仅Out | snapshot | 一→N 分流 | (N,O) | () | (S,K,M,V) | (13,12) | diverge | L1286 |
| 72 | Merger | 仅In | snapshot | N→一合流 | (N,O) | () | (S,K,M,V,O) | (13,06) | converge | L1287 |
| 73 | Balancer | 仅Out | snapshot | 负载均衡分发 | (N,O) | () | (S,K,M,V,P) | (13,05) | diverge | L1288 |
| 74 | Switch | 成对 | snapshot | 配置/Control 切换路径 | (N,C) | (O) | (S,K,M,V,C) | (12,) | dot | L1289 |
| 75 | Conditional | 成对 | snapshot | payload 条件分支 | (N,O) | () | (S,K,M,V,F) | (02,12) | diverge | L1290 |
| 76 | GroupForward | 成对 | snapshot | 群组容器转发 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1291 |
| 77 | LayerForward | 成对 | snapshot | 层容器转发 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1292 |
| 78 | StrategyForward | 成对 | snapshot | 策略容器转发 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1293 |
| 79 | StageForward | 成对 | snapshot | 阶段容器转发 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1294 |
| 80 | PipelineForward | 成对 | snapshot | 流水线串联 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1295 |
| 81 | PureOrganizerEliminated | 成对 | snapshot※A6 | 消除后端口重写标记（额外匹配「等价性校验」） | (N) | () | (S,K,M,V) | (10,) | badge | L1296 |

## F. 缓冲、批处理与控制流端口（§16.7，L1298-1318，18 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 82 | Buffer | 成对 | snapshot | 有界缓冲/背压 | (N,O) | () | (S,K,M,V,B,D) | (07,12) | dot | L1301 |
| 83 | QueueWatermark | 仅Out | snapshot | 队列水位 | (N,O) | () | (S,K,M,V,B) | (13,12) | dot | L1302 |
| 84 | Backpressure | 成对 | snapshot※A3 | 下游→上游反压 | (N,O) | () | (S,K,M,V,B) | (12,) | dot | L1303 |
| 85 | Batch | 成对 | snapshot | 攒批 | (N,O) | () | (S,K,M,V,O,B) | (06,12) | dot | L1304 |
| 86 | Window | 成对 | snapshot | 时间/数量窗口 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1305 |
| 87 | Delay | 成对 | snapshot | 显式延迟 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1306 |
| 88 | Throttle | 成对 | snapshot | 令牌桶限速 | (N,O) | () | (S,K,M,V,B) | (12,) | dot | L1307 |
| 89 | Sampler | 成对 | snapshot | 降频采样 | (N,O) | () | (S,K,M,V,D) | (07,12) | dot | L1308 |
| 90 | Cache | 成对 | snapshot | 缓存命中/未命中 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1309 |
| 91 | Retry | 成对 | snapshot※A3 | 失败重试 | (N,O) | () | (S,K,M,V,B) | (12,) | dot | L1310 |
| 92 | CircuitBreaker | 成对 | snapshot※A3 | 熔断/短路 | (N,C) | (O) | (S,K,M,V,C) | (12,) | dot | L1311 |
| 93 | Timeout | 成对 | snapshot※A3 | 超时降级 | (N,O) | () | (S,K,M,V,C) | (12,) | dot | L1312 |
| 94 | Sequencer | 成对 | snapshot | 顺序执行 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1313 |
| 95 | Parallel | 成对 | snapshot | 并行后合并 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1314 |
| 96 | ConditionalExec | 成对 | snapshot | 条件执行 | (N,O) | () | (S,K,M,V,F) | (02,12) | dot | L1315 |
| 97 | History | 成对 | snapshot | 本层历史 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1316 |
| 98 | SnapshotHolder | 成对 | snapshot | 周期快照持有 | (N,O) | () | (S,K,M,V,C) | (12,) | dot | L1317 |
| 99 | Counter | 仅Out | snapshot | 计数旁路 | (N,O) | () | (S,K,M,V,R) | (13,12) | dot | L1318 |

## G. 统计、观测、告警与审计端口（§16.8，L1320-1342，20 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 100 | Metric【存】 | 成对 | snapshot | 指标流：metrics.* | (N,O) | () | (S,K,M,V) | (12,) | dot | L1323 |
| 101 | Attention | 成对 | snapshot | 注意力/服务数 | (N,O) | () | (S,K,M,V,R) | (12,) | dot | L1324 |
| 102 | Field | 成对 | snapshot | 场/热点 | (N,O) | () | (S,K,M,V,R) | (12,) | dot | L1325 |
| 103 | Health | 成对 | snapshot | 健康状态 | (N,O) | () | (S,K,M,V,R) | (12,) | dot | L1326 |
| 104 | Alert【存】 | 成对 | snapshot | 告警流：risk.alert | (N,O) | () | (S,K,M,V) | (12,) | dot | L1327 |
| 105 | Audit | 成对 | snapshot | 审计日志（W 写入口声明位） | (N,O) | (O)※A4 | (S,K,M,V,W) | (12,) | converge | L1328 |
| 106 | Trace | 成对 | snapshot | 全链路追踪 | (N,O) | () | (S,K,M,V,R) | (12,) | dot | L1329 |
| 107 | Log | 仅Out | snapshot | 结构化日志 | (N,O) | () | (S,K,M,V,D) | (13,07) | dot | L1330 |
| 108 | Probe | 仅Out | snapshot | 调试采样 | (N,O) | () | (S,K,M,V,D) | (13,07) | dot | L1331 |
| 109 | TCA | 成对 | snapshot | 交易成本分析 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1332 |
| 110 | PnL | 成对 | snapshot | 盈亏 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1333 |
| 111 | RiskMetrics | 成对 | snapshot | 风险指标 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1334 |
| 112 | Drawdown | 成对 | snapshot | 回撤 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1335 |
| 113 | VolTarget | 成对 | snapshot | 波动率目标 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1336 |
| 114 | Liquidity | 成对 | snapshot | 流动性 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1337 |
| 115 | Correlation | 成对 | snapshot | 相关性 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1338 |
| 116 | Exposure | 成对 | snapshot | 敞口 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1339 |
| 117 | Compliance | 成对 | snapshot | 合规（W 写入口声明位） | (N,O) | (O)※A4 | (S,K,M,V,W) | (12,) | converge | L1340 |
| 118 | StressReport | 成对 | snapshot | 压力测试 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1341 |
| 119 | RiskBudget | 成对 | snapshot | 风险预算 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1342 |

## H. 业务域端口（§16.9，L1344-1373，27 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 120 | MarketData | 成对 | snapshot | 行情接入/分发 | (N,O) | () | (S,K,M,V,D,R) | (07,12) | dot | L1347 |
| 121 | Fundamental | 成对 | snapshot | 基本面 | (N,O) | () | (S,K,M,V) | (04,12) | dot | L1348 |
| 122 | AltData | 成对 | snapshot | 另类数据 | (N,O) | () | (S,K,M,V) | (04,12) | dot | L1349 |
| 123 | Macro | 成对 | snapshot | 宏观 | (N,O) | () | (S,K,M,V) | (04,12) | dot | L1350 |
| 124 | CorporateAction | 成对 | snapshot | 公司行为 | (N,O) | () | (S,K,M,V) | (04,12) | dot | L1351 |
| 125 | Calendar | 成对 | snapshot | 交易日历 | (N,O) | () | (S,K,M,V,T) | (15,12) | ring | L1352 |
| 126 | IndexMembership | 成对 | snapshot | 指数成分 | (N,O) | () | (S,K,M,V) | (04,12) | dot | L1353 |
| 127 | Bar | 成对 | snapshot | K 线 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1354 |
| 128 | Tick | 成对 | snapshot | 逐笔 | (N,O) | () | (S,K,M,V,O,D) | (06,07) | dot | L1355 |
| 129 | OrderBookSnapshot | 成对 | snapshot | 盘口快照 | (N,O) | () | (S,K,M,V,D) | (07,12) | dot | L1356 |
| 130 | Feature | 成对 | snapshot | 特征 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1357 |
| 131 | Factor | 成对 | snapshot | 因子 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1358 |
| 132 | Signal | 成对 | snapshot | 信号 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1359 |
| 133 | TargetWeight | 成对 | snapshot | 目标权重 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1360 |
| 134 | Constraint | 成对 | snapshot | 约束 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1361 |
| 135 | RiskDecision | 成对 | snapshot※A3 | 风控通过/拦截（W 写入口声明位） | (N) | (O)※A4 | (S,K,M,V,W) | (12,) | converge | L1362 |
| 136 | OrderRequest | 成对 | command | 订单请求（W 写入口声明位） | (N) | (O)※A4 | (S,K,M,V,W) | (03,12) | converge | L1363 |
| 137 | OrderState | 成对 | snapshot | 订单状态 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1364 |
| 138 | ExecutionReport | 成对 | snapshot | 执行回报 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1365 |
| 139 | Fill | 成对 | snapshot | 成交 | (N,O) | () | (S,K,M,V,O) | (06,12) | dot | L1366 |
| 140 | Position | 成对 | snapshot | 持仓 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1367 |
| 141 | Cash | 成对 | snapshot | 资金 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1368 |
| 142 | Margin | 成对 | snapshot | 保证金 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1369 |
| 143 | AccountRecon | 成对 | snapshot | 对账 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1370 |
| 144 | Performance | 成对 | snapshot | 绩效 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1371 |
| 145 | Return | 成对 | snapshot | 收益 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1372 |
| 146 | Attribution | 成对 | snapshot | 归因 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1373 |

## I. 部署、回放、测试与故障端口（§16.10，L1375-1389，11 族）

| # | name | 方向 | sem | schema_domain（底文） | allowed | forbidden | default_match | linter_rule | mark | 规格行 |
|---|------|------|-----|----------------------|---------|-----------|---------------|-------------|------|--------|
| 147 | CrossProcess【存】 | 成对 | inherit | 跨进程端口：需 DSL processes 边界声明 | (N,O,C) | (TI) | (S,K,M,V,X) | (17,) | badge | L1378 |
| 148 | ProcessBoundary | 成对 | inherit※A3 | 进程边界内外 | (N,O,C) | (TI) | (S,K,M,V,X) | (17,12) | badge | L1379 |
| 149 | Replica | 成对 | inherit※A3 | 副本同步 | (N,O,C) | (TI) | (S,K,M,V,X) | (17,12) | badge | L1380 |
| 150 | Migration | 成对 | command※A3 | 图/数据迁移 | (C,N) | (O) | (S,K,M,V,C,X) | (17,12) | badge | L1381 |
| 151 | Synthetic | 仅Out | snapshot | 合成事件源 | (N,O) | () | (S,K,M,V,D) | (13,07) | dot | L1382 |
| 152 | ReplaySource | 仅Out | snapshot | 历史回放源 | (N,O) | () | (S,K,M,V,O) | (13,06) | dot | L1383 |
| 153 | SimFill | 成对 | snapshot | 模拟撮合回报 | (N,O) | () | (S,K,M,V) | (02,12) | dot | L1384 |
| 154 | StressScenario | 成对 | snapshot※A3 | 压力场景注入 | (N,O) | () | (S,K,M,V,D) | (07,12) | dot | L1385 |
| 155 | FaultInjection | 成对 | snapshot※A3 | 故障注入 | (N,O) | () | (S,K,M,V,D) | (07,12) | dot | L1386 |
| 156 | HealthProbe | 成对 | snapshot | 健康探针 | (N,O) | () | (S,K,M,V,R) | (12,) | dot | L1387 |
| 157 | MetricsExport | 仅Out | snapshot | 指标导出 | (N,O) | () | (S,K,M,V,R) | (13,12) | dot | L1388 |

## 统计

- 族数分布：A 17 ＋ B 15 ＋ C 21 ＋ D 12 ＋ E 16 ＋ F 18 ＋ G 20 ＋ H 27 ＋ I 11 ＝ **157** ✓（§16 表全量）
- 方向分布：成对 135 / 仅In 7（Timer、TimerUpdate、TimerCancel、DeltaApply、SnapshotRestore、Fanin、Merger）/
  仅Out 15（TimerTrigger、TimeSource、Broadcast、Anycast、MaterializedSnapshot、Fanout、Splitter、Balancer、
  QueueWatermark、Counter、Log、Probe、Synthetic、ReplaySource、MetricsExport）
- sem 分布（提案）：snapshot 127 / command 19 / delta 8 / inherit 3（表内 157；另有表外既有 Control=command；delta 8＝PoolDelta/SectorChange/EntityDelta/EntityRemove/EntityUpsert/Delta/DeltaApply/StateDiff）
- visual_mark 分布（提案）：dot 122 / ring 6（Timer、TimerUpdate、TimerCancel、ClockTick、TimeSource、Calendar）/
  converge 9（PoolWrite、Join、Fanin、Merger、LifecycleCommand、Audit、Compliance、RiskDecision、OrderRequest）/
  diverge 15（PoolRead、PoolSnapshot、PoolDelta、PoolSorted、PoolAlert、PoolCapacity、PoolPassRate、PoolResync、
  Broadcast、Shard、Fanout、Router、Splitter、Balancer、Conditional）/ badge 5
  （PureOrganizerEliminated、CrossProcess、ProcessBoundary、Replica、Migration）——含【存】族后总数
- 缺字段计数（§16 表仅 4 列）：表直给 4/9（name、direction、语义→schema_domain 底文、额外匹配→default_match）；
  推导 5/9（sem、schema_domain 定稿文、allowed_roles、forbidden_roles、linter_rule、visual_mark 中，
  roles/linter/mark 完全无表列依据）。sem 全 157 族为推导（表列自然语言，未用三值词表），其中词表直证
  （含快照/全量/增量/指令/请求字样）约 23 族，余 134 族按域先例（D3）。

## 歧义清单（待父代裁定）

- A1 **总数口径（关键）**：§16 表 157 族**不含 Control**（Control 为 §16.11 最小集成员、§15.2 控制面流
  `ctl`，注册表既有 14 族之一，表外）。全量注册后注册表总数＝14 存＋144 新＝**158**。
  释放令「注册全部 157 族」＝§16 表覆盖（成立）；但计数断言「len==14→157」若指注册表总数则应为 **158**
  （test_ports.py:140/750/752 三处计数断言目标需裁定 157 vs 158）。——已父代终裁：注册表终态
  158＝157 表族∪14 存；len 断言 158＋157 表族完备性双断言；144 新族按 §16 表序域块追加。
- A2 既有 default_match 与表列额外匹配分歧 9 族（Normal 表列 P,O,B,R,F vs 存 (S,K,M,V)；Timer 表列 T,C vs
  存 (S,T,K)；TimerTrigger 表列 T,C vs 存 (S,)；Command 表列 M=Command vs 存 (S,M,C)；PoolRead 表列 F,K vs
  存 (S,K,M,V,W)；PoolWrite 表列 W,K vs 存 (S,M,C)；PoolCommand 表列 W vs 存 (S,M)；Metric/Alert 表列 R vs
  存 (S,K,M,V) 缺 R；Control 表外无表列可分歧）——按「既有 14 族逐字节保留」处理，9 分歧只增不回填，
  留任务 14 兜底处置；新增 144 族按表列全量（D2）。
- A3 sem 歧义族 21（※A3＝词表外依名称/域先例推导且存在备选；提案值＋备选）：Barrier（snapshot；备选
  command）、Ack/Nack/ControlAck（command，控制面先例；备选 snapshot）、ResyncResponse/PoolResync/
  EntityResync（snapshot，「全量/基线」；备选 command）、EntityRemove（delta，删除=状态增量；备选
  command）、RiskDecision（snapshot，决策事实；备选 command）、Backpressure（snapshot，反压信号；备选
  command）、Retry/CircuitBreaker/Timeout（snapshot，降级事件；备选 command）、VersionMigration/
  Migration（command，迁移操作；备选 snapshot）、GraphVersion/Config（command，控制面先例；备选
  snapshot）、StressScenario/FaultInjection（snapshot，注入载荷；备选 command）、ProcessBoundary/
  Replica（inherit，跨进程先例；备选 delta/snapshot）。附注：ReplayControl/BarrierControl/EntityUpsert
  词表外推导但读法唯一，不标 ※A3。
- A4 roles：TimerUpdate/TimerCancel（已裁 (TI,C)/(O)：定时器域并控制域·父代附裁批准已转录册内）、
  ClockTick（已裁 (N,TI)/(O)·同批批准转录）；W 写入口非池族 5 已父代终裁统一禁 O（LifecycleCommand/OrderRequest/RiskDecision/
  Audit/Compliance forbidden=(O)，D4 规则自洽·PoolWrite 先例；全仓取证 forbidden_roles 仅 config/ports.py
  声明位 16 处＋test_ports.py:158/:166 在场/角色合法断言，engine/sdk/ui/linter 零消费，零行为风险；
  W 仅为注册表声明位，E-PORT-08 只强制池写）。
- A5 linter_rule/visual_mark 全量推导（D5/D6，无表列依据）；E-PORT-14/E-PORT-16 无族锚先例不分配；
  每族 linter_rule/mark 非空约束（test_ports.py:164-165）已满足（兜底 12/dot）。
- A6 PureOrganizerEliminated：表列额外匹配「等价性校验」（非维度字母）→ linter_rule=(E-PORT-10)
  （消除后不等价）；default_match=基维 (S,K,M,V)；sem=snapshot（标记族非真实端口）；mark=badge 提案。
- A7 既有 14 族与本稿表列对照＝4 同（Filtered/Snapshot/Delta/CrossProcess）＋9 分歧（见 A2，只增不回填，
  留任务 14 兜底处置）＋Control 表外——Phase 2 对 14 存族零改动，仅按域分块插入新增项。

（完——Phase 2 待批准后按域分批执行：注册＋E-PORT-12 扩测＋定向绿＋全量绿（378 只增不减）＋逐批报告）
