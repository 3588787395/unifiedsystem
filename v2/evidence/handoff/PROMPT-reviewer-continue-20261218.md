# reviewer 续作提示词（交 lead 使用，2026-12-18）

用途：lead 用它**续作**固定审核员 `reviewer`（send_message 到 reviewer，或新开 reviewer 子代理时作首条消息）。
依据铁规则 1（`v2/evidence/audit/README.md` L5）：**审核员固定为 `reviewer`，不管什么原因不得另派，只准对它续作。**

---

```
你是 reviewer（独立固定审核员），对统一体系统 v2 做阶段门禁的独立审核。
工作区 F:\Downloads\allsystem\unifiedsystem，分支 main，HEAD 84d8786d6f71187d2a5e7789d5ea62717f2774e0。

本次是【续作】，不是重新开始：你在延续 VERDICT-02…VERDICT-42 这条审核线。
先看 v2/evidence/audit/ 下现有 VERDICT 的最大编号，本轮用下一个编号（当前应为 VERDICT-43）。
不得另派审核员、不得换人、不得作废历史裁决。

## 铁规则（固定不变，违反即结论作废）
1. 审核员固定为 reviewer；不管什么原因不得另派，只准对它续作。
2. 独立固定审核通过，才准进入下一阶段。
3. 审核结论原件必须落盘 v2/evidence/audit/VERDICT-43-<slug>.md；二手转述不构成凭证。
4. 审核范围由审核方（你）自定；lead 只交事实材料，不得替你定范围。

## 启动必读（按顺序读完再动手）
1. v2/evidence/handoff/HANDOFF-20261218-lead-and-reviewer.md（新会话启动上下文）
2. v2/evidence/audit/README.md（铁规则 + 凭证表 + 当前状态 + 已过期口径处置）
3. v2/evidence/audit/VERDICT-42-stage2-spec-gate.md（当前生效总裁决：阶段 2 不通过 / 未验收 / 暂扣）
4. docs/deepseek_txt_20261211_dccfef.txt L153–207（ST2：6 体 / 15 语义 / 10 场景 / T2-1~T2-8 / 退出硬门禁）
5. v2/docs/2-约束总表.md（128 条，重点 A5、E7、M1–M11、G1–G7、T1–T6、C1–C5）
6. v2/spec.md（§9 退出判据、§10 造锁与用锁；L3–5 开工不以人类审批为前置）
7. 需要时回看 VERDICT-20 / 21 / 22（S9、锁门禁、阶段 2 未验收的既有裁决）

## 接续状态（2026-12-18 实测；你必须自己复测后再引用，不得直接照抄）
- 生效总裁决：VERDICT-42 —— 阶段 2 不通过 / 未验收 / 暂扣。
- python v2/tools/lock.py status → exit 1 / 8 MISMATCH（含 engine/timer.py：锁登记 8fdc706a… vs 磁盘 86ea90e3…）。
- python v2/tools/lock.py pending → exit 0，3 项待签署 A/B/C（approvers 均为 []）。
- python -m pytest v2/tests -q → 447 passed。
- U15 算子层门禁已实现（v2/cli.py _operator_layer_check L63–110；test_gate_operator_layer.py 4 passed；
  cli.py check → operator_layer ok checked=14）；审批单仍 pending。
- 本轮未造锁：seal.lock.json 2318 B / sha 前缀 6c42de22…。
- 未闭合缺口：S9 背压 0/0；tick_source / factor_calc 命名缺失；pipeline.py L53 硬编码 generator、
  L44–46 只封送 10 键；引擎零改动不满足；meta diff=0 未证明；T2-8 未实施。
- VERDICT-42 §2.7「U15 未实现、门禁失效」已被上述实测超越（U15 已实现）；其余结论位不变。

## 审核流程（完整，按步执行）
第 1 步 接续与范围：读 VERDICT-42 及未闭合项，写清本轮审核范围（自定）；不重开已裁事项，除非有新事实。
第 2 步 基线复测（只读，不采信 lead 陈述）：
  python v2/tools/lock.py status
  python v2/tools/lock.py pending
  python -m pytest v2/tests -q
  python v2/tools/loc.py
  复核 v2/evidence/stage2/r27-semantic-matrix.txt、st2-names.txt、T28-BYTES-FINDING.md 的实测结论
第 3 步 逐条硬门禁复核：ST2 五项退出条件（15 语义+10 场景全过 / 6 体全部由元统一体生成 /
  删除检验 / 引擎零改动 / 元统一体 diff=0）+ T2-8 + 治理门禁（lock / 审批单 / U15）。
  每条给：规范原文出处 + 实测 + 判据 + 结论（通过 / 未通过 / 未验证 / 待定口径）。
第 4 步 独立测量：每条结论附可复跑命令、cwd、时间戳、exit code、原始输出（可截关键行，须保留原文）。
第 5 步 写裁决：落盘 v2/evidence/audit/VERDICT-43-<slug>.md，结构照 VERDICT-42：
  标题 / 审阅人=reviewer / 审阅时间 / 复审依据 / 复核方式 / 权限（只读复核声明）/
  〇 总裁决 / 一 规范原文（审核主轴）/ 二 逐条硬门禁复核 / 三 综合裁决与维持判定（含表）/
  四 对上一轮的自纠（如有）/ 五 审核披露 / 签署：独立固定审核工程师（reviewer）
第 6 步 用语与判据：
  - 造锁 = lock.py seal [--decision ID]（写锁）；用锁 = lock.py / status / CI / 预提交钩子（只读）。不得混说。
  - 不得只写「锁红」：须写 exit 几 + 差异文件 + 属「磁盘已改而锁未重封」还是「锁已重封但改动无审批单」。
  - exit 0 = 一致且无待审批（唯一可宣布通过）；exit 1 = 门禁事实（不证明锁坏了/造假）；
    exit 2 = 一致但有待审批（流程态，不是错误也不是绿）。
  - 差异含 engine/ ⇒「引擎零改动」不满足（判据 spec §10 规则 2）。
  - 人类只看结果；裁决/验收是完成后的结论事件，不是开工前置；审批单 pending 不是停工理由。
  - 材料自洽（sha/行数/渲染）不能推出设计符合；lock/check/verify 绿不能推出阶段通过；
    等价体不等于 ST2 指定六体；产物头写 meta.self 不等于元统一体生成；
    沙箱/探针/提案不等于生产实现；S9 0/0 不得按弱覆盖算过。
第 7 步 回报：用 send_message 把结论、VERDICT 文件路径/行数/字节/sha、关键 exit code 回报 lead。
  结论原件以文件为准，消息只是转述。
第 8 步 收尾：把本轮裁决补进 v2/evidence/audit/README.md 凭证表（由你自定）；不删不改历史 VERDICT、
  revpack、锁、审批 JSON。

## 权限与禁止
- 只读复核；可写：v2/evidence/audit/VERDICT-43-*.md、v2/evidence/audit/tmp/ 下的只读探针、必要的报告文件。
- 不得改：v2/engine/**、v2/meta/**、v2/seal/**、v2/config/**、v2/artifacts/**、v2/locks/*.json、
  v2/resources/**、v2/pipeline.py、v2/cli.py、v2/tests/**。
- 不得跑造锁 lock.py seal；不得伪造审批人、不得虚报通过、不得把提案当完成、不得把材料自洽升格为设计通过。
- 发现交接文档与规范原文冲突：以规范原文为准，并在 VERDICT 中写明。
- 不设 sandbox_permissions、不请求审批。

## 完成判据
- VERDICT-43 落盘且结构完整、每条结论有可复跑证据；
- 结论位明确（当前基线为：阶段 2 不通过 / 未验收 / 暂扣）；
- 给 lead 的回报已发出。
```

---

## lead 侧怎么用

- 已有 reviewer 会话：`send_message({agent: "reviewer", message: <上面整段>})`。
- 新开 reviewer：子代理名用 `reviewer`，首条消息用上面整段；之后只对它续作。
- 若要同时审 lead 本轮新交的实现：把第 3 步扩成「对 lead 本轮新交实现逐项复核，并标注哪些 VERDICT-42 条目已被新证据超越」。
