"""数据分析工具 — 分析相关路由
/api/analyze  /api/batch  /api/r-script  /api/correlation-matrix  /api/history/*
"""
import json, logging, time
from datetime import datetime

import pandas as pd
import numpy as np
from flask import request, jsonify
import sys

_app_module = sys.modules.get("__main__")
if _app_module and hasattr(_app_module, "app"):
    app = _app_module.app
else:
    from app import app

from services import (
    ANALYZER_MAP, LABELS, PARAM_NAMES, REQUIRED,
    SESSIONS, HISTORY_DIR,
    save_history, list_history,
    run_analysis,
)


# ── 分析方法目录 ──

@app.route("/api/methods")
def list_methods():
    """返回所有可用分析方法的目录（名称、标签、所需参数、简介）。"""
    method_groups = [
        {"category": "基础统计", "methods": [
            {"name": "descriptive", "desc": "均值、标准差、分位数等基本统计量"},
            {"name": "normality", "desc": "Shapiro-Wilk 正态性检验，偏度/峰度"},
            {"name": "profiling", "desc": "一键生成数据质量报告"},
            {"name": "visualization", "desc": "箱线图、直方图、散点图矩阵、小提琴图、缺失值热图"},
            {"name": "comprehensive", "desc": "数据概览+描述统计+相关性+正态性+缺失分析综合报告"},
        ]},
        {"category": "推断统计", "methods": [
            {"name": "hypothesis", "desc": "t检验、ANOVA、Mann-Whitney、Kruskal-Wallis"},
            {"name": "chisquare", "desc": "独立性检验、拟合优度检验"},
            {"name": "friedman", "desc": "Friedman 秩和检验（重复测量非参数检验）"},
            {"name": "ancova", "desc": "协方差分析，控制混杂因素"},
            {"name": "power", "desc": "统计功效分析与样本量计算"},
        ]},
        {"category": "关联与回归", "methods": [
            {"name": "correlation", "desc": "Pearson/Spearman/Kendall 相关系数"},
            {"name": "regression", "desc": "简单线性回归、多元回归"},
            {"name": "logistic", "desc": "二分类逻辑回归，含混淆矩阵和AUC"},
            {"name": "regularized", "desc": "Lasso(L1)、Ridge(L2)、ElasticNet 正则化回归"},
            {"name": "stepwise", "desc": "前向/后向/双向逐步回归"},
        ]},
        {"category": "时间序列", "methods": [
            {"name": "timeseries", "desc": "趋势分解、移动平均、自相关、季节性检测"},
            {"name": "forecasting", "desc": "时间序列预测（自动检测季节性）"},
        ]},
        {"category": "高级分析", "methods": [
            {"name": "clustering", "desc": "K-means、层次聚类、PCA降维、DBSCAN"},
            {"name": "factor", "desc": "因子分析，含 Bartlett 球形检验和 KMO"},
            {"name": "mediation", "desc": "中介效应分析（Bootstrap法）"},
            {"name": "reliability", "desc": "Cronbach's α 信度分析"},
            {"name": "survival", "desc": "Kaplan-Meier 生存分析、Cox回归"},
            {"name": "bootstrap", "desc": "Bootstrap 重抽样（均值/中位数/标准差/置信区间）"},
        ]},
        {"category": "机器学习", "methods": [
            {"name": "anomaly", "desc": "Z-score/IQR/Isolation Forest 异常检测"},
            {"name": "decision_tree", "desc": "决策树分类（可配置最大深度）"},
            {"name": "random_forest", "desc": "随机森林，含特征重要性排序"},
        ]},
        {"category": "R 脚本导出", "methods": [
            {"name": "r_descriptive", "desc": "[R] 描述统计"},
            {"name": "r_ttest", "desc": "[R] t 检验"},
            {"name": "r_anova", "desc": "[R] 方差分析"},
            {"name": "r_regression", "desc": "[R] 回归分析"},
            {"name": "r_lmer", "desc": "[R] 混合效应模型"},
            {"name": "r_survival", "desc": "[R] 生存分析"},
            {"name": "r_correlation", "desc": "[R] 相关分析"},
        ]},
    ]
    # 附加标签信息
    for group in method_groups:
        for m in group["methods"]:
            m["label"] = LABELS.get(m["name"], m["name"])
            m["required"] = REQUIRED.get(m["name"], [])
    return jsonify({"success": True, "groups": method_groups})


# ── 相关性矩阵 ──

