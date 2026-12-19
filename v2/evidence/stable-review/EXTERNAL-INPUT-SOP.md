# 外部输入接收 SOP（G1 到货即用）

1. **身份声明**：外部提供方填写 `provider`（name/kind/authors/external_to_repo=true/derived_from_repo=false/provenance/date），并签署身份独立声明：非本仓库产物、非本会话代理、非 lead/mentor；与作者、审批人互异。若 `authors` 含 `lead` / `mentor-agent` / `independent-auditor` 或身份声明不实，`verify_external_vectors.py` 直接 `REJECTED_NOT_EXTERNAL`。
2. **盲测输入边界**：仅接收 `EXTERNAL-REFERENCE-CONTRACT.md` 定义的规格/输入/输出 schema；不得向外部方提供 `operators.py`、`*.generated.py`、`codegen.py`、second-oracle。接收物只读存放 `v2/evidence/p2-e/external-ref/incoming/<receipt-id>/` 并计算 sha256、登记来源链路与日期。
3. **验收入口**：以隔离进程运行：
   `python3 -X utf8 v2/evidence/p2-e/external-ref/verify_external_vectors.py --vectors <incoming>/external-vectors.json`
   输出 `external-verification.json`（OK / MISMATCH / REJECTED_INVALID_VECTORS / REJECTED_NOT_EXTERNAL），逐体记录 mismatches 与 actual 对照；任何偏差原样保留，不修改外部向量期望。
4. **独立复核**：将收据、向量、验证输出与 sha 清单交固定独立审核复评 P2-e、REQ-01/11/15；审核未通过前不更新相关裁决为通过。
5. **台账更新**：审核通过后由 lead 更新 `requirements-ledger.json` / P2-e 报告 / `RISK-REGISTER.md`（R-01/R-02 等）并在 progress 记一轮；不得由外部提供方或参照作者自批。
6. **重签规则**：若终审材料已由人类签署而外部结果改变结论或新增证据，须向原签署人提交补正包并**重新签署**；已签版本归档为 superseded，不得覆盖或改写签署原件。
7. **回执模板**：`RECEIPT-TEMPLATE.md`（空白，收到外部输入时由 lead 填写事实字段并附哈希，不预填通过结论）。
