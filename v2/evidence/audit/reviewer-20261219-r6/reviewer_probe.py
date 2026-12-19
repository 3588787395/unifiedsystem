#!/usr/bin/env python3
"""reviewer 独立只读探针（不沿用 lead 结论，独立读源码 + 独立调用资源层）。
不写生产配置/代码/锁/审批；不创建任何磁盘文件。仅内存构造调用。"""
import json, re, sys, pathlib, hashlib

ROOT = pathlib.Path('/home/user/Doubao/chats/38461119290187010/unifiedsystem')
sys.path.insert(0, str(ROOT))
out = {}

def rd(p):
    return (ROOT / p).read_text(encoding='utf-8')

# ---- A. CLI ----
cli = rd('v2/cli.py')
out['cli_commands'] = sorted(set(re.findall(r'def (cmd_\w+)\(', cli)))
out['cli_write_config_indicators'] = bool(re.search(
    r"write_text|open\([^,)]*['\"]w|yaml\.dump|save_config|\.dump\(", cli))
# cmd_apply 实际写盘目标：仅 .generated.txt 产物（核对 pipeline.generate）
pipe = rd('v2/pipeline.py')
_gen_body = pipe.split('def generate')[1].split('def verify_artifacts')[0]
out['pipeline_generate_writes_artifact_only'] = bool(
    re.search(r'path\.write_text\(row\["content"\]', _gen_body)) and '.generated.txt' in _gen_body and 'body.yaml' not in _gen_body

# ---- B. UI / server ----
server = rd('v2/terminal/server.py')
term_js = rd('v2/terminal/static/terminal.js')
idx = rd('v2/terminal/static/index.html')
out['server_http_methods'] = sorted(set(re.findall(r'do_(GET|POST|PUT|DELETE)', server)))
out['server_has_post_put_delete'] = bool(re.search(r'do_POST|do_PUT|do_DELETE', server))
out['server_ws_kinds'] = sorted(set(re.findall(r'kind\s*==\s*"([^"]+)"', server)))
out['ui_send_types'] = sorted(set(re.findall(r"sock\.send\([^)]*type:\s*'([^']+)'", term_js)))
out['ui_has_fetch_xhr'] = bool(re.search(r'fetch\(|XMLHttpRequest|method:\s*["\'](POST|PUT|DELETE)', term_js))
out['ui_toolbar_buttons'] = re.findall(r'<button[^>]*id="([^"]+)"[^>]*>([^<]+)</button>', idx)
out['ui_has_generate_endpoint'] = any(t in out['server_ws_kinds'] for t in
                                      ('generate', 'apply', 'save-config', 'test', 'publish'))

# ---- C. 产物 ----
art = ROOT / 'v2/artifacts'
art_rows = []
for f in sorted(art.glob('*.generated.txt')):
    t = f.read_text(encoding='utf-8')
    art_rows.append({
        'file': f.name, 'bytes': f.stat().st_size,
        'is_python_source': bool(re.match(r'\s*("""|def |import |from |#!)', t)),
        'has_def_or_class': bool(re.search(r'^\s*(def|class|async def)\s', t, re.M)),
        'first_line': t.splitlines()[0] if t.splitlines() else ''})
out['artifacts'] = art_rows
out['artifacts_all_descriptors'] = all(not r['has_def_or_class'] for r in art_rows)

# ---- D. 运行期资源 ----
from v2.resources import operators
out['resource_schemas'] = len(operators.RESOURCE_SCHEMAS)
out['operators_py_lines'] = len(rd('v2/resources/operators.py').splitlines())
out['schema_keys'] = sorted(operators.RESOURCE_SCHEMAS.keys())

# 独立复跑：纯配置新增 sdk.factor.rsi14（不注册、不写盘）
try:
    fn = operators.factory('sdk.factor.rsi14', {'window': 14})
    out['probe_rsi14'] = {'ok': True, 'callable': callable(fn)}
except Exception as e:
    out['probe_rsi14'] = {'ok': False, 'error': f'{type(e).__name__}: {e}'}

# 已配置业务体注册情况（从 config 读取，不修改）
from v2.meta.config_loader import load_config
cfg = load_config(ROOT / 'v2/config')
bodies = []
for b in cfg.get('bodies', []):
    if b.get('id') in ('meta.self', 'term.display'):
        continue
    bodies.append({'id': b.get('id'), 'fn': b.get('fn'),
                   'registered': b.get('fn') in operators.RESOURCE_SCHEMAS})
out['configured_business_bodies'] = bodies
out['all_registered_in_handwritten_registry'] = all(x['registered'] for x in bodies)

# ---- E. lead 探针只读性审计 ----
lead_probe = rd('v2/evidence/audit-review-r6-20261219/probe_pure_config.py')
out['lead_probe_write_calls'] = sorted(set(re.findall(
    r"write_text|open\([^,)]*['\"]w|yaml\.dump|save_config|\.dump\(", lead_probe)))

# ---- 阻断判定（独立） ----
blockers = []
if not out['cli_write_config_indicators']:
    blockers.append('CLI 无配置写入/编辑命令（cmd_apply 仅重生成产物描述符）')
if not out['server_has_post_put_delete'] and not out['ui_has_generate_endpoint']:
    blockers.append('终端无写配置/生成/测试/发布接口，仅 hello/detail/protocol-table 只读查询')
if out['artifacts_all_descriptors']:
    blockers.append('生成产物 .generated.txt 仅 JSON 描述符，非可执行统一体代码')
if not out['probe_rsi14']['ok']:
    blockers.append('纯配置新增算子 sdk.factor.rsi14 失败：需手写注册 operators.factory')
if out['all_registered_in_handwritten_registry']:
    blockers.append('12 个业务体实现全部依赖手写注册表，非配置/产物驱动')
out['blockers'] = blockers
out['pure_config_ready'] = len(blockers) == 0

print(json.dumps(out, ensure_ascii=False, indent=2))
