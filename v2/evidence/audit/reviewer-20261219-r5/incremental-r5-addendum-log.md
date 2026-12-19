# 增量复核日志 · r5 rebuild（OBS-01 修正后）· 2026-12-19

## 1. 复核对象
- 包目录：`v2/evidence/audit-review-r5-20261219/`
- 触发：lead 按 VERDICT-49 OBS-01 非阻塞意见修正 NC-09 `reviewer_comment`，并重建包（rebuild 更新 generated 时间戳，7 个 JSON/HTML sha 全更新）。
- 复核口径：仅增量；未改 lead 文件、未 seal、未伪造审批。

## 2. NC-09 措辞核对（nonconformance.json）
当前 `reviewer_comment`：
> 本审核包已替代旧版 VISUAL-REVIEW.html：195 条派生实现条目台账（非需求源；r4 旧称已纠正）、进度 R1→R4、NC-01–10 意见与方案、SEALED-PROGRESS 封存备份齐备；旧包仅历史留存，不再作为主审核包。

结论：已按 OBS-01 修改；195 条明确标为「派生实现条目台账（非需求源）」。NC-09 其余字段（title/severity/issue/opinion_and_plan/owner/review_status/plans/level）保持不变；NC 总数 11，未变。

## 3. 全包残留扫描（requirements-source / stage-gates / implementation-items / nonconformance / docs-evidence / progress / README / HTML）
逐文件检索「需求」并逐条归类：

- **合法（指向 16 条需求源）**：需求源 / 真实需求 / 需求（目标）/ 需求ID / 出处需求源头 / 父需求 等表头与字段，归属 REQ-01…16，正确。
- **合法（r4 历史错误描述，非当前命名）**：NC-01/02/11、REQ-16 opinion、README、HTML banner 中对「r4 把派生条目当需求矩阵」的纠正叙述，均明确标注为旧版倒置，允许保留。
- **合法（源文档原文 / 通用短语）**：派生条目 text 中「任何新需求若要求修改引擎代码…」「建立需求—功能详细表格…」「设计文档所有需求和目标」等，来自设计文档/约束原文，未把 195 条自称为需求；PROC 条目 opinion 中「需求登记表/需求行」为源流程表述。

未发现把 195 条派生条目当前仍称为「需求」的残留。

## 4. 计数与挂靠复算（脚本内联）
- 需求源 16：已验证 7 / 部分 5 / 后续阶段 4（未变）。
- 派生条目 195：`is_requirement_source=false` 全部 195；层级 约束总表 99 / 阶段2 44 / ST5 39 / 文档一致性 1 / 审核流程 12；状态 已验证 136 / 未覆盖 33 / 部分 19 / 后续阶段 6 / 进行中 1（未变）。
- 父需求归一化后悬空 0；16 条需求源 ID 全覆盖。
- 缺口 11、文档 30、阶段 5（未变）。
- `check_r5.log` 与实测一致：req 16 / derived 195 / H-WB 39 / nc 11 / doc 30 / doc 哈希 30 / 无 link / 无 http img / 无外链 http / pageerrors [] / CHECK PASS。

## 5. 7 文件 sha256 独立复算（与 lead 声明一致）

| 文件 | 实测 sha256 | 大小 |
|---|---|---|
| AUDIT-REVIEW-R5.html | `53a6337b104338d9e6363f01b1ef6a5a7cda8edafd96827b3682a12c1dac46c5` | 1,309,306 B |
| requirements-source.json | `441932c5ef03174a968534e961e92dc1df9f5a30ec941660289899692117c3e7` | 13,704 B |
| stage-gates.json | `e29fd69d12b7358818b4ab6d632986022defc5503be5d7010368bce16503ed53` | 10,199 B |
| implementation-items.json | `6c5b146c68bf5ae02df0946f48e7f5581a6cfe6bdd3a5d3e55ed137e1eab1e42` | 150,711 B |
| nonconformance.json | `e4e77f4a8d31aa2df4ece59bfeec257f8452ca3a5eaddad669091d0f603ea5d4` | 21,519 B |
| docs-evidence.json | `d821bab948bed2e675495c9471413f6004aa870ae6a91265c9f0c76c5c641e1c` | 41,006 B |
| progress.json | `f62387d45ed6e460bad3a0fa1abeca8b41427fff3b137f6ffcd61da6e3c212b5` | 1,703 B |

## 6. HTML 独立渲染复核（check_html_r5.py → html-r5-report.json；capture_shots_r5.py → raw/）
- 页签 5；渲染计数 req 16 / derived 195 / nc 11 / doc 30 / stages 5。
- 内嵌 DATA 与更新后四个 JSON + progress 全部相等（req_eq/der_eq/nc_eq/doc_eq/stage_eq = true）。
- 筛选：需求 已验证 7 / 部分 5 / 后续阶段 4；派生 已验证 136 / 未覆盖 33。
- NC-11 在数据中、详情可展开；需求/缺口检查器字段完整。
- 外链 http 资源 0；无 `<link>`；无 http img；**pageerror=[]、console error=[]**。
- 独立截图：`raw/01-order.png`、`raw/02-requirements.png`、`raw/03-gaps.png`；`raw/pageerror.txt` 为空。

## 7. 边界复核
- VERDICT-42…47 sha 未变；VERDICT-48 `6ba03825c1e96fe485f59bed8444721615c53d549ff5ae0ea9ebf73b1d0584bd` 未变。
- r4 包：requirements.json `355a5856…`、nonconformance.json `820cec77…`、reviewer-progress `1e422be0…` 未变。
- `seal.lock.json` sha `6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890` 未改；3 项审批 pending、无 approver/sign 字段；未执行 seal。
- `git status --short -- v2/engine` 为空，生产实现零改动。

## 8. 增量结论
OBS-01 修正已落地；全包无把 195 条当前称为「需求」的残留；HTML/数据/边界复核一致。
**结论维持：r5 层级与规范顺序复核通过，供人类终审。**
（OPEN-01/OPEN-02/LIMIT-01 维持原判，未在本轮关闭。）
