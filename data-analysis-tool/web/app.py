"""数据分析 Web 工具 — Flask 后端
启动: python app.py → http://localhost:5000
"""
import sys, os, re, json, base64, tempfile, shutil, uuid, logging, time
from datetime import datetime
from io import BytesIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
try:
    plt.rcParams["font.sans-serif"] = ["Noto Sans SC", "SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
except Exception: pass

from flask import Flask, request, jsonify, send_file
import pandas as pd
import numpy as np

# chardet 用于 CSV 编码检测，非必需依赖
try:
    import chardet
except ImportError:
    chardet = None

SCRIPTS_DIR = str(Path(__file__).parent.parent / "scripts")
sys.path.insert(0, SCRIPTS_DIR)
from modules.descriptives import DescriptiveAnalyzer
from modules.hypothesis import HypothesisAnalyzer
from modules.correlation import CorrelationAnalyzer
from modules.regression import RegressionAnalyzer
from modules.timeseries import TimeseriesAnalyzer
from modules.clustering import ClusteringAnalyzer
from modules.anomaly import AnomalyAnalyzer
from modules.factor import FactorAnalyzer
from modules.normality import NormalityAnalyzer
from modules.profiling import ProfilingAnalyzer
from modules.r_engine import RScriptGenerator
from modules.logistic import LogisticAnalyzer
from modules.chisquare import ChiSquareAnalyzer
from modules.friedman import FriedmanAnalyzer
from modules.reliability import ReliabilityAnalyzer
from modules.decision_tree import DecisionTreeAnalyzer
from modules.random_forest import RandomForestAnalyzer
from modules.ancova import AncovaAnalyzer

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

# Flask JSON 序列化支持 numpy 类型
_default_json = json.dumps
def _json_dumps(obj, **kwargs):
    def convert(o):
        if isinstance(o, (np.integer,)): return int(o)
        if isinstance(o, (np.floating,)): return float(o)
        if isinstance(o, (np.bool_,)): return bool(o)
        if isinstance(o, np.ndarray): return o.tolist()
        if hasattr(pd, 'Timestamp') and isinstance(o, pd.Timestamp): return str(o)
        if hasattr(pd, 'NaT') and o is pd.NaT: return None
        return str(o)  # 兜底：其他未知类型转字符串
    return _default_json(obj, default=convert, **kwargs)
app.json.dumps = _json_dumps
app.json_provider_class.dumps = staticmethod(_json_dumps)
VISITOR_LOG = []  # 访客记录: [{ip, path, time, ua}]
SESSIONS = {}
MAX_SESSIONS = 20
SESSION_TTL = 3600  # 1 小时
HISTORY_DIR = Path(__file__).parent / "history"
HISTORY_MAX = 50

def _save_history(result: dict, method: str, method_label: str, sample_size: int) -> str:
    """保存分析结果到 history/ 目录，返回记录 ID。超出上限时 FIFO 淘汰。"""
    HISTORY_DIR.mkdir(exist_ok=True)
    # FIFO 清理
    files = sorted(HISTORY_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime)
    while len(files) >= HISTORY_MAX:
        files.pop(0).unlink()
    # 保存
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    rid = "{}_{}".format(ts, method)
    record = {
        "id": rid, "method": method, "methodLabel": method_label,
        "timestamp": datetime.now().isoformat(), "sampleSize": sample_size,
        "data": result.get("data", {}),
        "warnings": result.get("warnings", [])
    }
    with open(HISTORY_DIR / "{}.json".format(rid), "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, default=str)
    return rid

def _list_history() -> list:
    """返回历史记录列表（不含完整 data，仅元信息）。"""
    HISTORY_DIR.mkdir(exist_ok=True)
    items = []
    for p in sorted(HISTORY_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            with open(p, "r", encoding="utf-8") as f:
                r = json.load(f)
            items.append({k: r[k] for k in ("id", "method", "methodLabel", "timestamp", "sampleSize") if k in r})
        except (json.JSONDecodeError, KeyError):
            pass
    return items

ANALYZER_MAP = {
    "descriptive": DescriptiveAnalyzer, "hypothesis": HypothesisAnalyzer,
    "correlation": CorrelationAnalyzer, "regression": RegressionAnalyzer,
    "timeseries": TimeseriesAnalyzer, "clustering": ClusteringAnalyzer,
    "anomaly": AnomalyAnalyzer, "factor": FactorAnalyzer,
    "normality": NormalityAnalyzer, "profiling": ProfilingAnalyzer,
    "logistic": LogisticAnalyzer, "chisquare": ChiSquareAnalyzer,
    "friedman": FriedmanAnalyzer, "reliability": ReliabilityAnalyzer,
    "decision_tree": DecisionTreeAnalyzer, "random_forest": RandomForestAnalyzer,
    "ancova": AncovaAnalyzer,
}
LABELS = {"descriptive":"描述统计","hypothesis":"假设检验","correlation":"关联分析",
          "regression":"回归分析","timeseries":"时间序列分析","clustering":"聚类与降维",
          "anomaly":"异常检测","factor":"因子分析","normality":"正态性检验",
          "profiling":"数据画像","logistic":"逻辑回归","chisquare":"卡方检验",
          "friedman":"Friedman检验","reliability":"信度分析",
          "decision_tree":"决策树","random_forest":"随机森林","ancova":"协方差分析"}

PARAM_NAMES = {"valueField":"分析字段","fields":"参与字段","dependentVar":"因变量","independentVars":"自变量",
               "groupField":"分组变量","covariate":"协变量"}
REQUIRED = {"descriptive":[],"hypothesis":[],"correlation":["fields"],
            "regression":["dependentVar","independentVars"],"timeseries":[],
            "clustering":["fields"],"anomaly":["fields"],"factor":["fields"],"normality":[],"profiling":[],
            "logistic":["dependentVar","independentVars"],"chisquare":["fields"],
            "friedman":["fields"],"reliability":["fields"],
            "decision_tree":["dependentVar","independentVars"],"random_forest":["dependentVar","independentVars"],
            "ancova":["dependentVar","groupField"]}

# ── 通用工具函数 ──

def _save_df(fp, df):
    """安全写入 DataFrame：先备份，写入成功删备份，失败则恢复"""
    import shutil as _shutil
    backup = fp + ".bak"
    _shutil.copy2(fp, backup)
    try:
        df.to_parquet(fp)
        os.remove(backup)
    except Exception:
        _shutil.copy2(backup, fp)
        raise

def _refresh_fields(sid, df):
    """重新推断字段并标记派生列"""
    fields = _infer_fields(df)
    for f in fields:
        if f["name"] in SESSIONS[sid].get("derived_columns", {}):
            f["kind"] = "derived"
            f["derivedFrom"] = SESSIONS[sid]["derived_columns"][f["name"]]
    return fields

def _add_derived(sid, col_name, origin, dtype="derived"):
    """记录派生列"""
    SESSIONS[sid].setdefault("derived_columns", {})[col_name] = {"origin": origin, "type": dtype}

# ── 工具函数 ──

def _validate_file_type(raw, ext):
    """校验文件魔数（magic bytes），防止仅靠扩展名绕过。"""
    if len(raw) < 4:
        return False
    magic_map = {
        ".xlsx": [b"PK\x03\x04"],                          # ZIP/OOXML
        ".xls":  [b"\xd0\xcf\x11\xe0"],                     # OLE2
    }
    expected = magic_map.get(ext)
    if expected is None:
        return True  # CSV 无固定魔数，跳过
    return any(raw[:len(m)].startswith(m) for m in expected)

def _cleanup_sessions():
    """清理过期会话与缓存文件（FIFO + TTL）。"""
    now = time.time()
    # 按创建时间排序，超出上限的淘汰最旧
    if len(SESSIONS) > MAX_SESSIONS:
        sorted_items = sorted(SESSIONS.items(), key=lambda kv: kv[1].get("created", 0))
        for sid, s in sorted_items[:len(SESSIONS) - MAX_SESSIONS]:
            _remove_session(sid)
    # TTL 过期清理
    expired = [sid for sid, s in SESSIONS.items() if now - s.get("created", 0) > SESSION_TTL]
    for sid in expired:
        _remove_session(sid)

def _remove_session(sid):
    """删除单个会话及其缓存文件。"""
    s = SESSIONS.pop(sid, None)
    if s and os.path.exists(s.get("filepath", "")):
        try:
            os.remove(s["filepath"])
        except OSError:
            pass

def _clean_number(val):
    """清洗数字字符串：去逗号/货币符号/括号。"""
    if not isinstance(val, str): return val
    for ch in [",","，","¥","￥","$","€","£","元"," ","　"]:
        val = val.replace(ch, "")
    val = re.sub(r"\([^)]*\)", "", val)
    val = re.sub(r"（[^）]*）", "", val)
    return val.strip()

def _infer_fields(df):
    """推断字段类型。"""
    fields = []
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]): kind = "numeric"
        elif pd.api.types.is_datetime64_any_dtype(df[col]): kind = "datetime"
        else: kind = "categorical"
        fields.append({"name": str(col), "kind": kind,
                       "uniqueCount": int(df[col].nunique()),
                       "missingCount": int(df[col].isna().sum()),
                       "sampleValues": [str(v) for v in df[col].dropna().head(5).tolist()]})
    return fields

def _numeric_cols(method, params, ds):
    """分析所需的数值字段。"""
    # 这些方法使用分类/混合数据，不需要数值校验或自行处理
    non_numeric_methods = {"chisquare", "friedman", "profiling"}
    if method in non_numeric_methods:
        return []
    # 使用 fields 作为数值字段列表的方法
    fields_key_methods = {"reliability"}
    if method in fields_key_methods:
        return params.get("fields", ds.get("fields", []))

    key_map = {"correlation":"fields","clustering":"fields","anomaly":"fields","factor":"fields","normality":"fields","reliability":"fields"}
    key = key_map.get(method)
    if method in ("descriptive", "hypothesis", "timeseries"):
        flds = params.get("fields", [])
        if flds: return flds
        return [params.get("valueField", ds.get("valueField", ""))]
    elif key == "valueField":
        return [params.get("valueField", ds.get("valueField", ""))]
    elif key == "fields":
        return params.get("fields", ds.get("fields", []))
    elif method == "regression":
        return [params.get("dependentVar","")] + params.get("independentVars",[])
    elif method == "logistic":
        return [params.get("dependentVar","")] + params.get("independentVars",[])
    elif method in ("decision_tree", "random_forest"):
        return [params.get("dependentVar","")] + params.get("independentVars",[])
    elif method == "ancova":
        return [params.get("dependentVar",""), params.get("covariate","")]
    return ds.get("fields", [])

def _charts_base64(paths):
    """将 PNG 文件路径列表转为 base64 data URL 列表。"""
    result = []
    for p in paths:
        if os.path.exists(p):
            with open(p, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            result.append({"name": os.path.basename(p).replace(".png",""),
                           "base64": f"data:image/png;base64,{b64}"})
    return result

def _run_analysis(df, method, params, ds):
    """执行分析，返回含 base64 图表的结果。支持多字段：若 params.fields 存在则逐字段分析并合并。"""
    fields = params.get("fields", [])
    if not fields and method in ("hypothesis", "timeseries"):
        vf = params.get("valueField", ds.get("valueField", ""))
        if vf:
            fields = [vf]

    if fields and method in ("descriptive", "hypothesis", "timeseries"):
        # 多字段模式：逐字段分析并合并结果
        merged_text, merged_tables, merged_charts, merged_stats = [], [], [], {}
        total_samples = 0
        for f in fields:
            sp = dict(params)
            sp["valueField"] = f
            sp.pop("fields", None)
            config = {"method": {"type": method, "params": sp}, "dataSource": ds,
                      "output": {"reportDir": "docs/analysis/", "maxCharts": 10}}
            analyzer = ANALYZER_MAP[method](config)
            tmp_dir = tempfile.mkdtemp(prefix="charts_")
            extra_files = []
            if hasattr(analyzer, "_save_chart"):
                tmp = tmp_dir
                ef = extra_files
                def _web_chart(fig, name, _tmp=tmp, _ef=ef):
                    p = os.path.join(_tmp, "{}.png".format(name.replace(" ", "_").replace("/", "_")))
                    fig.savefig(p, dpi=150, bbox_inches="tight")
                    plt.close(fig)
                    _ef.append(p)
                    return p

                analyzer._save_chart = _web_chart
            try:
                cols = [c for c in _numeric_cols(method, sp, ds) if c]
                cleaned = analyzer.preprocess(df.copy(), cols)
                analyzer.df = cleaned
                result = analyzer.get_result()
                merged_charts.extend(_charts_base64(result.get("charts", []) + extra_files))
                merged_text.append(result.get("text", ""))
                merged_tables.extend(result.get("tables", []))
                for k, v in result.get("stats", {}).items():
                    if k != "sampleSize":
                        merged_stats[k] = v
                total_samples = max(total_samples, len(cleaned))
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

        merged_tables.insert(0, {"title": "多字段分析汇总（{} 个字段）".format(len(fields)),
                                 "headers": ["字段"] + [str(f) for f in fields],
                                 "rows": []})  # simplified summary
        out = {"success": True, "method": method, "methodLabel": LABELS.get(method, method),
               "data": {"text": "\n\n".join(merged_text), "tables": merged_tables,
                        "charts": merged_charts, "stats": merged_stats},
               "warnings": [], "sampleSize": total_samples}
        _save_history(out, method, LABELS.get(method, method), total_samples)
        return out

    # 单字段模式（原始逻辑）
    config = {"method": {"type": method, "params": params}, "dataSource": ds,
              "output": {"reportDir": "docs/analysis/", "maxCharts": 10}}
    analyzer = ANALYZER_MAP[method](config)
    tmp_dir = tempfile.mkdtemp(prefix="charts_")
    extra_files = []

    if hasattr(analyzer, "_save_chart"):
        tmp = tmp_dir
        ef = extra_files

        def _web_chart(fig, name, _tmp=tmp, _ef=ef):
            p = os.path.join(_tmp, "{}.png".format(name.replace(" ", "_").replace("/", "_")))
            fig.savefig(p, dpi=150, bbox_inches="tight")
            plt.close(fig)
            _ef.append(p)
            return p

        analyzer._save_chart = _web_chart

    try:
        cols = [c for c in _numeric_cols(method, params, ds) if c]
        cleaned = analyzer.preprocess(df.copy(), cols)
        analyzer.df = cleaned
        result = analyzer.get_result()
        # 派生列 index 对齐：preprocess 可能删除了含 NaN 的行
        if result.get("stats", {}).get("_derived_columns"):
            for col_name, col_info in result["stats"]["_derived_columns"].items():
                data = col_info["data"]
                if len(data) == len(cleaned) and len(data) < len(df):
                    s = pd.Series(data, index=cleaned.index, dtype="float64")
                    col_info["data"] = s.reindex(df.index).values.tolist()
        charts = _charts_base64(result.get("charts", []) + extra_files)
        out = {"success": True, "method": method, "methodLabel": LABELS.get(method, method),
               "data": {"text": result.get("text", ""), "tables": result.get("tables", []),
                        "charts": charts, "stats": result.get("stats", {})},
               "warnings": result.get("warnings", []), "sampleSize": len(cleaned)}
        _save_history(out, method, LABELS.get(method, method), len(cleaned))
        return out
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

# ── 文件解析辅助 ──

def _read_dataframe(raw, ext):
    """根据扩展名读取 DataFrame，处理 CSV 编码检测。"""
    if ext == ".csv":
        try:
            return pd.read_csv(BytesIO(raw), encoding="utf-8")
        except UnicodeDecodeError:
            if chardet is None:
                raise ValueError("CSV 编码不兼容，请转换为 UTF-8 后重试")
            encoding = chardet.detect(raw).get("encoding", "gbk")
            return pd.read_csv(BytesIO(raw), encoding=encoding or "gbk")
    elif ext == ".xlsx":
        return pd.read_excel(BytesIO(raw), engine="openpyxl")
    else:
        try:
            return pd.read_excel(BytesIO(raw), engine="xlrd")
        except Exception:
            return pd.read_excel(BytesIO(raw), engine="openpyxl")

def _clean_dataframe(df, raw, ext):
    """清洗 DataFrame：智能表头检测、Unnamed 列清理。"""
    # 仅 Excel 支持表头偏移检测
    if ext in (".xlsx", ".xls") and all(str(c).startswith("Unnamed") for c in df.columns) and len(df) > 1:
        buf = BytesIO(raw)
        for i in range(min(10, len(df))):
            if len(df.iloc[i].dropna()) >= 2:
                df = pd.read_excel(buf, engine="openpyxl", header=i).dropna(how="all").reset_index(drop=True)
                break

    # 删除 Unnamed 列
    if any(not str(c).startswith("Unnamed") for c in df.columns):
        df = df.loc[:, ~df.columns.astype(str).str.match(r"^Unnamed")]
    if len(df.columns) == 0 or all(str(c).startswith("Unnamed") for c in df.columns):
        if len(df) > 0:
            df.columns = [str(v) if pd.notna(v) else f"列{i}" for i, v in enumerate(df.iloc[0])]
            df = df.iloc[1:].reset_index(drop=True)
    return df

def _convert_and_encode(df):
    """类型转换 + 低基数分类自动编码。返回 (df, encodings)。"""
    # 字符串列 → 尝试转为数值
    for col in df.columns:
        if not (pd.api.types.is_string_dtype(df[col]) or df[col].dtype == "object"):
            continue
        nums = pd.to_numeric(df[col].apply(_clean_number), errors="coerce")
        non_null = df[col].dropna()
        if len(non_null) > 0 and nums.notna().sum() / len(non_null) >= 0.8:
            df[col] = nums
        else:
            df[col] = df[col].fillna("").astype(str)

    # 低基数分类编码 (2~10 unique)
    encodings = {}
    for col in [c for c in df.columns if pd.api.types.is_string_dtype(df[c]) or df[c].dtype == "object"]:
        uv = df[col].dropna().unique()
        if 2 <= len(uv) <= 10:
            cmap = {str(v): i for i, v in enumerate(df[col].value_counts().index)}
            ec = f"{col}_编码"
            df[ec] = df[col].map(cmap).astype(float)
            encodings[ec] = {"source": col, "mapping": {str(k): int(v) for k, v in cmap.items()}}
    return df, encodings

# ── 访客记录 ──
@app.before_request
def track_visitor():
    """记录所有请求的访客信息。"""
    ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    VISITOR_LOG.append({
        "ip": (ip or "unknown").split(",")[0].strip(),
        "path": request.path,
        "time": datetime.now().strftime("%H:%M:%S"),
        "ua": (request.headers.get("User-Agent", "") or "")[:80],
    })
    if len(VISITOR_LOG) > 200:
        VISITOR_LOG.pop(0)

@app.route("/api/visitors")
def view_visitors():
    """查看访客记录页面。"""
    row_html = ""
    for v in reversed(VISITOR_LOG[-100:]):
        row_html += "<tr><td>%s</td><td>%s</td><td>%s</td><td style=\"font-size:11px;color:#999\">%s</td></tr>" % (
            v["time"], v["ip"], v["path"], v.get("ua", ""))
    return """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><title>访客记录</title>
<style>body{font-family:monospace;max-width:900px;margin:20px auto;color:#333}
table{width:100%%;border-collapse:collapse}th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #eee}
th{background:#f5f6fa}</style></head><body>
<h2>访客记录（最近100条）</h2><table><tr><th>时间</th><th>IP</th><th>路径</th><th>UA</th></tr>%s</table>
<p style="color:#999;margin-top:16px">共 %d 条记录</p>
</body></html>""" % (row_html, len(VISITOR_LOG))

# ── 路由 ──

@app.route("/")
def index():
    return send_file(Path(__file__).parent / "templates" / "index.html")

@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"success":False,"error":"未接收到文件"}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"success":False,"error":"文件名为空"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext == ".et":
        return jsonify({"success":False,"error":"WPS .et 格式不支持，请在 WPS 中另存为 .xlsx 后上传"}), 400
    if ext not in (".csv",".xlsx",".xls"):
        return jsonify({"success":False,"error":f"不支持: {ext}，请上传 CSV 或 Excel"}), 400

    try:
        raw = file.read()
        # 文件魔数校验
        if not _validate_file_type(raw, ext):
            return jsonify({"success":False,"error":f"文件类型不匹配，扩展名 {ext} 与内容不符"}), 400

        # 解析 → 清洗 → 类型转换与编码
        df = _read_dataframe(raw, ext)
        if df.empty:
            return jsonify({"success":False,"error":"文件无数据"}), 400
        df = _clean_dataframe(df, raw, ext)
        df, encodings = _convert_and_encode(df)

        # 会话缓存
        _cleanup_sessions()
        sid = str(uuid.uuid4())
        cache = Path(__file__).parent / "uploads"
        cache.mkdir(exist_ok=True)
        cp = cache / f"{sid}.parquet"
        df.to_parquet(str(cp))
        SESSIONS[sid] = {"filepath": str(cp), "created": time.time(), "derived_columns": {}}

        fields = _infer_fields(df)
        for f in fields:
            if f["name"] in encodings:
                f["kind"] = "numeric"
                f["encodedFrom"] = encodings[f["name"]]["source"]
                f["encoding"] = encodings[f["name"]]["mapping"]

        return jsonify({"success":True, "sessionId":sid, "fileName":file.filename,
                        "rowCount":len(df), "colCount":len(df.columns),
                        "fields":fields, "encodings":encodings,
                        "preview":df.head(100).fillna("").to_dict(orient="records")})
    except Exception as e:
        logging.getLogger(__name__).exception("文件解析失败: %s", e)
        # 通用错误提示，不暴露内部异常细节
        return jsonify({"success":False,"error":"文件解析失败，请检查文件格式是否有效"}), 400

@app.route("/api/analyze", methods=["POST"])
def analyze():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success":False,"error":"请求体为空"}), 400

    sid, method, params, ds = body.get("sessionId",""), body.get("method",""), body.get("params",{}), body.get("dataSource",{})
    if sid not in SESSIONS:
        return jsonify({"success":False,"error":"会话已过期，请重新上传文件"}), 400
    if method not in ANALYZER_MAP:
        return jsonify({"success":False,"error":f"不支持: {method}"}), 400

    for p in REQUIRED.get(method, []):
        v = params.get(p, "")
        if not v or (isinstance(v, list) and len(v) == 0):
            return jsonify({"success":False,"error":f"请选择「{PARAM_NAMES.get(p,p)}」后执行分析"}), 400
    # 多字段兼容：descriptive/hypothesis/timeseries 接受 fields 或 valueField
    multi_field_ok = ("descriptive", "hypothesis", "timeseries")
    if method in multi_field_ok and not params.get("fields") and not params.get("valueField"):
        return jsonify({"success":False,"error":"请选择至少一个分析字段"}), 400

    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        if ds.get("fields"):
            avail = [c for c in ds["fields"] if c in df.columns]
            if avail: df = df[avail]
        return jsonify(_run_analysis(df, method, params, ds))
    except ValueError as e:
        return jsonify({"success":False,"error": str(e)}), 400
    except Exception as e:
        logging.getLogger(__name__).exception("分析异常: %s", e)
        # 通用错误提示，不暴露内部异常细节
        return jsonify({"success":False,"error":"分析执行失败，请检查数据和方法参数"}), 500

@app.route("/api/r-script", methods=["POST"])
def r_script():
    """生成 R 语言分析脚本，返回给前端下载。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    method = body.get("method", "")
    params = body.get("params", {})
    filename = body.get("fileName", "data.csv")

    if method not in RScriptGenerator.LABELS:
        return jsonify({"success": False, "error": "不支持的方法: {}".format(method)}), 400

    try:
        gen = RScriptGenerator()
        script = gen.generate(method, params, filename)
        return jsonify({
            "success": True,
            "method": method,
            "methodLabel": RScriptGenerator.LABELS.get(method, method),
            "script": script,
        })
    except Exception as e:
        logging.getLogger(__name__).exception("R 脚本生成失败: %s", e)
        return jsonify({"success": False, "error": "脚本生成失败，请检查参数"}), 500

@app.route("/api/history", methods=["GET"])
def list_history():
    return jsonify(_list_history())

@app.route("/api/history/<rid>", methods=["GET"])
def get_history(rid):
    p = HISTORY_DIR / "{}.json".format(rid)
    if not p.exists():
        return jsonify({"success": False, "error": "记录不存在"}), 404
    with open(p, "r", encoding="utf-8") as f:
        return jsonify(json.load(f))

@app.route("/api/batch", methods=["POST"])
def batch_analyze():
    """批量并行执行多个分析方法。"""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    sid = body.get("sessionId", "")
    methods = body.get("methods", [])
    ds = body.get("dataSource", {})

    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not methods:
        return jsonify({"success": False, "error": "未选择分析方法"}), 400

    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        if ds.get("fields"):
            avail = [c for c in ds["fields"] if c in df.columns]
            if avail:
                df = df[avail]

        results = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {}
            for m in methods:
                method = m.get("method", "")
                params = m.get("params", {})
                if method not in ANALYZER_MAP:
                    results.append({"method": method, "success": False, "error": "不支持的方法"})
                    continue
                futures[pool.submit(_run_analysis, df.copy(), method, params, ds)] = method

            for future in as_completed(futures):
                method = futures[future]
                try:
                    out = future.result(timeout=120)
                    results.append({
                        "method": method, "methodLabel": LABELS.get(method, method),
                        "success": True, "data": out.get("data", {}),
                        "sampleSize": out.get("sampleSize", 0),
                        "warnings": out.get("warnings", [])
                    })
                except Exception as e:
                    results.append({"method": method, "methodLabel": LABELS.get(method, method),
                                    "success": False, "error": str(e)[:200]})

        return jsonify({"success": True, "results": results})
    except Exception as e:
        logging.getLogger(__name__).exception("批量分析异常: %s", e)
        return jsonify({"success": False, "error": "批量分析执行失败"}), 500

@app.route("/api/columns/append", methods=["POST"])
def append_columns():
    """将分析产出的派生列（簇标签、因子得分、PC得分）追加到会话 parquet 中。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    sid = body.get("sessionId", "")
    columns = body.get("columns", {})
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not columns:
        return jsonify({"success": False, "error": "无列数据"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)

    for col_name, col_info in columns.items():
        data = col_info.get("data", [])
        if len(data) != len(df):
            continue
        # 采用原始列名（已存在则跳过）
        if col_name in SESSIONS[sid].get("derived_columns", {}):
            continue
        df[col_name] = data
        SESSIONS[sid].setdefault("derived_columns", {})[col_name] = {
            "origin": col_info.get("origin", "unknown"),
            "type": col_info.get("type", "unknown")
        }

    # 写入 parquet（先备份）
    _save_df(fp, df)

    # 重新推断字段
    fields = _refresh_fields(sid, df)

    return jsonify({
        "success": True,
        "appended": list(columns.keys()),
        "fields": fields,
        "rowCount": len(df),
        "colCount": len(df.columns)
    })


@app.route("/api/columns/derived", methods=["GET"])
def get_derived_columns():
    """获取当前会话的派生列列表。"""
    sid = request.args.get("sessionId", "")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    return jsonify({
        "success": True,
        "derived_columns": SESSIONS[sid].get("derived_columns", {})
    })


@app.route("/api/columns/compute", methods=["POST"])
def compute_column():
    """通过数学表达式计算派生列。使用 pd.DataFrame.eval() 安全执行。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    sid = body.get("sessionId", "")
    expression = (body.get("expression", "") or "").strip()
    new_name = (body.get("newColumnName", "") or "").strip()

    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not expression:
        return jsonify({"success": False, "error": "表达式不能为空"}), 400
    if len(expression) > 500:
        return jsonify({"success": False, "error": "表达式过长（最多500字符）"}), 400
    if not new_name:
        return jsonify({"success": False, "error": "新列名不能为空"}), 400

    # 安全检查：禁止危险模式
    forbidden = ["__", "import", "exec", "compile", "eval", "open", "os.", "sys.",
                 "subprocess", "shutil", "pickle", "globals", "locals", "getattr",
                 "setattr", "delattr", "hasattr"]
    expr_lower = expression.lower()
    for kw in forbidden:
        if kw in expr_lower:
            return jsonify({"success": False, "error": f"表达式包含禁止的关键词: {kw}"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)

    # 提取表达式中的列名引用并校验
    # 匹配反引号包裹的列名 或 普通标识符
    col_refs = re.findall(r'`([^`]+)`|(?<![`\w])([a-zA-Z_一-鿿][\w一-鿿]*)(?![`\w])', expression)
    ref_names = set()
    for m in col_refs:
        name = m[0] if m[0] else m[1]
        # 排除数学函数名和 np
        if name in ("abs", "sqrt", "log", "log10", "exp", "sin", "cos", "tan",
                     "floor", "ceil", "round", "np", "where", "pi", "e", "True",
                     "False", "and", "or", "not", "in", "is"):
            continue
        ref_names.add(name)

    for col_name in ref_names:
        if col_name not in df.columns:
            return jsonify({"success": False, "error": f"列「{col_name}」不存在"}), 400

    # 检查新列名：冲突时自动加后缀
    final_name = new_name
    suffix = 1
    while final_name in df.columns or final_name in SESSIONS[sid].get("derived_columns", {}):
        suffix += 1
        final_name = f"{new_name}_{suffix}"

    # 用反引号包裹含特殊字符的列名
    cols_to_quote = [c for c in df.columns if re.search(r'[^\w一-鿿]', str(c)) or str(c)[0].isdigit()]
    safe_expr = expression
    for c in cols_to_quote:
        safe_expr = re.sub(r'(?<!`)' + re.escape(str(c)) + r'(?!`)', f'`{c}`', safe_expr)

    try:
        result = df.eval(safe_expr, engine="python")
        # 确保结果是 Series
        if isinstance(result, (pd.Series,)):
            df[final_name] = result.values
        else:
            df[final_name] = result
    except Exception as e:
        return jsonify({"success": False, "error": f"表达式计算失败: {str(e)[:200]}"}), 400

    # 写回 parquet（带备份）
    _save_df(fp, df)

    # 记录到派生列
    SESSIONS[sid].setdefault("derived_columns", {})[final_name] = {
        "origin": f"计算: {expression}",
        "type": "computed"
    }

    fields = _refresh_fields(sid, df)

    return jsonify({
        "success": True,
        "columnName": final_name,
        "fields": fields,
        "rowCount": len(df),
        "colCount": len(df.columns)
    })


@app.route("/api/data/split", methods=["POST"])
def split_data():
    """数据拆分：按分隔符拆列 / 数值分箱。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    sid = body.get("sessionId", "")
    method = body.get("method", "")
    column = body.get("column", "")

    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if method not in ("delimiter", "bins"):
        return jsonify({"success": False, "error": "拆分方式无效"}), 400
    if not column:
        return jsonify({"success": False, "error": "请选择目标列"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)

    if column not in df.columns:
        return jsonify({"success": False, "error": f"列「{column}」不存在"}), 400

    new_cols = []

    if method == "delimiter":
        delimiter = body.get("delimiter", ",") or ","
        new_names = body.get("newColumnNames", []) or []
        max_splits = int(body.get("maxSplits", -1) or -1)

        if len(df[column].dropna()) == 0:
            return jsonify({"success": False, "error": "目标列全为空，无法拆分"}), 400

        # 执行拆分
        split_df = df[column].astype(str).str.split(delimiter, n=max_splits if max_splits >= 0 else -1, expand=True)

        if split_df.shape[1] == 1:
            return jsonify({"success": False, "error": "未找到分隔符，请检查分隔符是否正确"}), 400

        # 命名新列
        for i in range(split_df.shape[1]):
            if i < len(new_names) and new_names[i].strip():
                cname = new_names[i].strip()
            else:
                cname = f"{column}_拆分{i+1}"

            # 避免重名
            final_cname = cname
            s = 1
            while final_cname in df.columns or final_cname in SESSIONS[sid].get("derived_columns", {}):
                s += 1
                final_cname = f"{cname}_{s}"

            # 尝试转数值
            vals = split_df[i].str.strip()
            numeric_vals = pd.to_numeric(vals, errors="coerce")
            if numeric_vals.notna().sum() / max(len(vals), 1) >= 0.8:
                df[final_cname] = numeric_vals
            else:
                df[final_cname] = vals.values

            new_cols.append(final_cname)
            SESSIONS[sid].setdefault("derived_columns", {})[final_cname] = {
                "origin": f"拆分自 {column} (分隔符: {delimiter})",
                "type": "split"
            }

    elif method == "bins":
        bin_type = body.get("binType", "quantile")
        n_bins = int(body.get("nBins", 4) or 4)
        labels = body.get("labels", None)
        new_name = (body.get("newColumnName", "") or f"{column}_分段").strip()

        # 确保是数值列
        if not pd.api.types.is_numeric_dtype(df[column]):
            return jsonify({"success": False, "error": f"列「{column}」不是数值类型，无法分箱"}), 400

        data = df[column].dropna()
        if len(data) < n_bins:
            return jsonify({"success": False, "error": f"有效数据量({len(data)})小于箱数({n_bins})"}), 400

        # 解析 labels
        if labels:
            if isinstance(labels, str):
                labels = [l.strip() for l in labels.split(",") if l.strip()]
            if len(labels) != n_bins:
                labels = None  # 数量不对就忽略，用默认区间标签

        try:
            if bin_type == "quantile":
                try:
                    binned = pd.qcut(df[column], q=n_bins, labels=labels, duplicates="drop")
                    if binned.nunique() < n_bins:
                        labels = None  # 重新尝试不带 labels
                        binned = pd.qcut(df[column], q=n_bins, labels=None, duplicates="drop")
                except ValueError:
                    # qcut 失败降级为 cut
                    binned = pd.cut(df[column], bins=n_bins, labels=labels)
            else:
                binned = pd.cut(df[column], bins=n_bins, labels=labels)
        except Exception as e:
            return jsonify({"success": False, "error": f"分箱失败: {str(e)[:200]}"}), 400

        # 唯一列名
        final_name = new_name
        s = 1
        while final_name in df.columns or final_name in SESSIONS[sid].get("derived_columns", {}):
            s += 1
            final_name = f"{new_name}_{s}"

        df[final_name] = binned.astype(str)
        new_cols.append(final_name)
        SESSIONS[sid].setdefault("derived_columns", {})[final_name] = {
            "origin": f"分箱自 {column} ({bin_type}, {n_bins}箱)",
            "type": "bins"
        }

    # 写回 parquet（带备份）
    _save_df(fp, df)

    fields = _refresh_fields(sid, df)

    return jsonify({
        "success": True,
        "newColumns": new_cols,
        "fields": fields,
        "rowCount": len(df),
        "colCount": len(df.columns)
    })


@app.route("/api/data/filter", methods=["POST"])
def filter_data():
    """数据筛选：按条件过滤行。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    sid = body.get("sessionId", "")
    conditions = body.get("conditions", [])
    keep_mode = body.get("keepMode", "filter")  # filter | drop
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not conditions:
        return jsonify({"success": False, "error": "请至少设置一个筛选条件"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)
    before = len(df)

    for cond in conditions:
        col = cond.get("column", "")
        op = cond.get("operator", "==")
        val = cond.get("value", "")
        if col not in df.columns:
            continue
        mask = None
        if op == "==":
            try:
                v = float(val)
                mask = df[col] == v
            except (ValueError, TypeError):
                mask = df[col].astype(str) == str(val)
        elif op == "!=":
            try:
                v = float(val)
                mask = df[col] != v
            except (ValueError, TypeError):
                mask = df[col].astype(str) != str(val)
        elif op == ">":
            mask = pd.to_numeric(df[col], errors="coerce") > float(val)
        elif op == "<":
            mask = pd.to_numeric(df[col], errors="coerce") < float(val)
        elif op == ">=":
            mask = pd.to_numeric(df[col], errors="coerce") >= float(val)
        elif op == "<=":
            mask = pd.to_numeric(df[col], errors="coerce") <= float(val)
        elif op == "contains":
            mask = df[col].astype(str).str.contains(str(val), na=False)
        elif op == "not_contains":
            mask = ~df[col].astype(str).str.contains(str(val), na=False)
        elif op == "is_null":
            mask = df[col].isna()
        elif op == "not_null":
            mask = df[col].notna()
        elif op == "between":
            vals = str(val).split(",")
            if len(vals) == 2:
                try:
                    lo, hi = float(vals[0]), float(vals[1])
                    numeric = pd.to_numeric(df[col], errors="coerce")
                    mask = (numeric >= lo) & (numeric <= hi)
                except (ValueError, TypeError):
                    mask = None
        if mask is not None:
            df = df[mask if keep_mode == "filter" else ~mask]

    after = len(df)
    if after == 0:
        return jsonify({"success": False, "error": "筛选后无数据"}), 400

    _save_df(fp, df)

    fields = _infer_fields(df)
    return jsonify({
        "success": True, "removedRows": before - after,
        "rowCount": after, "colCount": len(df.columns),
        "fields": fields
    })


@app.route("/api/columns/standardize", methods=["POST"])
def standardize_columns():
    """标准化/归一化：对数值列进行变换并生成新列。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    sid = body.get("sessionId", "")
    columns = body.get("columns", [])
    method = body.get("method", "zscore")  # zscore | minmax
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not columns:
        return jsonify({"success": False, "error": "请选择至少一列"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)
    new_cols = []

    for col in columns:
        if col not in df.columns:
            continue
        if not pd.api.types.is_numeric_dtype(df[col]):
            continue
        data = df[col].dropna()
        if len(data) < 2:
            continue

        suffix = "_z" if method == "zscore" else "_mm"
        new_name = col + suffix
        s = 1
        while new_name in df.columns:
            s += 1
            new_name = f"{col}{suffix}{s}"

        if method == "zscore":
            df[new_name] = (df[col] - data.mean()) / data.std()
            origin = f"Z-score标准化自 {col}"
        else:
            rng = data.max() - data.min()
            if rng == 0:
                df[new_name] = 0.0
            else:
                df[new_name] = (df[col] - data.min()) / rng
            origin = f"Min-Max归一化自 {col} (0~1)"

        new_cols.append(new_name)
        SESSIONS[sid].setdefault("derived_columns", {})[new_name] = {
            "origin": origin, "type": "standardized"
        }

    if not new_cols:
        return jsonify({"success": False, "error": "没有可用列被转换"}), 400

    _save_df(fp, df)

    fields = _refresh_fields(sid, df)

    return jsonify({
        "success": True, "newColumns": new_cols,
        "fields": fields, "rowCount": len(df), "colCount": len(df.columns)
    })


@app.route("/api/data/pivot", methods=["POST"])
def pivot_data():
    """数据透视表：按行列聚合，返回新数据覆盖当前会话。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    sid = body.get("sessionId", "")
    index_col = body.get("indexCol", "")
    columns_col = body.get("columnsCol", "")
    values_col = body.get("valuesCol", "")
    agg_func = body.get("aggFunc", "mean")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not index_col or not values_col:
        return jsonify({"success": False, "error": "行索引和值字段为必填"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)

    for c in [index_col, values_col]:
        if c not in df.columns:
            return jsonify({"success": False, "error": f"列「{c}」不存在"}), 400
    if columns_col and columns_col not in df.columns:
        columns_col = None

    agg_map = {"sum": "sum", "mean": "mean", "count": "count",
               "max": "max", "min": "min", "median": "median", "std": "std"}
    try:
        pivot = pd.pivot_table(
            df, values=values_col, index=index_col,
            columns=columns_col, aggfunc=agg_map.get(agg_func, "mean"),
            fill_value=0
        ).reset_index()
        # 扁平化多层列名
        if isinstance(pivot.columns, pd.MultiIndex):
            pivot.columns = ["_".join(str(c) for c in col if c).strip("_") for col in pivot.columns]
    except Exception as e:
        return jsonify({"success": False, "error": f"透视表生成失败: {str(e)[:200]}"}), 400

    if pivot.empty:
        return jsonify({"success": False, "error": "透视结果为空"}), 400

    _save_df(fp, pivot)

    SESSIONS[sid]["derived_columns"] = {}
    fields = _infer_fields(pivot)
    return jsonify({
        "success": True,
        "rowCount": len(pivot), "colCount": len(pivot.columns),
        "fields": fields,
        "preview": pivot.head(100).fillna("").to_dict(orient="records")
    })


@app.route("/api/export/data", methods=["GET"])
def export_data():
    """导出当前会话数据为 Excel（含派生列）。"""
    sid = request.args.get("sessionId", "")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)
    buf = BytesIO()
    df.to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name=f"data_export_{ts}.xlsx")


@app.route("/api/export/chart", methods=["POST"])
def export_chart():
    """将 base64 图表转为 PNG 下载。接收 {image: 'data:image/png;base64,...', name: '图表名'}"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    b64_data = body.get("image", "")
    chart_name = body.get("name", "chart")
    # 剥除 data URL 前缀
    if "," in b64_data:
        b64_data = b64_data.split(",", 1)[1]

    try:
        img_bytes = base64.b64decode(b64_data)
    except Exception:
        return jsonify({"success": False, "error": "图片数据无效"}), 400

    safe_name = chart_name.replace(" ", "_").replace("/", "_")
    return send_file(BytesIO(img_bytes), mimetype="image/png",
                     as_attachment=True, download_name=f"{safe_name}.png")


@app.route("/api/preprocess", methods=["POST"])
def preprocess_data():
    """数据预处理：缺失值填补、列删除。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    sid = body.get("sessionId", "")
    actions = body.get("actions", [])
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not actions:
        return jsonify({"success": False, "error": "无预处理操作"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)
    applied = []

    for act in actions:
        col = act.get("column", "")
        strategy = act.get("strategy", "")
        if col not in df.columns:
            continue

        if strategy == "drop_column":
            df.drop(columns=[col], inplace=True)
            applied.append(f"删除列: {col}")

        elif strategy == "drop_na_rows":
            before = len(df)
            df = df.dropna(subset=[col])
            applied.append(f"删除'{col}'含空行: {before - len(df)} 行")

        elif strategy == "fill_mean":
            if pd.api.types.is_numeric_dtype(df[col]):
                val = df[col].mean()
                df[col] = df[col].fillna(val)
                applied.append(f"{col} 缺失值填充均值: {val:.4f}")

        elif strategy == "fill_median":
            if pd.api.types.is_numeric_dtype(df[col]):
                val = df[col].median()
                df[col] = df[col].fillna(val)
                applied.append(f"{col} 缺失值填充中位数: {val:.4f}")

        elif strategy == "fill_mode":
            mode_vals = df[col].mode()
            val = mode_vals[0] if len(mode_vals) > 0 else ""
            df[col] = df[col].fillna(val)
            applied.append(f"{col} 缺失值填充众数")

        elif strategy == "fill_value":
            val = act.get("value", 0)
            if pd.api.types.is_numeric_dtype(df[col]):
                try:
                    val = float(val)
                except (ValueError, TypeError):
                    pass
            df[col] = df[col].fillna(val)
            applied.append(f"{col} 缺失值填充: {val}")

    # 写回 parquet
    _save_df(fp, df)

    fields = _infer_fields(df)
    return jsonify({
        "success": True, "applied": applied,
        "fields": fields, "rowCount": len(df), "colCount": len(df.columns)
    })


@app.route("/api/export/<rid>")
def export_report(rid):
    """渲染 HTML 分析报告。"""
    from flask import render_template
    p = HISTORY_DIR / "{}.json".format(rid)
    if not p.exists():
        return jsonify({"success": False, "error": "记录不存在"}), 404
    with open(p, "r", encoding="utf-8") as f:
        r = json.load(f)
    dd = r.get("data", {})
    return render_template("report.html",
        methodLabel=r.get("methodLabel", ""),
        sampleSize=r.get("sampleSize", 0),
        timestamp=r.get("timestamp", ""),
        text=dd.get("text", ""),
        tables=dd.get("tables", []),
        charts=dd.get("charts", []),
        stats=dd.get("stats", {}),
        warnings=r.get("warnings", []))

@app.route("/api/history/<rid>", methods=["DELETE"])
def delete_history(rid):
    p = HISTORY_DIR / "{}.json".format(rid)
    if p.exists():
        p.unlink()
    return jsonify({"success": True})

@app.route("/api/history", methods=["DELETE"])
def clear_history():
    """清空全部历史记录。"""
    for p in HISTORY_DIR.glob("*.json"):
        p.unlink()
    return jsonify({"success": True})

@app.after_request
def security_headers(response):
    for k, v in {"X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
                 "X-XSS-Protection":"1; mode=block","Referrer-Policy":"strict-origin-when-cross-origin",
                 "Permissions-Policy":"camera=(), microphone=(), geolocation=()"}.items():
        response.headers[k] = v
    return response

if __name__ == "__main__":
    import socket
    debug = os.environ.get("FLASK_DEBUG","0") == "1"
    host = os.environ.get("FLASK_HOST", "127.0.0.1")  # 默认仅监听本机
    port = int(os.environ.get("PORT","5000"))
    if debug and host != "127.0.0.1":
        print("安全警告：debug 模式仅允许在 127.0.0.1 使用，已自动切换")
        host = "127.0.0.1"

    # 获取本机局域网 IP
    local_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    print("=" * 50)
    print("  数据分析 Web 工具")
    print(f"  本机访问 → http://127.0.0.1:{port}")
    print(f"  局域网访问 → http://{local_ip}:{port}")
    print("=" * 50)
    if debug:
        print("  !! 调试模式已开启 !!")
    app.run(host=host, port=port, debug=debug)
