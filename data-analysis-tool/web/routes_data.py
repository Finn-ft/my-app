"""数据分析工具 — 数据操作路由
/api/columns/*  /api/data/*
"""
import re, logging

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
    SESSIONS,
    add_derived, refresh_fields,
)
from utils import (
    safe_write_parquet, infer_fields,
)


# ── 数据变换 ──

@app.route("/api/columns/transform", methods=["POST"])
def transform_columns():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    sid = body.get("sessionId", "")
    cols = body.get("columns", [])
    method = body.get("method", "log1p")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    if not cols:
        return jsonify({"success": False, "error": "未选择列"}), 400
    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        from scipy import stats as sp_stats
        new_cols = []
        for col in cols:
            if col not in df.columns: continue
            data = pd.to_numeric(df[col], errors='coerce').dropna().values.astype(float)
            new_name = f"{col}_{method}"
            try:
                if method == "boxcox":
                    if (data <= 0).any():
                        shift = abs(data.min()) + 1
                        data = data + shift
                        new_name = f"{col}_boxcox_shifted"
                    transformed, _ = sp_stats.boxcox(data)
                elif method == "yeojohnson":
                    transformed, _ = sp_stats.yeojohnson(data)
                elif method == "log1p":
                    transformed = np.log1p(np.maximum(data, 0))
                elif method == "sqrt":
                    transformed = np.sqrt(np.maximum(data, 0))
                elif method == "reciprocal":
                    transformed = 1.0 / np.where(np.abs(data) < 1e-10, np.nan, data)
                else:
                    continue
                df[new_name] = np.nan
                valid_idx = df[col].dropna().index
                df[new_name] = df[new_name].astype(float)
                df.loc[valid_idx, new_name] = transformed
                new_cols.append(new_name)
            except Exception:
                continue
        if not new_cols:
            return jsonify({"success": False, "error": "变换失败，请检查数据是否满足方法要求"}), 400
        safe_write_parquet(df, SESSIONS[sid]["filepath"])
        fields, _ = infer_fields(df)
        refresh_fields(sid, fields)
        return jsonify({"success": True, "fields": fields, "newColumns": new_cols,
                        "rowCount": len(df), "colCount": len(df.columns)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)[:200]}), 500


# ── 派生列操作 ──

@app.route("/api/columns/append", methods=["POST"])
def append_columns():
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
        if col_name in SESSIONS[sid].get("derived_columns", {}):
            continue
        df[col_name] = data
        add_derived(sid, col_name, col_info.get("origin", "unknown"), col_info.get("type", "unknown"))

    safe_write_parquet(fp, df)
    fields = refresh_fields(sid, df)
    return jsonify({
        "success": True, "appended": list(columns.keys()),
        "fields": fields, "rowCount": len(df), "colCount": len(df.columns)
    })


@app.route("/api/columns/derived", methods=["GET"])
def get_derived_columns():
    sid = request.args.get("sessionId", "")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    return jsonify({
        "success": True,
        "derived_columns": SESSIONS[sid].get("derived_columns", {})
    })


@app.route("/api/columns/compute", methods=["POST"])
def compute_column():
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

    forbidden = ["__", "import", "exec", "compile", "eval", "open", "os.", "sys.",
                 "subprocess", "shutil", "pickle", "globals", "locals", "getattr",
                 "setattr", "delattr", "hasattr"]
    expr_lower = expression.lower()
    for kw in forbidden:
        if kw in expr_lower:
            return jsonify({"success": False, "error": f"表达式包含禁止的关键词: {kw}"}), 400

    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)

    col_refs = re.findall(r'`([^`]+)`|(?<![`\w])([a-zA-Z_一-鿿][\w一-鿿]*)(?![`\w])', expression)
    ref_names = set()
    for m in col_refs:
        name = m[0] if m[0] else m[1]
        if name in ("abs", "sqrt", "log", "log10", "exp", "sin", "cos", "tan",
                     "floor", "ceil", "round", "np", "where", "pi", "e", "True",
                     "False", "and", "or", "not", "in", "is"):
            continue
        ref_names.add(name)

    for col_name in ref_names:
        if col_name not in df.columns:
            return jsonify({"success": False, "error": f"列「{col_name}」不存在"}), 400

    final_name = new_name
    suffix = 1
    while final_name in df.columns or final_name in SESSIONS[sid].get("derived_columns", {}):
        suffix += 1
        final_name = f"{new_name}_{suffix}"

    cols_to_quote = [c for c in df.columns if re.search(r'[^\w一-鿿]', str(c)) or str(c)[0].isdigit()]
    safe_expr = expression
    for c in cols_to_quote:
        safe_expr = re.sub(r'(?<!`)' + re.escape(str(c)) + r'(?!`)', f'`{c}`', safe_expr)

    try:
        result = df.eval(safe_expr, engine="python")
        if isinstance(result, (pd.Series,)):
            df[final_name] = result.values
        else:
            df[final_name] = result
    except Exception as e:
        return jsonify({"success": False, "error": f"表达式计算失败: {str(e)[:200]}"}), 400

    safe_write_parquet(fp, df)
    add_derived(sid, final_name, f"计算: {expression}", "computed")
    fields = refresh_fields(sid, df)
    return jsonify({
        "success": True, "columnName": final_name,
        "fields": fields, "rowCount": len(df), "colCount": len(df.columns)
    })


