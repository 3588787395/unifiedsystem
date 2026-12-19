# 核心引擎与元统一体从无到有规范

## Why

现有 docs/ 目录下 23 份文档（需求 v0.7 到 v18.0）详细描述了量化交易统一体架构，但缺乏可直接执行的"从零到一"统一体引擎与元统一体生成器实现规范。本规范将核心引擎（Engine）与元统一体（Meta-Body/Generator）的核心能力收敛为可落地的 spec，作为后续代码实现的唯一权威基线。

## What Changes

- 新增 `plan/.trae/specs/build-core-engine-meta-body/` 下的规范三件套（spec.md、tasks.md、checklist.md）
- 明确核心引擎的五件事（事件投递、背压传导、字节级树形快照存取、图版本切换、唯一定时器触发）
- 明确统一体 8 个固定协议（FP1 身份、FP2 契约、FP3 状态、FP4 订阅、FP5 产出、FP6 定时、FP7 描述、FP8 自测）
- 明确统一体六槽 state（L/E/C/B/S/V）与五段 fn（收/路/调/算/发）
- 明确元统一体作为唯一手写统一体，其他统一体由它按配置生成（定义即数据，生成即产物，产物不可手改）
- 不修改任何既有代码文件（全新 spec 规范，不触及 engine/、sdk/、bodies/ 等已有目录）

## Impact

- Affected specs: `plan/meta_protocol_unified_implementation.md`、`meta_protocol_atomic_stability.md` 等 plan 文档
- Affected code: 待实现阶段，本 spec 仅定义规范，不触碰 engine/、sdk/、bodies/、config/ 等已有目录

## ADDED Requirements

### Requirement: 核心引擎五件事

系统 SHALL 只包含一个引擎、一个事件循环、一个统一体签名 `fn(state, [events]) -> (state, [events])`；引擎代码行数 SHALL 与统一体数量、流数量、事件类型数量无关。

#### Scenario: 引擎循环无 kind 分派
- **WHEN** 统一体注册到引擎并产生事件
- **THEN** 引擎按订阅表投递，不按事件 kind 或统一体 role 分派，引擎不解析 state 内容

#### Scenario: 唯一定时器先续订再发布
- **WHEN** 定时器触发时刻到达
- **THEN** 先将 `now + interval` 续订到堆（若 `next <= end_time`），再发布 TimerEvent；统一体 SHALL NOT 返回 next_trigger，不参与续订

### Requirement: 统一体 8 个固定协议（FP1–FP8）

系统 SHALL 定义统一体的 8 个固定协议插槽：FP1 身份、FP2 契约、FP3 状态、FP4 订阅、FP5 产出、FP6 定时、FP7 描述、FP8 自测。

#### Scenario: 统一体身份不可为空
- **WHEN** 注册统一体
- **THEN** 必须提供 id、role、version，不可为空

### Requirement: 六槽 state 与五段 fn

系统 SHALL 统一统一体 state 为六槽（L/E/C/B/S/V），fn 为五段（收/路/调/算/发）。

#### Scenario: fn 签名唯一
- **WHEN** 统一体被引擎调用
- **THEN** 签名必须为 `fn(state, [events]) -> (state, [events])`，无第二签名

### Requirement: 元统一体作为唯一手写统一体

系统 SHALL 元统一体作为唯一手写统一体，其他统一体由它按配置生成（定义即数据，生成即产物，产物不可手改）。

#### Scenario: 元统一体生成具体统一体
- **WHEN** 用户提供 GeneratorConfig
- **THEN** 元统一体生成 BodyDefinition 与产物代码，具体统一体不手写

## MODIFIED Requirements

无。

## REMOVED Requirements

无。