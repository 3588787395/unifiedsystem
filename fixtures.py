# -*- coding: utf-8 -*-
"""fixtures：函数页 fn.ref 演示库（任务 8 / P1-8）。

函数页「fn.ref 下拉取 fixtures」的数据源（GET /api/designer/fixtures →
System.designer_fixtures 动态枚举本模块公开可调用对象）；resolve_body_fn
（config/graph.py）在编译期按 ``fixtures:fxN`` 形 ref 经 importlib 导入并
getattr 解析为运行体函数。

契约（同 fn 声明语义，config/graph.py resolve_body_fn / run_body_fn）：

  fn(state, events) -> 新 state 或 (state, out_events)

三个演示函数全部确定性（无随机、无时钟、无 I/O）：

  fx1 计数器   —— state.count += len(events)，返回新 state（无出事件）；
  fx2 透传     —— 返回 (state 原样, [])，演示二元组「零出事件」形态；
  fx3 事件回显 —— 返回 (state 原样, list(events))，演示二元组「原样回显
                  出事件」形态。

「新建 fn.ref 体并跑通」（checklist 8.4 验收）的推荐入口即 fx1：免订阅/
产出声明也能在编译期解析成功并挂载运行。
"""

from __future__ import annotations

__all__ = ["fx1", "fx2", "fx3"]


def fx1(state, events):
    """计数器演示：state.count 累加本轮事件数，返回新 state（无出事件）。"""
    current = state.get("count", 0) if isinstance(state, dict) else 0
    if not isinstance(current, (int, float)):
        current = 0
    return {"count": current + len(events)}


def fx2(state, events):
    """透传演示：返回 (state 原样, [])——二元组形态、零出事件。"""
    return (state, [])


def fx3(state, events):
    """事件回显演示：返回 (state 原样, list(events))——二元组形态、原样回显。"""
    return (state, list(events))
