# 提案 T4 · V2_BASELINE_LOCK 执行方式（治理工具独立单 d）

- 状态：**草案（draft）· 确认单（无行为变化）**——未登记入 `v2/locks/decisions/` 与 `v2/locks/PENDING-APPROVALS.json`；未实现任何新代码（现行实现早已在案，见 §1）；`v2/tools/lock.py` 未改。登记与签批均待人类指令；批准需 ≥2 名非作者人类审批（作者 = lead，不参与审批）。
- 提出时刻：2026-12-17 十一轮（14:13–14:30 预计窗）；**十二轮全文更正**（17:08–18:30 实落，以各件 mtime 为准）改确认单、**十三轮再勘误**（18:45–19:00 实落 18:47–18:56）改按 §10.5 门/节引用（绝对行号易漂移）：十一轮版 §1 末句「当前执行方式未经裁定，语义仅存在于代码」为**不实**（VERDICT-34 草案层 1 项），十二轮以实测更正——执行方式**已实现、已提交、已文档化、R21 已闭合**，真正未决的只剩人类确认/签批，本单据此改为确认单。依据：PACK §10.5 G3 门（外部基线 `V2_BASELINE_LOCK`）；`.github/workflows/v2-seal.yml`；`v2/tools/archive.py`；`v2/tools/lock.py` docstring；`VERDICT-10-r21-r22.md`。

## 1. 现状陈述（十二轮实测更正）

`check_lock_delta` → `baseline_lock()` 需环境变量 `V2_BASELINE_LOCK`（lock.py L313、L340–353）；未设 → fail-closed 1 条（raw/27 S1 与真 `check_lock_delta([])` 各 1 条实测）。执行方式**已实现**：

- **CI 侧（主）**：`.github/workflows/v2-seal.yml`（92 行）L58–83 步骤「导出可信基线锁（R21：base sha 处的锁，绝不取 HEAD）」：PR 取 base sha、push 取 `github.event.before`；base 锁不存在按空基线 `{}`；base sha 不可解析 → `::error::` + exit 1（L80，fail-closed）；L83 将 `V2_BASELINE_LOCK=/tmp/base-lock.json` 写入 `$GITHUB_ENV`。
- **本地侧（辅）**：`v2/tools/archive.py` `local_baseline_env()` L27–33——显式导出 HEAD 锁为临时基线文件（「调用方声明，工具不默默取」）。
- **文档**：`v2/tools/lock.py` docstring L330–338：未设变量 → fail-closed；不可从当前提交树取任何文件当基线（含 HEAD~1）；首次提交按空基线。
- **审核闭合**：VERDICT-10 §1.2/§1.5/§2/§3 已核并闭合 R21（fetch-depth 0 可接受、本地 HEAD 基线可接受）。

## 2. 变更提案（确认单——请求人类签批现行方式，无代码行为变化）

请求人类**确认/签批**现行执行方式为正式裁定：① CI 为主（v2-seal.yml L58–83）；② 本地显式导出为辅（archive.py `local_baseline_env()`）；③ 未设 `V2_BASELINE_LOCK` = fail-closed（维持现状）；④ 不提供绕过开关。若人类否决现行方式，则**另立变更单**改法——本单不预设改法、不附带实现。

## 3. 批准后会发生什么

现行执行方式获得正式人类裁定地位；CI 步骤与 docstring 成为裁定依据（R21 闭合维持）；**无任何代码行为变化**（本单为确认单）。

## 4. 批准后仍不能宣称什么

- 外部基线不能替代 8 MISMATCH 的逐文件审批（基线仅是差量参照）；
- 设置 env ≠ 锁转绿（仍需 T1/T2/T3 与逐文件 after 匹配）；
- 确认 ≠ 新实现：实现早已在案，本单仅赋裁定地位，不得宣称「本单实现了基线导出」；
- 不构成对基线内容的正确性判定（基线由调用方负责导出）。

## 5. 回退

确认单无行为变化，无可回退代码；若人类否决现行方式并另立变更单，回退按该变更单执行。

## 6. 验收标准（现状清单——确认即视为验收通过）

- `v2-seal.yml` L58–83 在案（base sha 导出 + fail-closed + `$GITHUB_ENV`）；
- `v2/tools/archive.py` `local_baseline_env()` L27–33 在案；
- `v2/tools/lock.py` docstring L330–338 在案；
- env 未设 → fail-closed 1 条（raw/27 S1 实测）；VERDICT-10 对 R21 的闭合结论在盘。
