# 独立性策略（R33 · 参照方 / 审批方 / 作者 / 独立审核分离）

依据：`v2/specs/mentor-led-iteration.md` §5 与 VERDICT-66/67/68 P2-e G2 意见；导师决策（R32 后）明确今后凡涉及导师署名参照产物的审批导师回避。

## 1. 角色定义

| 角色 | 职责 | 禁止 |
|---|---|---|
| 作者（author/lead） | 变更实现/配置/文档并提交证据 | 不得审批自己的变更；不得充当“外部独立参照方” |
| 参照方（reference author） | 产出独立参照/黄金向量/第二 oracle | 不得审批其参照产物所验证的同一验收标的；不得与审批人身份重叠 |
| 审批方（approver，测试版 §5 两名互异非作者代理） | 核验冻结层变更、签署 `DECISION-*` | 不得与作者相同；若审批单范围涉及参照产物，不得与参照作者相同 |
| 独立审核（fixed-reviewer） | 严格二元独立审核、出 VERDICT | 不代签、不 seal、不改生产实现/锁/历史裁决 |
| 稳定版人类终审 | 稳定版放行最终决定：≥2 名互异、非作者人类书面签署 | AI/子代理不得代签、预签或伪造 |

## 2. 机器强制规则

`v2/specs/reference-authors.json` 记录本仓库参照产物的作者集合（含 `second-oracle` 作者 `mentor-agent:o_000bLRTX9Lw`、`numeric-golden` 作者 `lead`）。
`v2/tools/independence_check.py` 对 `v2/locks/decisions/*.json` 逐单检查：

1. `status=approved` 的审批单必须恰有 ≥2 名互异 approvers，且任何 approver 不得等于 `author`（非作者原则）；**例外**：`changed_files` 经 `lock.classify_risk` 全部为 `low` 且 `required_approvers=0` 且 `approvers=[]` 的低风险自动登记单（与 `lock.py` 风险分级单一事实源对齐），若填写了任何 approver 则仍须 ≥2 名互异非作者；
2. 若审批单 `changed_files` 覆盖任一参照产物路径前缀，则其 approvers 与相关 `reference-authors.json` 的 `authors` 交集必须为空（参照方/审批方分离）；
3. 输出逐单结果到 `v2/evidence/r33/independence-check.json`；违规时 `ok=false` 并以非零退出。

说明：当前 DECISION-I/J/K/L 历史单冻结层改动不包含 `v2/evidence/p2-e/*` 参照路径，因此导师作为 second-oracle 作者同时签署 I–L 不触发规则 2；今后若审批范围包含 `v2/evidence/p2-e/second-oracle/` 或相关报告，导师按声明回避，由独立审核 + 另一名互异非作者代理签署。

## 3. 导师回避声明（依据 R32 后导师决策记录）

> “今后凡涉及我署名的参照产物（`v2/evidence/p2-e/second-oracle/`、相关报告）的审批，我回避不签，由独立审核 + 另一名非作者代理签署；建议新设 `referee` 角色（独立于审批人）承接后续参照产物，或由外部方担任。”

本条仅记录导师决策声明与机制，不构成外部第三方独立性；P2-e G2 的完全独立仍待外部参照方入场与稳定版人类终审。

## 4. 稳定版放行

稳定版人类终审签署区要求：≥2 名互异、非作者人类；不得由测试版代理审批（mentor-agent / independent-auditor）替代；签署信息见 `v2/evidence/stable-review/HUMAN-SIGN-OFF-TEMPLATE.md`（空白模板，禁止预填）。
