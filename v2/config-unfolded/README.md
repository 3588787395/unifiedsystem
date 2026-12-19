# 解开版（unfolded）：池生命周期模板的解耦拓扑（ST2 S10 / SC7）

本目录与 `v2/config/` **并列**，不是它的子目录 —— 因为 `config_loader.load_config()`
用 `bodies/*/body.yaml` 扫描，两条配置线必须各自独立，否则 `signal_pool` 与
`pool.command.feed` / `pool.drain` 会在同一份配置里以「顶层体」和「内聚子体」两种身份
同时出现，id 重复（R15）且语义冲突。

## 用途

只为证明 **S10「折叠/展开/提升/降合：内聚↔解耦语义等价」** 与
**SC7「折叠/展开：池复合统一体两种粒度行为等价」**：

- **内聚版（folded）** = `v2/config/bodies/signal_pool/body.yaml`
  一个 F31 复合统一体，`pool.command.feed` 与 `pool.drain` 在它的 `children` 里（S6 直接访问）
- **解耦版（unfolded）** = 本目录
  三个顶层统一体通过事件流连接：`signal_pool`(F30) + `pool.command.feed`(F30) + `pool.drain`(F28)

同一输入序列喂给两套拓扑，产出的事件流与最终语义状态必须逐字节一致。

## 结构

```
config-unfolded/
  project.yaml           同主配置
  events -> ../config/events       （复用，不复制）
  streams -> ../config/streams     （复用，不复制）
  bodies/signal_pool/body.yaml        池核心（无 children，F30）
  bodies/pool.command.feed/body.yaml  延迟单元提升为顶层（F30）
  bodies/pool.drain/body.yaml         汇提升为顶层（F28）
  bodies/src.bars/body.yaml           行情源（R14：market.bars 需有产出者）
```

events / streams 用目录联接复用主配置，避免同一份契约出现两个来源（S10 比对的前提是
**只有拓扑不同，契约完全相同**）。
