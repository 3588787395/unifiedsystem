# -*- coding: utf-8 -*-
"""任务 12（P1-12 AI 面板）：AiGatewayBody——AI 工具网关统一体
（doc C §9:348「AI 工具网关 AiGatewayBody（控制角色，白名单工具）」；
§7.1:267-278 十一工具白名单；§7.2:287-295 七步流；§7.3:301-309 九机制；
doc D §3.14:213-223 AI 面板「AI 只能调 Definition API 受限子集」）。

白名单十一工具（doc C §7.1:267-278 逐字，AI_TOOLS 唯一源）：
  readDefinition(id) / searchDefinitions(query) /
  proposeDefinition(create|update, patch, rationale) / validateDefinition(id) /
  testDefinition(id, suites) / generatePreview(id, targets) /
  diffDefinitions(a, b) / explainProblem(problemId) / suggestFix(problemId) /
  createTestCase(id, case) / proposeMigration(id, from, to)

五禁负向边界（doc C §7.1:280-285，tests/test_ai_gateway.py 断言）：
  ①无第 12 工具（白名单外名字一律拒绝——call_tool 抛 UnknownAiToolError，
    HTTP 404）；②不写生成物（generatePreview 纯算 generate_artifact 摘要，
    不调 write_artifact_tree——生成物目录零新增文件）；③不改快照库
    （全部工具零写：不调 DefinitionStore 任一写方法——definitions/ 逐字节
    不变）；④不绕校验发布（无发布/合并工具——采纳走既有 PATCH
    /api/definitions/{id}（operator=ai_gateway），经 RegistryBody 乐观锁＋
    全字段校验＋审计留痕）；⑤不碰引擎与注册表内部（本类不 import 引擎内部、
    不触碰 RegistryBody._HANDLERS——只经 store 只读 API 面与纯函数）。

七步流映射（doc C §7.2:287-295，诚实口径）：
  步 1 读定义与问题＝readDefinition/searchDefinitions/explainProblem；
  步 2 产出 patch＋理由＋预期影响＝proposeDefinition（提案 payload 必带
  非空 rationale；返回合并预览＋修改报告四项——§7.2:293 定义 diff＋生成
  diff＋测试结果＋风险标记）；步 3「应用 patch 到临时分支」＝提案预览
  不落盘（merged 仅内存合并，applied 恒 False——本系统无 LLM 亦无临时
  分支文件面，采纳即人工经 PATCH 走唯一写路径，见步 4-6）；步 4 自动
  校验＝提案内嵌 validate_body_definition 预检（schema/linter 预览零写）；
  步 5 修改报告＝proposal.report 四项；步 6 人工审查＝UI 采纳/拒绝按钮
  （拒绝弃案；采纳发起 PATCH，审查视图 dsReviewOpen 同屏 diff——doc D
  §3.10 联动）；步 7 通过后合并＝RegistryBody.update_definition 落库
  （rev+1 版本层快照；失败/拒绝即原记录不动——回滚基于定义版本 §7.3⑧）。

九机制承接（doc C §7.3:301-309）：③乐观锁（提案携带 baseRev＝记录当前
rev，采纳 PATCH 必须带 expectedVersion＝baseRev）；④patch 而非整文件替换
（proposeDefinition 只收顶层键覆盖 patch——与 update_definition 同合并
语义）；⑥自动测试门禁（testDefinition 只读跑套件 run_test_suites 两段式
第一段，状态守卫同 tester 体；发布门禁不变）；⑦风险标记（risks＝
diff_breaking 四类＋模块开关差集）；⑧回滚基于定义版本（rev 版本层
versions/<rev>-<version>.json 快照，提案 baseRev 即回滚锚点）；⑨审计
记录（采纳经 lifecycle 落 audit.jsonl，operator=ai_gateway——谁（人或
AI）、何时、改了什么、为什么）。①②⑤为本任务新增：①只能操作定义
（工具面全部作用于定义/记录，不触生成物落盘）；②白名单工具（AI_TOOLS
封闭元组）；⑤自动生成 diff（提案报告 definitionDiff 字段级自动组装）。

事件口径：订阅 sys.lifecycle 仅计数（received——排空链第六体，链序
registry→tester→gate→audit→definition_browser→ai_gateway；零产出——
produce 为空，不产生任何生命周期事件）。装配实例（run.py _mount）注入
DefinitionStore（store 只读面）；DSL 工厂实例（config/graph.py
_factory_ai_gateway）store=None（编译期结构体，白名单/角色同形）。

诚实披露（报告口径）：本系统无 LLM——网关为确定性结构化工具面（表单/
模板驱动），doc D §3.14「输入自然语言」按诚实约束不做伪自然语言理解
（UI 无自由文本 NL 输入框，disclosed in 任务报告）；createTestCase 仅
校验并回执用例草稿（无逐定义用例库，不落盘）；proposeMigration 返回
存在性检查＋步词汇表草案（迁移步骤须人工起草，写入走既有
write_migration 生命周期通道）。
"""

