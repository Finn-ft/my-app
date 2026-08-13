"""数据分析工具 — 业务逻辑层
会话管理、分析引擎、历史记录。依赖 utils，不依赖 Flask。
"""
import os, sys, json, time, tempfile, shutil, uuid
from pathlib import Path
from datetime import datetime

import pandas as pd
import numpy as np

SCRIPTS_DIR = str(Path(__file__).parent.parent / "scripts")
sys.path.insert(0, SCRIPTS_DIR)
from modules.descriptives import DescriptiveAnalyzer
from modules.hypothesis import HypothesisAnalyzer
from modules.correlation import CorrelationAnalyzer
from modules.regression import RegressionAnalyzer
from modules.timeseries import TimeseriesAnalyzer
from modules.mediation import MediationAnalyzer
from modules.power import PowerAnalyzer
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
from modules.survival import SurvivalAnalyzer
from modules.regularized import RegularizedAnalyzer
from modules.stepwise import StepwiseAnalyzer
from modules.bootstrap import BootstrapAnalyzer
from modules.visualization import VisualizationAnalyzer
from modules.comprehensive import ComprehensiveAnalyzer
from modules.forecasting import ForecastingAnalyzer

from utils import (
    safe_write_parquet, infer_fields, charts_base64, make_chart_hook, numeric_cols
)

# ── 分析器注册表 ──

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
    "survival": SurvivalAnalyzer, "regularized": RegularizedAnalyzer,
    "stepwise": StepwiseAnalyzer, "bootstrap": BootstrapAnalyzer,
    "mediation": MediationAnalyzer, "power": PowerAnalyzer,
    "visualization": VisualizationAnalyzer,
    "comprehensive": ComprehensiveAnalyzer,
    "forecasting": ForecastingAnalyzer,
}

LABELS = {
    "descriptive": "描述统计", "hypothesis": "假设检验", "correlation": "关联分析",
    "regression": "回归分析", "timeseries": "时间序列分析", "clustering": "聚类与降维",
    "anomaly": "异常检测", "factor": "因子分析", "normality": "正态性检验",
    "profiling": "数据画像", "logistic": "逻辑回归", "chisquare": "卡方检验",
    "friedman": "Friedman检验", "reliability": "信度分析",
    "decision_tree": "决策树", "random_forest": "随机森林", "ancova": "协方差分析",
    "survival": "生存分析", "regularized": "正则化回归",
    "stepwise": "逐步回归", "bootstrap": "Bootstrap",
    "mediation": "中介效应", "power": "统计功效",
    "visualization": "可视化图表",
    "comprehensive": "综合报告",
    "forecasting": "时间序列预测",
}

PARAM_NAMES = {
    "valueField": "分析字段", "fields": "参与字段", "dependentVar": "因变量",
    "independentVars": "自变量", "groupField": "分组变量", "covariate": "协变量",
}

REQUIRED = {
    "descriptive": [], "hypothesis": [], "correlation": ["fields"],
    "regression": ["dependentVar", "independentVars"], "timeseries": [],
    "clustering": ["fields"], "anomaly": ["fields"], "factor": ["fields"],
    "normality": [], "profiling": [],
    "logistic": ["dependentVar", "independentVars"], "chisquare": ["fields"],
    "friedman": ["fields"], "reliability": ["fields"],
    "decision_tree": ["dependentVar", "independentVars"],
    "random_forest": ["dependentVar", "independentVars"],
    "ancova": ["dependentVar", "groupField"],
    "survival": [], "regularized": ["dependentVar", "independentVars"],
    "stepwise": ["dependentVar", "independentVars"], "bootstrap": [],
    "visualization": [],
    "comprehensive": [],
    "forecasting": [],
}

# ── 会话管理（内存存储） ──

import threading

SESSIONS = {}
SESSIONS_LOCK = threading.RLock()
MAX_SESSIONS = 20
SESSION_TTL = 3600  # 1 小时

# 上传缓存目录
UPLOAD_DIR = Path(__file__).parent / "uploads"

