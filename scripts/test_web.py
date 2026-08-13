"""数据分析工具自动化测试"""
import pandas as pd, numpy as np, os, tempfile, json, sys
from urllib.request import Request, urlopen
from urllib.parse import urlencode
import io

np.random.seed(42)
base = tempfile.gettempdir()
BASE_URL = "http://localhost:5000"

# ── 1. 生成测试数据 ──
df_num = pd.DataFrame({
    'score': np.random.normal(75, 15, 150).round(1),
    'hours': np.random.normal(20, 8, 150).round(1),
    'age': np.random.normal(35, 12, 150).round(0)
})
num_path = os.path.join(base, 'test_num.csv')
df_num.to_csv(num_path, index=False)

df_grp = pd.DataFrame({
    'value': np.concatenate([np.random.normal(70,10,50), np.random.normal(78,12,50), np.random.normal(65,15,50)]).round(1),
    'group': ['A']*50 + ['B']*50 + ['C']*50
})
grp_path = os.path.join(base, 'test_grp.csv')
df_grp.to_csv(grp_path, index=False)

print("=" * 60)
print("测试数据已生成")
print(f"  数值型: {num_path} ({len(df_num)}行)")
print(f"  分组型: {grp_path} ({len(df_grp)}行)")

# ── 2. 上传文件 ──
def upload_file(path, fname):
    boundary = '----TestBoundary'
    with open(path, 'rb') as f:
        body = f.read()
    header = f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{fname}"\r\nContent-Type: text/csv\r\n\r\n'.encode()
    footer = f'\r\n--{boundary}--\r\n'.encode()
    data = header + body + footer
    req = Request(f'{BASE_URL}/api/upload', data=data,
                  headers={'Content-Type': f'multipart/form-data; boundary={boundary}'})
    with urlopen(req) as resp:
        return json.loads(resp.read())

up = upload_file(num_path, 'test_num.csv')
if not up.get('success'):
    print(f"上传失败: {up}")
    sys.exit(1)
sid = up['sessionId']
fields = [f['name'] for f in up['fields']]
print(f"上传成功: {up['rowCount']}行 x {up['colCount']}列, 字段: {fields}")

# ── 3. 测试各分析方法 ──
def call_api(endpoint, body):
    data = json.dumps(body).encode('utf-8')
    req = Request(f'{BASE_URL}{endpoint}', data=data,
                  headers={'Content-Type': 'application/json'})
    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return {"success": False, "error": str(e)}

def test_method(method, params, label):
    body = {"sessionId": sid, "method": method, "params": params,
            "dataSource": {"fields": fields}}
    result = call_api('/api/analyze', body)
    success = result.get('success', False)
    data = result.get('data', {})
    stats = data.get('stats', {})

    # 检测 p 值
    p_keys = [k for k in stats.keys() if ('_p' in k or k.startswith('p_') or 'p_value' in k.lower() or k in ('F_p', 'f_pvalue', 'logrank_p'))]
    sig_count = sum(1 for k in p_keys if isinstance(stats.get(k), (int, float)) and stats[k] < 0.05)

    status = "[PASS]" if success else "[FAIL]"
    print("  {} {}: success={}, stats_fields={}, p_fields={}, sig_count={}".format(
        status, label, success, len(stats), len(p_keys), sig_count))
    if not success:
        print(f"       错误: {result.get('error', '未知')}")
    elif p_keys:
        for k in p_keys[:5]:
            print(f"       {k} = {stats.get(k)}")
    return result

print("\n" + "=" * 60)
print("分析方法测试")
print("=" * 60)

results = {}

# 描述统计
results['descriptive'] = test_method('descriptive',
    {'fields': ['score', 'hours']}, '描述统计')

# 正态性检验
results['normality'] = test_method('normality',
    {'fields': ['score', 'hours', 'age']}, '正态性检验')

# 关联分析
results['correlation'] = test_method('correlation',
    {'fields': ['score', 'hours', 'age']}, '关联分析')

# 假设检验 - 需重新上传分组数据
up2 = upload_file(grp_path, 'test_grp.csv')
sid2 = up2['sessionId']
fields2 = [f['name'] for f in up2['fields']]
print(f"\n分组数据上传: {up2['rowCount']}行, 字段: {fields2}")

body_h = {"sessionId": sid2, "method": "hypothesis",
          "params": {"fields": ['value'], "groupField": "group", "subMethod": "one_way_anova"},
          "dataSource": {"fields": fields2}}
r = call_api('/api/analyze', body_h)
success = r.get('success', False)
stats = r.get('data', {}).get('stats', {})
p_keys = [k for k in stats.keys() if ('_p' in k or 'p_value' in k)]
print("  [{}] 假设检验(ANOVA): success={}, stats={}, p_fields={}".format(
    'PASS' if success else 'FAIL', success, len(stats), len(p_keys)))
for k in p_keys:
    print(f"       {k} = {stats.get(k)}")

# 回归分析 - 用第一个数据集的 sid
body_r = {"sessionId": sid, "method": "regression",
          "params": {"dependentVar": "score", "independentVars": ["hours", "age"], "subMethod": "multiple_linear"},
          "dataSource": {"fields": fields}}
r = call_api('/api/analyze', body_r)
success = r.get('success', False)
stats = r.get('data', {}).get('stats', {})
p_keys = [k for k in stats.keys() if (k.startswith('p_') or k == 'F_p')]
print("  [{}] 回归分析: success={}, p_fields={}".format(
    'PASS' if success else 'FAIL', success, len(p_keys)))
for k in sorted(p_keys)[:6]:
    print(f"       {k} = {stats.get(k)}")

# 因子分析
results['factor'] = test_method('factor',
    {'fields': ['score', 'hours', 'age'], 'n_factors': 2}, '因子分析')

# ── 4. 前端页面检查 ──
print("\n" + "=" * 60)
print("前端页面检查")
print("=" * 60)

req = Request(BASE_URL)
with urlopen(req) as resp:
    html = resp.read().decode('utf-8')

checks = {
    '_sigMark': '显著性标注函数',
    '_isPvalueKey': 'p值检测函数',
    '_collectSignificant': '显著发现收集函数',
    'sc-sig': '显著卡片CSS类',
    '显著发现汇总': '显著发现汇总文本',
    'renderResult': '结果渲染函数',
    'renderBatchResult': '批量结果渲染函数',
    'pn-c-inner': '居中容器',
    'max-width:900px': '最大宽度限制',
}
for keyword, desc in checks.items():
    found = keyword in html
    print("  [{}] {}: {}".format('OK' if found else 'XX', desc, 'found' if found else 'MISSING'))

# ── 5. 汇总 ──
print("\n" + "=" * 60)
print("测试汇总")
print("=" * 60)
total = len(results) + 2  # +2 for hypothesis and regression
passed = sum(1 for r in list(results.values()) if r.get('success'))
# hypothesis and regression already counted above
passed += (1 if r.get('success') else 0)  # hypothesis or regression (last r)
all_html_ok = all(kw in html for kw in checks)
print(f"  API测试: {passed}/{total} 通过")
print("  前端检查: {}".format('ALL PASS' if all_html_ok else 'HAS MISSING'))
