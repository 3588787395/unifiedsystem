# 数值行为规格草案（R33 · 待人类/外部确认）

> 来源：按当前生成产物语义反推整理，用于外部盲测输入与公式缺口澄清；**不修改配置/生成器**，不构成外部独立黄金向量，也不替代人类终审。

## 1. tick_source
- 输入：匹配自身 `TimerEvent`（payload.body_id == body.id），n = 当前 state.cursor（0-based）。
- `price(n) = round(base + drift*n + wave*sin(n/3.0), 6)`；默认 base=100.0, drift=0.35, wave=2.4, symbol="SH000001"。
- 输出 BarEvent payload：`{symbol, seq: n, price: price(n), ts: n*1000}`；cursor/emitted 各 +1；他人 TimerEvent 只 skipped+1。

## 2. exec.order
- 输入 SignalEvent：value=float(payload.value), loop=bool(payload.loop)。
- `side_sign = -1 if loop else 1`；`qty = round(value * side_sign * 10.0, 6)`；qty==0 不产出、orders 不变。
- 产出 OrderEvent：order_id=`ord-<orders>`（0-based 序号），side=`buy` if qty>0 else `sell`，position=round(prev_position+qty,6)，phase="执行"。
- 非 SignalEvent：skipped+1。

## 3. factor.perf
- 输入 OrderEvent：qty=float(payload.qty)。
- `perf = round(qty * 0.35, 6)`；`perf_ratio = round(perf / (abs(qty)*3.5), 6)`（qty=0 时 0.0）。
- `cum = round(prev_cum + perf, 6)`；perf_id 0-based；产出 PerformanceEvent 含 order_id, phase="绩效", perf, perf_ratio, cum, loop。
- FactorEvent 忽略且不增加 skipped；其他 kind skipped+1。

## 4. src.signal
- n = 当前 state.tick（0-based）；每个自己的 TimerEvent n→n+1；`n < arm_at` 不发射（只续订）。
- `base = sin(angle*n)`，默认 angle=0.9, arm_at=2, gain=0.5。
- 若存在 pending_feedback（FeedbackEvent 累积，closed_from 记录 perf_id）：`perf_ratio_sum = sum(f.perf_ratio)`；`value = base*(1-gain) + gain*(base - perf_ratio_sum)`；否则 `value = base`。
- `value = round(clamp(value,-1,1), 6)`；同时记录 base 6 位舍入、last_base。
- 产出 SignalEvent：signal_id=`sig-<n>`（n 为拍号 0-based）、tick=n、phase="信号"、symbol=contract.fnRef。

## 5. materializer
- 输入 EntityDelta：op 取 event.op 或 payload.op（upsert/touch/remove）。
- upsert：按 key 查找/创建 `{key,balance:0,qty:0,last_tag:""}`，balance+=int(delta.balance), qty+=int(delta.qty), last_tag=str(delta.tag)。
- touch：只更新 last_tag；remove：删除该 key；实体按 key 字典序排序；store.seq 每次 +1。
- 每次 delta 物化 EntitySnapshot：`{schema:"entity.snapshot",version:"1.0.0",seq,count,total_balance,total_qty,mean_balance=total_balance//count(空则0),handover=sum(balance*qty),entities}`；include_meta=false 默认。

## 6. delta.gen（基准说明）
- delta_at(n) n 为 0-based（seq=0.. 与 cursor 1.. 的对应）；具体负载公式见 body.yaml 注释与实现草案说明，外部方可按 config 规格/输入自行核对。

## 7. signal_pool
- capacity=4, stay=3；BarEvent 只入候选区（key=symbol, score=int(price*100)，stage_ct.候选+1）。
- TimerEvent 自身到达：tick+1；settle（命令/raise_queue/到期出队）后 lifecycle：
  - 从候选区按 FIFO 入池直到 len(items)=capacity；新条目 born=t，stage="入池"；
  - 入池满 1 拍（t-born>=1）转 "停留"；
  - 停留条目 t-born>=life(3) 依次转 "到期"→"离开"并移出 items；
  - 每个进入/停留/到期/离开动作产出 PoolEvent op=enter/stay/expire/leave。
- 若本次有输出，追加 PoolEvent op="snapshot" 到 pool.signals.drain（size/capacity/keys/stages）。

## 8. dashboard_view
- 订阅 7 流映射：factor.ma20→ma20、pool.signals.drain→pool、entity.snapshots→entity、factor.signal→signal、exec.order→order、factor.perf→perf、feedback.signal→feedback。
- 每匹配事件：seen+1，对应 pad seen+1、source=事件源/流生产体 id（回退固定映射）、payload=事件载荷；ledger[stream] count+1、last=规范 JSON 串；frames+1 产出 RenderFrame `{op:"dashboard",frame:frames,pads:各格副本}`；source 为空时按固定 pad_sources 回填；pool 载荷带 items 列表时附加 panel={size,capacity,keys,stages}。
- 未匹配 kind/stream skipped+1；初始 pads 七格均 `{seen:0, source:已知产出者id, payload:null}`。

## 9. test.runner
- 输入 TestRequest：checks 列表 → results `[{name, ok}]`；passed/failed 为本次检查计数；all_ok = failed==0 且 results 非空。
- 累计 state：requests+1、passed+=本次passed、failed+=本次failed、last_all_ok=all_ok、results=本次 results[-32:]。
- 产出 TestResultEvent payload `{test_id, all_ok, total, passed, failed, results, body_id}`；非 TestRequest 不改计数。

## 10. 确认状态
- 本文件为**草案**，外部/人类确认前不得当作稳定版规范封存；外部黄金向量仍需按 `v2/evidence/p2-e/external-ref/EXTERNAL-REFERENCE-CONTRACT.md` 提供。