@app.route("/api/correlation-matrix")
def correlation_matrix():
    """返回所有数值列的相关性矩阵（Pearson r + p 值）。"""
    sid = request.args.get("sessionId", "")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        num_cols = df.select_dtypes(include=["number"]).columns.tolist()
        if len(num_cols) < 2:
            return jsonify({"success": False, "error": "至少需要 2 个数值列"}), 400
        if len(num_cols) > 15:
            num_cols = num_cols[:15]
        from scipy.stats import pearsonr
        n = len(num_cols)
        corr = np.zeros((n, n))
        pval = np.zeros((n, n))
        for i in range(n):
            for j in range(n):
                if i == j:
                    corr[i][j] = 1.0
                    pval[i][j] = 0.0
                else:
                    a = df[num_cols[i]].dropna()
                    b = df[num_cols[j]].dropna()
                    idx = a.index.intersection(b.index)
                    x_vals, y_vals = a[idx].values, b[idx].values
                    if np.std(x_vals) == 0 or np.std(y_vals) == 0:
                        corr[i][j] = 0.0
                        pval[i][j] = 1.0
                    else:
                        r_val, p_val = pearsonr(x_vals, y_vals)
                        corr[i][j] = round(float(r_val), 4)
                        pval[i][j] = round(float(p_val), 6)
        return jsonify({"success": True, "columns": num_cols,
                        "correlation": corr.tolist(), "pvalue": pval.tolist()})
    except Exception as e:
        logging.getLogger(__name__).exception("相关性矩阵计算失败: %s", e)
        return jsonify({"success": False, "error": "计算失败，请重试"}), 500


# ── 分析 ──

@app.route("/api/analyze", methods=["POST"])
def analyze():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    sid = body.get("sessionId", "")
    method = body.get("method", "")
    params = body.get("params", {})
    ds = body.get("dataSource", {})

    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期，请重新上传文件"}), 400
    if method not in ANALYZER_MAP:
        return jsonify({"success": False, "error": f"不支持: {method}"}), 400

    for p in REQUIRED.get(method, []):
        v = params.get(p, "")
        if not v or (isinstance(v, list) and len(v) == 0):
            return jsonify({"success": False, "error": f"请选择「{PARAM_NAMES.get(p, p)}」后执行分析"}), 400

    multi_field_ok = ("descriptive", "hypothesis", "timeseries")
    if method in multi_field_ok and not params.get("fields") and not params.get("valueField"):
        return jsonify({"success": False, "error": "请选择至少一个分析字段"}), 400

    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        if ds.get("fields"):
            avail = [c for c in ds["fields"] if c in df.columns]
            if avail:
                df = df[avail]
        return jsonify(run_analysis(df, method, params, ds))
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception as e:
        logging.getLogger(__name__).exception("分析异常: %s", e)
        return jsonify({"success": False, "error": "分析执行失败，请检查数据和方法参数"}), 500


# ── 批量分析 ──

@app.route("/api/batch", methods=["POST"])
def batch_analyze():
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
                futures[pool.submit(run_analysis, df.copy(), method, params, ds)] = method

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


# ── R 脚本 ──

@app.route("/api/r-script", methods=["POST"])
def r_script():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    method = body.get("method", "")
    params = body.get("params", {})
    filename = body.get("fileName", "data.csv")

    from modules.r_engine import RScriptGenerator
    if method not in RScriptGenerator.LABELS:
        return jsonify({"success": False, "error": "不支持的方法: {}".format(method)}), 400

    try:
        gen = RScriptGenerator()
        script = gen.generate(method, params, filename)
        return jsonify({
            "success": True, "method": method,
            "methodLabel": RScriptGenerator.LABELS.get(method, method),
            "script": script,
        })
    except Exception as e:
        logging.getLogger(__name__).exception("R 脚本生成失败: %s", e)
        return jsonify({"success": False, "error": "脚本生成失败，请检查参数"}), 500


# ── 历史记录 ──

@app.route("/api/history", methods=["GET"])
def list_history_route():
    return jsonify(list_history())


@app.route("/api/history/<rid>", methods=["GET"])
def get_history(rid):
    import re
    if not re.match(r'^[a-zA-Z0-9_\-]+$', rid):
        return jsonify({"success": False, "error": "非法记录 ID"}), 400
    p = HISTORY_DIR / "{}.json".format(rid)
    if not p.exists():
        return jsonify({"success": False, "error": "记录不存在"}), 404
    with open(p, "r", encoding="utf-8") as f:
        return jsonify(json.load(f))


@app.route("/api/history/<rid>", methods=["DELETE"])
def delete_history(rid):
    import re
    if not re.match(r'^[a-zA-Z0-9_\-]+$', rid):
        return jsonify({"success": False, "error": "非法记录 ID"}), 400
    p = HISTORY_DIR / "{}.json".format(rid)
    if p.exists():
        p.unlink()
    return jsonify({"success": True})


@app.route("/api/history", methods=["DELETE"])
def clear_history():
    for p in HISTORY_DIR.glob("*.json"):
        p.unlink()
    return jsonify({"success": True})