from __future__ import annotations

import copy

from config.graph import LIFECYCLE_STREAM
from engine.body import Body

AI_GATEWAY_BODY_ID = "ai_gateway"
# doc C §7.1:267-278 十一工具白名单（逐字；唯一源——HTTP /api/ai/tools
# 与 UI 工具清单均自此枚举）。封闭元组：白名单外即无第 12 工具。
AI_TOOLS = (
    "readDefinition",
    "searchDefinitions",
    "proposeDefinition",
    "validateDefinition",
    "testDefinition",
    "generatePreview",
    "diffDefinitions",
    "explainProblem",
    "suggestFix",
    "createTestCase",
    "proposeMigration",
)
# 提案类工具（call_tool 计入 proposals 计数；均为提案不落盘——五禁②③）。
AI_PROPOSAL_TOOLS = frozenset({
    "proposeDefinition", "createTestCase", "proposeMigration", "suggestFix",
})


class UnknownAiToolError(ValueError):
    """白名单外工具名（doc C §7.1:281 五禁①——无第 12 工具，HTTP 404）。"""


def _definition_field_diff(base_definition, head_definition):
    """字段级定义 diff（与 DefinitionStore.definition_diff 同口径，纯函数）。

    顶层键并集逐键比对：added/removed/changed（base/head 值原样深拷贝）；
    base 为 None（新建对空基线）＝全字段 added（/dev/null diff 语义）。
    """
    base_definition = base_definition if isinstance(base_definition, dict) else {}
    head_definition = head_definition if isinstance(head_definition, dict) else {}

    def _same(a, b):
        return copy.deepcopy(a) == copy.deepcopy(b)

    fields = []
    for key in sorted(set(base_definition) | set(head_definition)):
        in_base = key in base_definition
        in_head = key in head_definition
        if in_base and not in_head:
            fields.append({"field": key, "kind": "removed",
                           "base": copy.deepcopy(base_definition[key])})
        elif in_head and not in_base:
            fields.append({"field": key, "kind": "added",
                           "head": copy.deepcopy(head_definition[key])})
        elif not _same(base_definition[key], head_definition[key]):
            fields.append({"field": key, "kind": "changed",
                           "base": copy.deepcopy(base_definition[key]),
                           "head": copy.deepcopy(head_definition[key])})
    return fields


def _target_summary(artifact):
    """纯算产物摘要（generate_artifact 返回值的四字段裁剪；不含全文 text）。"""
    if not isinstance(artifact, dict):
        return None
    return {
        "target": str(artifact.get("target") or ""),
        "sha256": str(artifact.get("sha256") or ""),
        "hash": str(artifact.get("hash") or ""),
        "bytes": int(artifact.get("bytes") or 0),
    }


