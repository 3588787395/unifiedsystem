"""函数公式库（设计规范 v1.4 §13）。

四个函数族模块，纯 Python 标准库实现，不 import engine，不引入第三方库：
- family_a：形态 A，无状态纯函数；
- family_b：形态 B，增量滚动函数，签名 (window_state, x, params) -> (window_state', y)；
- family_c：形态 C，横截面函数，视图为 list 或 dict；
- family_d：形态 D，优化与矩阵函数，仅周期性调用，绝不放事件热点路径。

状态归属（§13.5）：形态 B 的 window_state 由调用方（统一体）存 L 槽并随快照
持久化；本包各模块无模块级可变状态、无全局缓存、无运行时函数注册表。
"""