@app.route("/api/columns/standardize", methods=["POST"])
def standardize_columns():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    sid = body.get("sessionId", "")
    columns = body.get("columns", [])
    method = body.get("method", "zscore")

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
            df[new_name] = 0.0 if rng == 0 else (df[col] - data.min()) / rng
            origin = f"Min-Max归一化自 {col} (0~1)"

        new_cols.append(new_name)
        add_derived(sid, new_name, origin, "standardized")

    if not new_cols:
        return jsonify({"success": False, "error": "没有可用列被转换"}), 400

    safe_write_parquet(fp, df)
    fields = refresh_fields(sid, df)
    return jsonify({
        "success": True, "newColumns": new_cols,
        "fields": fields, "rowCount": len(df), "colCount": len(df.columns)
    })


# ── 数据拆分 ──

@app.route("/api/data/split", methods=["POST"])
def split_data():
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

        split_df = df[column].astype(str).str.split(delimiter, n=max_splits if max_splits >= 0 else -1, expand=True)
        if split_df.shape[1] == 1:
            return jsonify({"success": False, "error": "未找到分隔符，请检查分隔符是否正确"}), 400

        for i in range(split_df.shape[1]):
            cname = new_names[i].strip() if i < len(new_names) and new_names[i].strip() else f"{column}_拆分{i+1}"
            final_cname = cname
            s = 1
            while final_cname in df.columns or final_cname in SESSIONS[sid].get("derived_columns", {}):
                s += 1
                final_cname = f"{cname}_{s}"
            vals = split_df[i].str.strip()
            numeric_vals = pd.to_numeric(vals, errors="coerce")
            if numeric_vals.notna().sum() / max(len(vals), 1) >= 0.8:
                df[final_cname] = numeric_vals
            else:
                df[final_cname] = vals.values
            new_cols.append(final_cname)
            add_derived(sid, final_cname, f"拆分自 {column} (分隔符: {delimiter})", "split")

    elif method == "bins":
        bin_type = body.get("binType", "quantile")
        n_bins = int(body.get("nBins", 4) or 4)
        labels = body.get("labels", None)
        new_name = (body.get("newColumnName", "") or f"{column}_分段").strip()

        if not pd.api.types.is_numeric_dtype(df[column]):
            return jsonify({"success": False, "error": f"列「{column}」不是数值类型，无法分箱"}), 400

        data_col = df[column].dropna()
        if len(data_col) < n_bins:
            return jsonify({"success": False, "error": f"有效数据量({len(data_col)})小于箱数({n_bins})"}), 400

        if labels:
            if isinstance(labels, str):
                labels = [l.strip() for l in labels.split(",") if l.strip()]
            if len(labels) != n_bins:
                labels = None

        try:
            if bin_type == "quantile":
                binned = pd.qcut(df[column], q=n_bins, labels=labels, duplicates="drop")
            else:
                binned = pd.cut(df[column], bins=n_bins, labels=labels)
        except Exception as e:
            return jsonify({"success": False, "error": f"分箱失败: {str(e)[:200]}"}), 400

        final_name = new_name
        s = 1
        while final_name in df.columns or final_name in SESSIONS[sid].get("derived_columns", {}):
            s += 1
            final_name = f"{new_name}_{s}"
        df[final_name] = binned.astype(str)
        new_cols.append(final_name)
        add_derived(sid, final_name, f"分箱自 {column} ({bin_type}, {n_bins}箱)", "bins")

    safe_write_parquet(fp, df)
    fields = refresh_fields(sid, df)
    return jsonify({
        "success": True, "newColumns": new_cols,
        "fields": fields, "rowCount": len(df), "colCount": len(df.columns)
    })


# ── 数据筛选 ──

@app.route("/api/data/filter", methods=["POST"])
def filter_data():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    sid = body.get("sessionId", "")
    conditions = body.get("conditions", [])
    keep_mode = body.get("keepMode", "filter")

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
        if op in ("==", "!="):
            try:
                mask = df[col] == float(val) if op == "==" else df[col] != float(val)
            except (ValueError, TypeError):
                mask = df[col].astype(str) == str(val) if op == "==" else df[col].astype(str) != str(val)
        elif op in (">", "<", ">=", "<="):
            numeric = pd.to_numeric(df[col], errors="coerce")
            target = float(val)
            if op == ">": mask = numeric > target
            elif op == "<": mask = numeric < target
            elif op == ">=": mask = numeric >= target
            else: mask = numeric <= target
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

    safe_write_parquet(fp, df)
    fields = infer_fields(df)
    return jsonify({
        "success": True, "removedRows": before - after,
        "rowCount": after, "colCount": len(df.columns),
        "fields": fields
    })


# ── 透视表 ──

@app.route("/api/data/pivot", methods=["POST"])
def pivot_data():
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
        if isinstance(pivot.columns, pd.MultiIndex):
            pivot.columns = ["_".join(str(c) for c in col if c).strip("_") for col in pivot.columns]
    except Exception as e:
        return jsonify({"success": False, "error": f"透视表生成失败: {str(e)[:200]}"}), 400

    if pivot.empty:
        return jsonify({"success": False, "error": "透视结果为空"}), 400

    safe_write_parquet(fp, pivot)
    SESSIONS[sid]["derived_columns"] = {}
    fields = infer_fields(pivot)
    return jsonify({
        "success": True,
        "rowCount": len(pivot), "colCount": len(pivot.columns),
        "fields": fields,
        "preview": pivot.head(100).fillna("").to_dict(orient="records")
    })
