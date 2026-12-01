# -*- coding: utf-8 -*-
"""任务 10（P1-10）：测试面板分类学——八层表（doc C §5.1:190-201）＋ H10 失败详情四项。

MF-13 测试面板的唯一分类学源（纯数据模块，零依赖零 I/O）：

  - TEST_LAYERS：八层表（层/内容/触发逐字 doc C §5.1:190-201）——契约/快照/
    属性/模块/集成/回放/生成一致性/删除检验；顺序即表序。删除检验执行面
    已由任务 20 交付（runnable=True；union_task=20 保留交付出处机器可读），
    执行走 POST /api/definitions/{id}/deletion-check（run_deletion_check
    真删真恢复无回归门）；可执行七层与 DefinitionStore.TEST_SUITES 同
    词汇表（词汇表源在此，store 导入同源——契约层并 doc C §5.1:194 的
    签名/输入输出 schema/生命周期三查）。
  - FAILURE_FIELDS：失败详情四项（doc D H10:299——输入/期望/实际/diff），
    DefinitionStore 套件失败记录与 ui/ops.js H10 渲染同源字段名。
  - test_layer_view()：GET /api/test/panel 的 layers 字段视图（深拷贝防污染）。
"""

from __future__ import annotations

# 失败详情四项（doc D H10:299：失败详情含输入/期望/实际/diff）
FAILURE_FIELDS = ("input", "expected", "actual", "diff")

# 可执行套件词汇表（八层中的七层；删除检验不是套件——执行面为
# run_deletion_check 无回归门，不入套件词汇表，任务 20 口径）。
# 契约层并签名/输入输出 schema/生命周期三查（doc C §5.1:194）。
TEST_SUITES = (
    "contract",     # 契约：签名/输入输出 schema/生命周期
    "snapshot",     # 快照：给定 state+事件→确定性输出
    "property",     # 属性：随机事件序列下不变式成立
    "modules",      # 模块：每个模块开关组合下行为正确
    "integration",  # 集成：与其他统一体经事件流协作正确
    "replay",       # 回放：定义版本+快照+事件重放→一致
    "generation",   # 生成一致性：产物哈希==重新生成哈希
)

# 八层表（doc C §5.1:190-201 逐字；8=七套件层＋删除检验层——任务 20 交付执行面）
TEST_LAYERS = (
    {"id": "contract", "name": "契约", "runnable": True,
     "content": "签名/输入输出 schema/生命周期", "trigger": "定义变更"},
    {"id": "snapshot", "name": "快照", "runnable": True,
     "content": "给定 state+事件→确定性输出", "trigger": "定义变更"},
    {"id": "property", "name": "属性", "runnable": True,
     "content": "随机事件序列下不变式成立", "trigger": "定义变更/定时"},
    {"id": "modules", "name": "模块", "runnable": True,
     "content": "每个模块开关组合下行为正确", "trigger": "模块变更"},
    {"id": "integration", "name": "集成", "runnable": True,
     "content": "与其他统一体经事件流协作正确", "trigger": "依赖变更"},
    {"id": "replay", "name": "回放", "runnable": True,
     "content": "定义版本+快照+事件重放→一致", "trigger": "发布前"},
    {"id": "generation", "name": "生成一致性", "runnable": True,
     "content": "产物哈希==重新生成哈希", "trigger": "每次提交"},
    # 删除检验（任务 20 交付执行面：删除该定义，其他定义仍生成与测试）——
    # runnable=True 翻转（执行走 run_deletion_check）；union_task=20 保留
    # 交付出处机器可读（任务 10 并集时代的出处标记，历史契约不删）
    {"id": "deletion", "name": "删除检验", "runnable": True, "union_task": 20,
     "content": "删除该定义，其他定义仍生成与测试", "trigger": "发布前"},
)


def test_layer_view() -> list:
    """八层表 JSON 视图（GET /api/test/panel 的 layers 字段；dict 深拷贝防调用方污染）。"""
    return [dict(layer) for layer in TEST_LAYERS]
