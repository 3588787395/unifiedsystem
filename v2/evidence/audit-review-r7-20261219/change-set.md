# R7 变更集（纯配置可延伸门禁整改）

授权依据：用户 `/goal`「完整完成规范任务，未经批准禁止停止目标」及 2026-12-19 指示「后就只能配置，不再手写代码。现在的界面和功能根本无法完成后面的纯配置」。

范围：仅解除 R6 五项纯配置阻断；**未**修改 `v2/engine/`、`v2/locks/seal.lock.json`、审批单、历史裁决 VERDICT-42–50；**未**执行 seal、未伪造审批；未启动阶段 3。

## 逐文件 diff 摘要（相对 R6 工作树）

| 文件 | 变更 | 理由 | 影响面 |
|---|---|---|---|
| `v2/meta/meta_body.py` | 新增 `_code_source()`；`render_artifact()` 同时产出可执行 `.generated.py`（GENERATED 头+fnRef+hash+真实 `build()/fn()`），保留冻结 `.generated.txt` 字节不变；`behavior=rolling_indicator` 由元统一体按配置生成 rsi/sma/ema 代码，其余沿用受控资源适配 | R6 阻断③：产物仅为 JSON 描述符 | meta 行数 573→607（≤660）；不含任何业务名；`.txt` 14/14 字节不变 |
| `v2/meta/assemble.py` | `_META_KEYS` 增加 `behavior` | 配置行为 DSL 需作为允许元键进入装配 | 第 9 字段检查仍生效；8 槽定义/contract 不变 |
| `v2/pipeline.py` | `generate()` 落盘 `.txt`+`.py` 并返回 `code_path/code_hash/code_size`；`verify_artifacts()` 同步校验代码（`include_code` 可控制首次迁移基线） | 产物必须带哈希且可重生成校验 | 14 个既有 `.txt` 字节不变；新增 14 个 `.py`；重生成逐字节一致 |
| `v2/resources/loader.py` | 新增生成产物优先加载：扫描 `.generated.py`、校验 `# hash: sha256:`、缓存实现、`invalidate_generated()`；`keys()` 含生成 fnRef；未命中再回落 legacy `operators` | 阻断④：运行期全部依赖手写 factory | 11 个 legacy 体仍兼容回落；`factor_calc` 与新 `probe.rsi14` 走生成实现 |
| `v2/runtime/spawn.py` | `merged_streams/spawn` 支持可选 `config_dir/artifacts_dir`；默认值不变；返回 `loader/config_dir/artifacts_dir` | 支持纯配置 demo 隔离运行与工作台热装配 | 既有 spawn() 调用零变化 |
| `v2/workbench.py`（新） | 事务写入口：`validate_payload/put_body/delete_body/test_body/apply_existing`；模板/默认 ui/behavior 校验；`operator_layer_check` 接受 behavior；`hot_sync()` 将新配置热装配进运行引擎（下一事务生效，含增/删/改与定时堆清理）；CLI 子命令实现 | 阻断①②④⑤：CLI/UI 无写入口、新增算子失败 | 唯一写入口：CLI/HTTP/画布共用；不改 engine/meta/core 源码；失败不落盘/回滚 |
| `v2/cli.py` | 增 `config-list/config-put/config-delete/config-test/config-apply`；`_operator_layer_check` 识别 behavior；`run` 支持 `--config-dir/--artifacts-dir`，挂载 Workbench 与 `pending_apply` 热应用队列；叠加本地 evidence.json | 阻断① | 原有 5 命令行为不变；新增写命令 |
| `v2/terminal/server.py` | `TerminalServer` 接收 `workbench/on_apply`；`_StaticHandler` 增 `GET /api/workbench/state`、`POST /api/workbench/{validate,body,delete,test,apply}` | 阻断②：终端无写接口 | WebSocket 原有只读协议保留；写端点全部返回 JSON，失败 422 |
| `v2/terminal/static/index.html`、`terminal.js`、`workbench.js`（新）、`workbench.css`（新） | 工具栏第三按钮「配置工作台 · 纯配置」+ 全屏工作台：模板/现有体列表、表单、body/stream JSON 编辑、校验/测试/保存生成/应用/删除按钮、结果输出 | 阻断②：界面只有两按钮只读协议 | 画布渲染逻辑未改；无外链/CDN；控制台/页面错误 0 |
| `v2/config/bodies/factor_calc/body.yaml` | 增加 `behavior: rolling_indicator (sma, window=20, ma20)`，将既有 MA20 算子迁为纯配置生成实现；`fn` 仍 `sdk.factor.ma20` | 阻断④：12 个现有业务体不得全部依赖手写注册表 | `.generated.py` 独立实现不再 import operators；`.generated.txt` 字节不变；11 个 legacy 体保持兼容 |
| `v2/artifacts/*.generated.py`（新 14 个） | 元统一体生成的 14 份可执行产物 | 阻断③④ | `factor_calc.generated.py` 为独立 `rolling_indicator` 代码；其余 13 为 legacy wrapper |
| `v2/tests/test_pure_config_workbench.py`（新） | 8 个测试：产物可编译/加载、validate/test/put/delete、拒绝坏 behavior 不落盘、hot_sync 真实 RSI 计算、HTTP API、CLI 写命令、画布帧含 `card.probe.rsi14.*` | 回归保护 | 全量测试 493 passed |
| `v2/evidence/stage2/pure-config-rsi14-20261219/`（新） | 真实浏览器 E2E 脚本与结果、截图 4 张、demo config/artifacts、`collect_six.py` 与 `evidence.json`（15/15 六件事全过，probe 6/6） | 验收证据 | 仅演示配置目录含 `probe.rsi14`；生产主配置仍 14 体 |

## 关键结论
- 五项 R6 阻断全部有对应实现与测试；`probe_pure_config_r7.py` 输出 `pure_config_ready=true`、`blockers=[]`。
- 纯配置新增 `sdk.factor.rsi14`：validate（阵法+色身+算子线）通过 → 合成测试 17 个输出 → 生成 `.generated.py`（compile ok）→ hot_sync 装入运行引擎 → 20 根 BarEvent 计算 RSI14、产出 `factor.rsi14` → 发布 ConfigChange 后画布帧出现 `card.probe.rsi14.frame/title/...` → 连续两次重生成字节一致 → 源码（engine/meta/core）哈希前后相同。
- 演示配置六件事：15/15 绿；`probe.rsi14` C1–C6 全 true（in=60/out=47，streams_delivered=[probe.rsi14->factor.rsi14]，deletion_orphans=[]）。
- `v2/engine` 零改动（`git status --short v2/engine` 空）。

## 影响面与回退
- 回退：删除 `v2/workbench.py`、新增静态/测试/证据文件，恢复上表 9 个修改文件；已生成 `.py` 可由 `python3 v2/cli.py apply` 重建；`.txt` 无字节变化。
- 未动治理边界：锁/审批/历史裁决/封存包保持 R6 状态；阶段 2 是否恢复、阶段 3 是否启动由固定 reviewer 复核/人类终审决定。
