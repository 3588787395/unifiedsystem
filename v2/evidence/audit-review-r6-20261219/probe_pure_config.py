#!/usr/bin/env python3
"""只读探针：验证“后续只能配置、不再手写代码”的纯配置可延伸能力是否具备。
不修改任何生产配置/锁/审批/历史裁决；仅在内存中构造探针配置并调用现有校验/资源层。"""
import json, re, sys
from pathlib import Path
ROOT = Path('/home/user/Doubao/chats/38461119290187010/unifiedsystem')
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))
out = {}
# 1. CLI 能力清单
cli = (ROOT/'v2/cli.py').read_text(encoding='utf-8')
out['cli_commands'] = sorted(set(re.findall(r'def (cmd_\w+)\(', cli)))
out['cli_can_write_config'] = bool(re.search(r'write_text|open\([^)]*["\']w|yaml\.dump|save_config|PUT|POST', cli))
# 2. UI 写能力/可执行请求类型
term_js = (ROOT/'v2/terminal/static/terminal.js').read_text(encoding='utf-8')
server = (ROOT/'v2/terminal/server.py').read_text(encoding='utf-8')
idx = (ROOT/'v2/terminal/static/index.html').read_text(encoding='utf-8')
out['ui_toolbar_buttons'] = re.findall(r'<button[^>]*id="([^"]+)"[^>]*>([^<]+)</button>', idx)
out['ui_ws_send_types'] = sorted(set(re.findall(r"type:\s*'([a-zA-Z0-9_-]+)'", term_js)))
out['server_respond_types'] = sorted(set(re.findall(r'kind\s*==\s*"([a-zA-Z0-9_-]+)"', server)))
out['server_has_post_put_delete'] = bool(re.search(r'do_POST|do_PUT|do_DELETE', server))
# 3. 元统一体产物是否为可执行代码/是否被运行期加载
meta = (ROOT/'v2/meta/meta_body.py').read_text(encoding='utf-8')
out['meta_render_artifact_writes'] = 'generated.txt' if 'render_artifact' in meta else 'missing'
sample = ROOT/'v2/artifacts/tick_source.generated.txt'
if sample.exists():
    txt = sample.read_text(encoding='utf-8')
    out['artifact_sample'] = {'file': str(sample.relative_to(ROOT)), 'bytes': sample.stat().st_size,
        'first_lines': txt.splitlines()[:6], 'is_python_source': txt.lstrip().startswith(('"""', 'def ', 'import ', 'from ', '#!')),
        'has_def_or_class': bool(re.search(r'^\s*(def|class|async def)\s', txt, re.M))}
# 4. 运行期资源来源：手写 operators.py 工厂 vs 生成产物
from v2.resources import operators
from v2.resources.loader import ResourceLoader
out['resource_schemas'] = len(operators.RESOURCE_SCHEMAS)
out['resource_factory_handwritten'] = 'v2/resources/operators.py' if (ROOT/'v2/resources/operators.py').exists() else None
out['operators_py_lines'] = len((ROOT/'v2/resources/operators.py').read_text(encoding='utf-8').splitlines())
# 5. 探针：纯配置新增一个业务算子（sdk.factor.rsi14），不改任何代码
from v2.meta.config_loader import load_config
cfg = load_config(ROOT/'v2/config')
probe_body = {
    'id': 'probe.rsi14', 'version': '1.0.0', 'title': 'RSI14 探针', 'fn': 'sdk.factor.rsi14',
    'params': {'window': 14}, 'state': {'schema': 'factor.rsi14', 'version': '1.0.0'},
    'subscribe': [{'stream': 'market.bars'}], 'produce': [{'stream': 'factor.ma20', 'payload': 'snapshot'}],
    'timer': {'specs': [{'kind': 'rsi', 'interval': 1, 'end_time': 'inf'}]},
    'ui': {'ui': {'title': 'title', 'fn': 'fn', 'role': 'role', 'in_port': {'field': 'subscribe'}, 'out_port': {'field': 'produce'}, 'state': {'field': 'state'}, 'timer': {'field': 'timer'}}, 'paramSchema': {'window': 14}}
}
try:
    fn = operators.factory('sdk.factor.rsi14', {'window': 14})
    probe_fn = {'ok': True, 'callable': callable(fn)}
except Exception as e:
    probe_fn = {'ok': False, 'error': f'{type(e).__name__}: {e}'}
out['probe_new_config_only_operator'] = probe_fn
# 6. UI 是否可到达生成/测试/发布：检查 terminal server 是否提供任何生成/测试/apply 路由
out['ui_has_generate_endpoint'] = any(t in out['ui_ws_send_types'] or t in out['server_respond_types'] for t in ('generate','apply','save-config','test','publish'))
# 7. 已配置的业务体与手写实现对应（全部业务体 fn 均来自 RESOURCE_SCHEMAS 手写注册表）
fns = []
for b in cfg.get('bodies', []):
    if b.get('id') in ('meta.self','term.display'): continue
    fns.append({'id': b.get('id'), 'fn': b.get('fn'), 'registered_in_operator_schemas': b.get('fn') in operators.RESOURCE_SCHEMAS})
out['configured_business_bodies'] = fns
out['all_business_bodies_depend_on_handwritten_registry'] = all(x['registered_in_operator_schemas'] for x in fns)
# 8. 结论
blockers = []
if not out['cli_can_write_config']: blockers.append('CLI 无配置写入/编辑命令，只有只读 check/apply/verify/render/run')
if not out['server_has_post_put_delete'] and not any(t in out['server_respond_types'] for t in ('generate','apply','save-config','test','publish')): blockers.append('显示终端无配置写入/生成/测试/发布接口，仅 process/respond 只读展示')
if not out['artifact_sample']['has_def_or_class']: blockers.append('meta.self 生成的 .generated.txt 只是 JSON 描述符，不是可执行统一体代码')
if not probe_fn['ok']: blockers.append('纯配置新增业务算子 sdk.factor.rsi14 失败：未注册实现需手写 v2/resources/operators.py')
if out['all_business_bodies_depend_on_handwritten_registry']: blockers.append('运行期业务实现全部依赖手写 operators.factory，而非生成产物/配置')
out['blockers'] = blockers
out['pure_config_ready'] = len(blockers) == 0
print(json.dumps(out, ensure_ascii=False, indent=2))
