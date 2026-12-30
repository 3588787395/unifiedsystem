# 验收清单

- [x] 主页面源码不含 `/api/state`、`/api/events`、`schemaColor`、`portClass`、`eventShape`、`animateMotion`。
- [x] 主页面只通过 `/api/render-events` 接收显示数据；定义/操作请求走 `/api/update`、`/api/create`、`/api/run` 等意图/定义 API；工作流/完成六件事/定义流水线面板不直接拉取 `/api/completion`、`/api/generate`、`/api/review`、`/api/test-layers`、`/api/audit`、`/api/collab`、`/api/ai/suggest` 等面板数据。
- [x] `visual_profile` 对不同 role/fn 返回不同 `silhouette` 与 `palette`，且不含字符串 hash。
- [x] 画布中至少出现两类不同轮廓卡片；源/汇/算子/池/复合/定时/视图/协议函数各有可识别轮廓与徽标。
- [x] schema 颜色、event kind 粒子形状、端口族 marker、sem 线型、背压端口边框来自固定映射并可图例查看。
- [x] 卡片具备固定头部/端口/计数/state/fn/timer/children/测试/异常区域；无字段显示“—”，不隐藏。
- [x] 三层结界为真实嵌套图元：协议汽泡在最外，色身在中层，生活环境在内层；被拦配置红色在泡外并带规则编号。
- [x] 粒子来自真实流量；无流量不出现运动粒子。
- [x] 点击卡片后检查器显示对应对象；修改 limit 后画布文本和帧序号更新且 SSE 延迟 <100ms。
- [x] 检查器支持参数、state schema、端口、模块 11 开关依赖提示、timer、children、DSL/JSON；含 `#inp-state` 或等价状态编辑。
- [x] 底部 8 面板、AI、命令面板、图例、调试 ENOT/UPF、状态栏、模式切换、撤销重做/发布/回滚为真实交互。
- [x] 右键空白创建事件/流/函数/分组/层/便签写入候选配置并反映到帧。
- [x] `/terminal` 固定显示终端兼容；`META_UI` 画布/四层/8 图元不退化。
- [x] 相关 pytest/Playwright 通过，未通过项明确列出；不宣称设计全条款或 L5 审批完成。
