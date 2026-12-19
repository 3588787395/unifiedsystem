# P2-e 外部独立参照盲测契约（DRAFT · 等待外部输入）

> 状态：**WAITING_EXTERNAL_INPUT**。本目录只提供接口/盲测输入/验证器；**不包含、也不会生成**任何占位“外部黄金值”。未拿到真正外部第三方实现或外部独立采集黄金数据集前，P2-e G1/G2 保持 open。

## 1. 目的

按 `v2/specs/mentor-led-iteration.md` §5 与独立审核口径，为 P2-e 外部独立性（G1）与参照方/审批方身份分离（G2）提供可验证交接：
外部方只依据盲测包独立推导/采集期望向量，由 `verify_external_vectors.py` 在隔离进程对照当前 13 个生成体，输出逐体偏差报告。

## 2. 外部方定义（硬门槛）

必须同时满足（验证器会检查 provider 声明并在报告中记录）：

- 非本仓库产物：期望向量不是从 `v2/artifacts/*.generated.py`、`v2/resources/operators.py`、`v2/resources/codegen_templates.py`、`v2/meta/codegen.py` 或任何仓库内实现/测试输出复制/回填；
- 非本会话代理：作者不是 `lead`、`mentor-agent:*`、`independent-auditor:*` 或本项目任何子代理；须为独立第三方实现团队或独立采集渠道；
- 署名与来源可核验：提供姓名/机构（或权威数据源 URL+采集时间+原始文件哈希）、日期、方法与独立性声明；
- **身份分离**：外部参照方不得担任同一验收标的的审批人；审批单 approvers 与 `v2/specs/reference-authors.json` 作者集合交集必须为空（见 `v2/specs/independence-policy.md`）。

## 3. 盲测边界（允许给外部方的文件）

只提供本目录 `inputs-and-spec/`：

- `inputs.json`：13 体 T2-8 输入序列 + 补充场景 B 输入序列（只含事件，不含任何期望/实际输出）；
- `specs.json`：每体的配置行为规格摘录（`body.yaml` 的 params/state/subscribe/produce/timer/children/behavior 等声明，不含生成代码）；
- `derivability.json`：每体可推导级别（exact / partial / invariant_only）；
- `OUTPUT-SCHEMA.md` 或 `external-vectors.schema.json`：交付格式；
- `v2/specs/numeric-behavior-spec.md`：数值公式草案（仅供外部方审阅/纠错；见 `FORMULA-SPEC-GAPS.md`）。

**禁止提供给外部方**：`v2/resources/operators.py`、`v2/resources/codegen_templates.py`、`v2/meta/codegen.py`、`v2/artifacts/*.generated.py`、`v2/evidence/p2-e/second-oracle/`、`v2/evidence/p2-e/golden-vectors.json`、`v2/evidence/audit/T2-8-handwritten-vs-generated.json`、任何 `actual_run*.json` 或 `expected.json`。

## 4. 交付格式

外部方交付 `external-vectors.json`（可附原始数据集与计算脚本），格式见 `external-vectors.schema.json`：

```json
{
  "schema_version": "p2e.external-vectors.v1",
  "provider": {
    "name": "外部机构/实现名",
    "kind": "external-third-party-implementation",
    "external_to_repo": true,
    "derived_from_repo": false,
    "provenance": "可核验来源 URL/报告编号/原始文件 sha256",
    "authors": ["外部作者署名"],
    "date": "YYYY-MM-DD"
  },
  "inputs_id": "t28+scenario-b.v1",
  "bodies": {
    "factor_calc": {
      "checks": [
        {"id": "ma20-at-20", "path": "steps.19.outputs.0.payload.ma20", "op": "approx", "expected": 101.575, "tolerance": 0.000001}
      ]
    }
  }
}
```

`path` 指向实际运行轨迹 JSON（`traces[body]`）的点分隔路径；`op` 支持 `eq` / `approx` / `len_eq` / `contains` / `exists`。
外部方也可按自身实现给出完整逐拍 state/outputs 向量（以多条 check 表达）；`bodies` 可覆盖 13 体中任意子集，建议全覆盖。

## 5. 验证与裁决

运行：

```bash
python3 -X utf8 v2/evidence/p2-e/external-ref/verify_external_vectors.py \
  --vectors /path/to/external-vectors.json
```

- 文件缺失/默认未提供：输出 `status=WAITING_EXTERNAL_INPUT`，**不生成任何占位黄金值**，不改变 P2-e 结论；
- provider 不满足外部性/独立性声明：`status=REJECTED_INVALID_VECTORS` 或 `REJECTED_NOT_EXTERNAL`；
- 正常：验证器在隔离临时目录以独立子进程运行 `subject_runner.py` 对照 13 生成体与外部期望，输出 `status=OK` 或 `MISMATCH`、`bodies_checked`/`checks_total`/`passed`/`failed`/`mismatches`，落盘 `external-verification.json` 供审核复评；
- 偏差必须逐条记录，不得改写外部向量或回填实现输出；若外部期望与本仓库实现不一致，按真实偏差交审核裁决（整改实现或外部方复核，二者不得混同）。

## 6. 当前状态

- 外部参照方：**未到位**
- 外部向量文件：**不存在**（预期路径 `external-vectors.json` 未提交）
- G1 外部性：open；G2 身份冲突：结构规则另见 `v2/specs/independence-policy.md`（完全独立判定仍待外部参照方入场）