class AiGatewayBody(Body):
    """AI 工具网关体：控制角色，白名单工具（doc C §9:348）。

    十一工具全部只读或提案（五禁②③④）；写路径唯一——采纳走既有
    PATCH /api/definitions/{id}（RegistryBody.update_definition）。
    """

    def __init__(self, store=None):
        super().__init__(
            id=AI_GATEWAY_BODY_ID,
            subscribe=[LIFECYCLE_STREAM],
            produce=[],
            state={
                "received": 0,     # 承接的 sys.lifecycle 事件数（排空链第六体）
                "tool_calls": 0,   # 白名单工具调用次数
                "proposals": 0,    # 提案类工具调用次数（含拒绝前的提案）
                "last_tool": "",   # 最近一次工具名（无调用为空）
                "last_at": 0.0,    # 最近一次调用时间戳
            },
            fn=self._apply,
            label="AI 工具网关",
        )
        self.dsl_role = "控制角色，白名单工具"
        self.store = store
        # 不落盘（M5 同机制，MonitorBody 先例）：state 的 last_at 为墙钟浮点，
        # 破坏 store 确定性（xproc/恢复逐字节一致，tests/test_m6.py）——
        # 快照分片空投递；装配侧另经 _lifecycle_body_ids 双保险
        # （run.py _mount 任务 12）。
        self.snapshot_parts = lambda state: {}

    # ---- 批处理（engine 契约：只计数，零产出——不产生生命周期事件） ----

    def _apply(self, state, events):
        new_state = dict(state)
        new_state["received"] = int(new_state.get("received") or 0) + len(events)
        return (new_state, [])

    # ---- 工具面（白名单分发；doc C §7.1:267-278） ----

    def tools_view(self) -> dict:
        """白名单枚举视图（GET /api/ai/tools 数据源；count 恒 11）。"""
        return {
            "count": len(AI_TOOLS),
            "tools": list(AI_TOOLS),
            "role": self.dsl_role,
        }

    def call_tool(self, name, payload=None, operator="ai_gateway"):
        """白名单分发：名字不在 AI_TOOLS 一律 UnknownAiToolError（无第 12 工具）。

        返回 {tool, ok, result, operator}；工具内域错（定义不存在 404／
        乐观锁 409／校验失败 400／状态守卫 409）原样上抛由 HTTP 层映射。
        """
        name = str(name or "")
        if name not in AI_TOOLS:
            raise UnknownAiToolError(
                "未知 AI 工具 %r（白名单十一工具，doc C §7.1:281："
                "无第 12 工具；可用: %s）" % (name, ", ".join(AI_TOOLS))
            )
        handler = getattr(self, "_tool_" + name)
        result = handler(dict(payload or {}))
        self.state["tool_calls"] = int(self.state.get("tool_calls") or 0) + 1
        self.state["last_tool"] = name
        import time as _time
        self.state["last_at"] = _time.time()
        if name in AI_PROPOSAL_TOOLS:
            self.state["proposals"] = int(self.state.get("proposals") or 0) + 1
        return {
            "tool": name,
            "ok": True,
            "operator": str(operator or "ai_gateway"),
            "result": result,
        }

    def _require_store(self):
        if self.store is None:
            raise RuntimeError(
                "AI 网关未装配定义库（DSL 工厂实例无 store；"
                "装配实例见 run.py _mount——五禁⑤：工具面只经 store 只读 API）"
            )
        return self.store

    @staticmethod
    def _merge_patch(base_definition, patch):
        """顶层键覆盖合并（与 update_definition 同语义；id 不可改）。"""
        if not isinstance(patch, dict) or not patch:
            from config.definition_store import DefinitionValidationError
            raise DefinitionValidationError("patch 必须是非空 JSON 对象")
        merged = copy.deepcopy(base_definition if isinstance(base_definition, dict) else {})
        for key, value in patch.items():
            if key == "id" and value != merged.get("id"):
                raise DefinitionValidationError("定义 id 不可通过 patch 修改（identity 固定）")
            merged[key] = copy.deepcopy(value)
        return merged

    def _generation_diff_preview(self, base_definition, head_definition, targets):
        """生成 diff 预览（§7.2:293 第二项）：逐目标纯算哈希比对，零落盘。

        generate_artifact 纯函数（config/generate.py——确定性摘要）；
        不调 write_artifact_tree（五禁②：不写生成物）。定义未携带 graph
        时诚实空＋注记。
        """
        from config.generate import generate_artifact, TARGETS

        def _graph_of(definition):
            graph = (definition or {}).get("graph")
            return graph if isinstance(graph, dict) and graph else None

        base_graph = _graph_of(base_definition)
        head_graph = _graph_of(head_definition)
        wanted = [str(target) for target in targets] if targets else [
            str(target) for target in ((head_definition or {}).get("targets") or ["execution-plan"])]
        unknown = [target for target in wanted if target not in TARGETS]
        if unknown:
            raise ValueError(
                "未知生成目标 %s（可用: %s）"
                % (", ".join(unknown), ", ".join(TARGETS))
            )
        if head_graph is None:
            return [], "定义未携带 graph（生成 diff 需图 DSL；携带 graph 的定义才可比对）"
        rows = []
        for target in wanted:
            head_artifact = _target_summary(generate_artifact(head_graph, target))
            if base_graph is None:
                rows.append({"target": target, "kind": "added",
                             "base": None, "head": head_artifact})
                continue
            base_artifact = _target_summary(generate_artifact(base_graph, target))
            kind = "changed" if base_artifact["sha256"] != head_artifact["sha256"] else "unchanged"
            rows.append({"target": target, "kind": kind,
                         "base": base_artifact, "head": head_artifact})
        return rows, ""

    def _proposal_report(self, base_record, merged, targets=None):
        """修改报告四项（doc C §7.2:293）：定义 diff＋生成 diff＋测试结果＋风险标记。

        纯组装零写：definitionDiff 字段级（_definition_field_diff）；
        generationDiff 纯算哈希预览；testResults 取基线记录（提案不重跑——
        §7.3⑥ 门禁仍走 testDefinition/既有 run_tests）；risks＝diff_breaking
        四类（§7.3⑦ 风险标记）。
        """
        from config.definition_store import diff_breaking
        base_definition = (base_record or {}).get("definition") or None
        generation_diff, note = self._generation_diff_preview(
            base_definition, merged, targets)
        report = {
            "definitionDiff": _definition_field_diff(base_definition, merged),
            "generationDiff": generation_diff,
            "testResults": copy.deepcopy((base_record or {}).get("testResults")),
            "risks": copy.deepcopy(diff_breaking(base_definition, merged))
            if base_definition is not None else [],
        }
        return report, note

    # ---- 十一工具实现（doc C §7.1:267-278 逐字对应） ----

    def _tool_readDefinition(self, payload):
        """readDefinition(id)——读定义记录全字段（store.get 只读；不存在 404）。"""
        store = self._require_store()
        def_id = str(payload.get("id") or "")
        return store.get(def_id)

    def _tool_searchDefinitions(self, payload):
        """searchDefinitions(query)——索引检索（read_index 只读；空 query 全量）。"""
        store = self._require_store()
        query = str(payload.get("query") or "").strip().lower()
        index = store.read_index()
        records = index.get("records") or []
        if not query:
            return {"query": query, "count": len(records),
                    "records": copy.deepcopy(records)}
        matched = []
        for record in records:
            haystack = " ".join(
                str(record.get(field) or "")
                for field in ("id", "role", "status", "version")
            ).lower()
            if query in haystack:
                matched.append(dict(record))
        return {"query": query, "count": len(matched), "records": matched}

    def _tool_proposeDefinition(self, payload):
        """proposeDefinition(create|update, patch, rationale)——提案（§7.2 步 2）。

        create：patch 即新定义全量（id 必带）；update：payload.id 定位、patch
        顶层键覆盖合并（§7.3④）。提案不落盘（五禁②③：applied 恒 False）；
        返回合并预览＋schema 预检＋修改报告四项＋乐观锁基线（§7.3③）。
        rationale 必填非空（doc C §7.1「proposeDefinition(create|update,
        patch, rationale)」——理由留痕，采纳时随 PATCH operator 口径审计）。
        """
        from config.definition_store import validate_body_definition
        store = self._require_store()
        action = str(payload.get("action") or "").lower()
        if action not in ("create", "update"):
            raise ValueError(
                "proposeDefinition 的 action 必须为 create|update（doc C §7.1:271）"
            )
        rationale = str(payload.get("rationale") or "").strip()
        if not rationale:
            raise ValueError("proposeDefinition 必须携带非空 rationale（理由，doc C §7.1:271）")
        patch = payload.get("patch")
        if action == "create":
            merged = copy.deepcopy(patch) if isinstance(patch, dict) else {}
            def_id = str(merged.get("id") or "")
            if not def_id:
                raise ValueError("create 提案的 patch 必须携带 id（doc C §2.1 定义 id）")
            exists = False
            base_record = None
            try:
                base_record = store.get(def_id)
                exists = True
            except Exception:
                exists = False
            schema_errors = list(validate_body_definition(merged))
            report, note = self._proposal_report(None, merged, payload.get("targets"))
            return {
                "action": "create",
                "id": def_id,
                "rationale": rationale,
                "impact": copy.deepcopy(payload.get("impact") or {}),
                "conflict": exists,
                "conflictNote": (
                    "定义已存在（create 将被拒绝：重复 id 409——须改走 update）"
                    if exists else ""
                ),
                "baseRev": None,
                "baseVersion": None,
                "merged": merged,
                "schemaErrors": schema_errors,
                "report": report,
                "generationNote": note,
                "applied": False,
                "adopt": None,
            }
        def_id = str(payload.get("id") or "")
        base_record = store.get(def_id)
        base_definition = base_record.get("definition") or {}
        merged = self._merge_patch(base_definition, patch)
        schema_errors = list(validate_body_definition(merged))
        report, note = self._proposal_report(base_record, merged, payload.get("targets"))
        return {
            "action": "update",
            "id": def_id,
            "rationale": rationale,
            "impact": copy.deepcopy(payload.get("impact") or {}),
            "baseStatus": str(base_record.get("status") or ""),
            "baseRev": int(base_record.get("rev") or 0),
            "baseVersion": str(base_record.get("version") or ""),
            "merged": merged,
            "schemaErrors": schema_errors,
            "report": report,
            "generationNote": note,
            "applied": False,
            "adopt": {
                "method": "PATCH",
                "api": "/api/definitions/%s" % def_id,
                "body": {
                    "patch": copy.deepcopy(patch),
                    "expectedVersion": int(base_record.get("rev") or 0),
                    "operator": "ai_gateway",
                },
                "note": "采纳即人工经唯一写路径（乐观锁 §7.3③；审计 operator=ai_gateway §7.3⑨）",
            },
        }

    def _tool_validateDefinition(self, payload):
        """validateDefinition(id)——schema＋linter 预检（纯，不推进状态）。"""
        from bodies.designer import ValidatorBody
        store = self._require_store()
        record = store.get(str(payload.get("id") or ""))
        result = ValidatorBody.validate_definition_payload(
            record.get("definition") or {})
        result["status"] = str(record.get("status") or "")
        result["rev"] = int(record.get("rev") or 0)
        return result

    def _tool_testDefinition(self, payload):
        """testDefinition(id, suites)——只读跑套件（run_test_suites 两段式第一段）。

        状态守卫同 tester 体（Generated/Tested 才可跑——§7.3⑥ 自动测试
        门禁；Draft/Validated 拒绝 409）。零写：结果不落盘不回写记录。
        """
        store = self._require_store()
        suites = payload.get("suites")
        if suites is not None and not isinstance(suites, list):
            raise ValueError("suites 必须是套件名列表（doc C §5.1 八层表子集）")
        return store.run_test_suites(
            str(payload.get("id") or ""), suites, operator="ai_gateway")

    def _tool_generatePreview(self, payload):
        """generatePreview(id, targets)——逐目标纯算生成摘要预览（五禁②零落盘）。

        确定性摘要 sha256/hash/bytes（generate_artifact 纯函数）；不调
        write_artifact_tree——生成物目录零新增文件（tests/test_ai_gateway
        前后对照断言）。未知目标 400（ValueError）。
        """
        from config.generate import generate_artifact, TARGETS
        store = self._require_store()
        record = store.get(str(payload.get("id") or ""))
        definition = record.get("definition") or {}
        graph = definition.get("graph")
        if not isinstance(graph, dict) or not graph:
            from config.definition_store import DefinitionValidationError
            raise DefinitionValidationError(
                "定义未携带 graph（生成需要图 DSL；携带 graph 的定义才可 "
                "generate/preview，任务 4.1）")
        targets = payload.get("targets")
        wanted = [str(target) for target in targets] if targets else [
            str(target) for target in (definition.get("targets") or ["execution-plan"])]
        unknown = [target for target in wanted if target not in TARGETS]
        if unknown:
            raise ValueError(
                "未知生成目标 %s（可用: %s）" % (", ".join(unknown), ", ".join(TARGETS))
            )
        previews = []
        for target in wanted:
            artifact = generate_artifact(graph, target)
            previews.append(_target_summary(artifact))
        return {
            "id": str(record.get("id") or ""),
            "status": str(record.get("status") or ""),
            "preview": True,
            "written": False,
            "note": "纯算预览（sha256/bytes 与 generate 落盘产物同源；零写——五禁②）",
            "targets": previews,
        }

    def _tool_diffDefinitions(self, payload):
        """diffDefinitions(a, b)——两定义字段级 diff＋风险标记（纯读）。"""
        from config.definition_store import diff_breaking
        store = self._require_store()
        left = store.get(str(payload.get("a") or ""))
        right = store.get(str(payload.get("b") or ""))
        left_definition = left.get("definition") or {}
        right_definition = right.get("definition") or {}
        return {
            "a": {"id": str(left.get("id") or ""), "version": str(left.get("version") or ""),
                  "rev": int(left.get("rev") or 0), "status": str(left.get("status") or "")},
            "b": {"id": str(right.get("id") or ""), "version": str(right.get("version") or ""),
                  "rev": int(right.get("rev") or 0), "status": str(right.get("status") or "")},
            "definitionDiff": _definition_field_diff(left_definition, right_definition),
            "risks": copy.deepcopy(diff_breaking(left_definition, right_definition)),
        }

    # ---- 问题解释/修复建议（problemId＝linter 规则 id 或设计器级问题码） ----

    _EXTRA_PROBLEMS = {
        "DS-COMPILE-01": {
            "title": "图编译失败",
            "level": "error",
            "description": "图 DSL 编译失败（config.graph.compile_graph 抛出）：按编译错误定位节点/流声明。",
            "fix": "按编译错误信息修正 DSL（节点 type/流 schema/订阅产出声明），再重新编译。",
        },
        "DS-CYCLE-01": {
            "title": "设计器反馈环",
            "level": "error",
            "description": "设计器反馈环（user.input→designer→…→user.input 非延迟环）：反馈未显式延迟。",
            "fix": "在反馈路径上引入显式延迟体（delay/snapshot 语义）或断开环边。",
        },
    }

    def _problem_entry(self, problem_id):
        """problemId → 问题条目（config/linter.py RULES ＋ 设计器级问题码）。"""
        from config.linter import RULES
        problem_id = str(problem_id or "").strip()
        for rule in RULES:
            if str(rule.get("id") or "") == problem_id:
                return {
                    "problemId": problem_id,
                    "title": str(rule.get("title") or ""),
                    "level": str(rule.get("level") or ""),
                    "description": str(rule.get("description") or ""),
                    "source": "linter",
                }
        extra = self._EXTRA_PROBLEMS.get(problem_id)
        if extra is not None:
            entry = {"problemId": problem_id, "source": "designer"}
            entry.update(copy.deepcopy(extra))
            return entry
        raise ValueError(
            "未知问题 id %r（可用：linter 规则 L1-L10/E-PORT-* 或设计器级 "
            "DS-COMPILE-01/DS-CYCLE-01）" % (problem_id,)
        )

    def _tool_explainProblem(self, payload):
        """explainProblem(problemId)——问题解释（规则元数据，确定性零推理）。"""
        return self._problem_entry(payload.get("problemId"))

    def _tool_suggestFix(self, payload):
        """suggestFix(problemId)——修复建议（规则级确定性模板；非自由生成）。"""
        entry = self._problem_entry(payload.get("problemId"))
        entry["suggestion"] = str(entry.pop("fix") or "")
        entry["note"] = "确定性修复建议（规则级模板；采纳仍须走 proposeDefinition→人工审查）"
        return entry

    def _tool_createTestCase(self, payload):
        """createTestCase(id, case)——用例草稿校验（提案；无逐定义用例库不落盘）。

        case 形状 {name, input, expected}（name 非空；input/expected 为
        JSON 对象——doc C §5.2 套件用例口径）。返回已校验草稿；落盘/
        并入套件不在白名单工具面（诚实披露：写入走既有套件定义面）。
        """
        store = self._require_store()
        record = store.get(str(payload.get("id") or ""))
        case = payload.get("case")
        if not isinstance(case, dict):
            raise ValueError("case 必须是 JSON 对象 {name, input, expected}")
        name = str(case.get("name") or "").strip()
        if not name:
            raise ValueError("case.name 必须非空（doc C §5.2 用例命名）")
        for field in ("input", "expected"):
            if not isinstance(case.get(field), dict):
                raise ValueError("case.%s 必须是 JSON 对象（doc C §5.2 套件用例口径）" % field)
        draft = {
            "definitionId": str(record.get("id") or ""),
            "case": {
                "name": name,
                "input": copy.deepcopy(case["input"]),
                "expected": copy.deepcopy(case["expected"]),
            },
            "valid": True,
            "applied": False,
            "note": "用例草稿（无逐定义用例库，不落盘——五禁③；并入套件走既有套件定义面）",
        }
        return draft

    def _tool_proposeMigration(self, payload):
        """proposeMigration(id, from, to)——迁移提案（存在性检查＋步词汇表草案）。

        已存在指向 to 的迁移脚本（has_migration 只读）→ exists=True 提示
        重复；否则返回步词汇表草案（config/migration.py STEP_OPS；步骤
        须人工起草——写入走既有 write_migration 生命周期通道，五禁④）。
        """
        from config.migration import STEP_OPS, MIGRATION_MAX_STEPS
        store = self._require_store()
        def_id = str(payload.get("id") or "")
        from_version = str(payload.get("from") or "")
        to_version = str(payload.get("to") or "")
        if not from_version or not to_version:
            raise ValueError("proposeMigration 必须携带 from/to 版本（doc C §7.1:277）")
        store.get(def_id)  # 存在性检查（不存在 404）
        exists = store.has_migration(def_id, to_version)
        return {
            "id": def_id,
            "from": from_version,
            "to": to_version,
            "exists": bool(exists),
            "existing": store.migration_names(def_id),
            "stepOps": list(STEP_OPS),
            "maxSteps": int(MIGRATION_MAX_STEPS),
            "draft": [],
            "applied": False,
            "note": (
                "迁移步骤须人工起草（步词汇表 stepOps；写入走既有 "
                "write_migration 生命周期通道）"
            ),
        }