# 历史记录目录
HISTORY_DIR = Path(__file__).parent / "history"
HISTORY_MAX = 50


def cleanup_sessions():
    """清理过期会话与缓存文件（FIFO + TTL）。同时清理孤立 parquet。"""
    with SESSIONS_LOCK:
        now = time.time()
        if len(SESSIONS) > MAX_SESSIONS:
            sorted_items = sorted(SESSIONS.items(), key=lambda kv: kv[1].get("created", 0))
            for sid, s in sorted_items[:len(SESSIONS) - MAX_SESSIONS]:
                remove_session(sid)
        expired = [sid for sid, s in SESSIONS.items() if now - s.get("created", 0) > SESSION_TTL]
        for sid in expired:
            remove_session(sid)
        # 同步保存会话索引
        _save_session_index()
        # 清理无主 parquet 文件
        _cleanup_orphan_uploads()


def remove_session(sid):
    """删除单个会话及其缓存文件。"""
    with SESSIONS_LOCK:
        s = SESSIONS.pop(sid, None)
    if s and os.path.exists(s.get("filepath", "")):
        try:
            os.remove(s["filepath"])
        except OSError:
            pass


# ── 会话持久化（JSON 索引 + Parquet 文件） ──

SESSION_INDEX_FILE = Path(__file__).parent / "uploads" / "_sessions.json"


def _save_session_index():
    """将会话元信息写入 JSON 索引文件，服务器重启后可恢复。"""
    UPLOAD_DIR.mkdir(exist_ok=True)
    index = {}
    for sid, s in SESSIONS.items():
        index[sid] = {
            "filepath": s.get("filepath", ""),
            "created": s.get("created", 0),
            "derived_columns": s.get("derived_columns", {}),
        }
    with open(SESSION_INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False)


def restore_sessions():
    """从 JSON 索引文件恢复未过期的会话。返回恢复数量。"""
    if not SESSION_INDEX_FILE.exists():
        return 0
    try:
        with open(SESSION_INDEX_FILE, "r", encoding="utf-8") as f:
            index = json.load(f)
    except (json.JSONDecodeError, IOError):
        return 0

    now = time.time()
    restored = 0
    for sid, meta in index.items():
        filepath = meta.get("filepath", "")
        created = meta.get("created", 0)
        # 跳过过期或文件不存在的会话
        if now - created > SESSION_TTL:
            if os.path.exists(filepath):
                try:
                    os.remove(filepath)
                except OSError:
                    pass
            continue
        if not os.path.exists(filepath):
            continue
        if len(SESSIONS) >= MAX_SESSIONS:
            break
        SESSIONS[sid] = {
            "filepath": filepath,
            "created": created,
            "derived_columns": meta.get("derived_columns", {}),
        }
        restored += 1

    # 保存清理后的索引
    if restored:
        _save_session_index()
    elif SESSION_INDEX_FILE.exists():
        SESSION_INDEX_FILE.unlink()

    return restored


def _cleanup_orphan_uploads():
    """清理无对应会话的孤立 parquet 文件（排除 _sessions.json）。"""
    if not UPLOAD_DIR.exists():
        return
    active_paths = {s.get("filepath", "") for s in SESSIONS.values()}
    for f in UPLOAD_DIR.glob("*.parquet"):
        if str(f) not in active_paths:
            try:
                f.unlink()
            except OSError:
                pass
    # 同时清理过期的 .bak 备份文件（超过 1 小时的）
    for f in UPLOAD_DIR.glob("*.bak"):
        try:
            if time.time() - f.stat().st_mtime > 3600:
                f.unlink()
        except OSError:
            pass


def add_derived(sid, col_name, origin, dtype="derived"):
    """记录派生列信息。"""
    SESSIONS[sid].setdefault("derived_columns", {})[col_name] = {"origin": origin, "type": dtype}


def refresh_fields(sid, df):
    """重新推断字段并标记派生列。"""
    fields = infer_fields(df)
    for f in fields:
        if f["name"] in SESSIONS[sid].get("derived_columns", {}):
            f["kind"] = "derived"
            f["derivedFrom"] = SESSIONS[sid]["derived_columns"][f["name"]]
    return fields


# ── 历史记录 ──

def save_history(result, method, method_label, sample_size):
    """保存分析结果到 history/ 目录，返回记录 ID。超出上限时 FIFO 淘汰。"""
    HISTORY_DIR.mkdir(exist_ok=True)
    files = sorted(HISTORY_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime)
    while len(files) >= HISTORY_MAX:
        files.pop(0).unlink()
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


def list_history():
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


# ── 分析引擎 ──

def analyze_single(df, method, sp, ds):
    """单次分析：创建分析器 → 挂载图表钩子 → 预处理 → 执行 → 返回结果字典。"""
    config = {"method": {"type": method, "params": sp}, "dataSource": ds,
              "output": {"reportDir": "docs/analysis/", "maxCharts": 10}}
    analyzer = ANALYZER_MAP[method](config)
    tmp_dir = None
    extra_files = []

    try:
        tmp_dir = tempfile.mkdtemp(prefix="charts_")

        if hasattr(analyzer, "_save_chart"):
            analyzer._save_chart = make_chart_hook(tmp_dir, extra_files)

        cols = [c for c in numeric_cols(method, sp, ds) if c]
        cleaned = analyzer.preprocess(df.copy(), cols)
        analyzer.df = cleaned
        result = analyzer.get_result()
        # 只用 extra_files（hook 保存的实际PNG），忽略 result.charts（分析器内置的占位名，会重复）
        charts = charts_base64(extra_files)
        return {"result": result, "charts": charts, "cleaned": cleaned,
                "sampleSize": len(cleaned)}
    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)


def run_analysis(df, method, params, ds):
    """执行分析，返回含 base64 图表的结果字典。支持多字段逐字段分析并合并。"""
    fields = params.get("fields", [])
    if not fields and method in ("hypothesis", "timeseries"):
        vf = params.get("valueField", ds.get("valueField", ""))
        if vf:
            fields = [vf]

    if fields and method in ("descriptive", "hypothesis", "timeseries"):
        merged_text, merged_tables, merged_charts, merged_stats = [], [], [], {}
        total_samples = 0
        for f in fields:
            sp = dict(params)
            sp["valueField"] = f
            sp.pop("fields", None)
            single = analyze_single(df, method, sp, ds)
            merged_charts.extend(single["charts"])
            merged_text.append(single["result"].get("text", ""))
            merged_tables.extend(single["result"].get("tables", []))
            for k, v in single["result"].get("stats", {}).items():
                if k != "sampleSize":
                    merged_stats[k] = v
            total_samples = max(total_samples, single["sampleSize"])

        merged_tables.insert(0, {"title": "多字段分析汇总（{} 个字段）".format(len(fields)),
                                 "headers": ["字段"] + [str(f) for f in fields],
                                 "rows": []})
        out = {"success": True, "method": method, "methodLabel": LABELS.get(method, method),
               "data": {"text": "\n\n".join(merged_text), "tables": merged_tables,
                        "charts": merged_charts, "stats": merged_stats},
               "warnings": [], "sampleSize": total_samples}
        save_history(out, method, LABELS.get(method, method), total_samples)
        return out

    single = analyze_single(df, method, params, ds)
    result = single["result"]
    cleaned = single["cleaned"]

    if result.get("stats", {}).get("_derived_columns"):
        for col_name, col_info in result["stats"]["_derived_columns"].items():
            data = col_info["data"]
            if len(data) == len(cleaned) and len(data) < len(df):
                s = pd.Series(data, index=cleaned.index, dtype="float64")
                col_info["data"] = s.reindex(df.index).values.tolist()

    out = {"success": True, "method": method, "methodLabel": LABELS.get(method, method),
           "data": {"text": result.get("text", ""), "tables": result.get("tables", []),
                    "charts": single["charts"], "stats": result.get("stats", {})},
           "warnings": result.get("warnings", []), "sampleSize": single["sampleSize"]}
    save_history(out, method, LABELS.get(method, method), single["sampleSize"])
    return out
