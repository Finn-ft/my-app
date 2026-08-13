"""数据分析工具 — 预处理与导出路由
/api/preprocess  /api/export/*
"""
import json, base64, time
from io import BytesIO
from datetime import datetime

import pandas as pd
from flask import request, jsonify, send_file
import sys

_app_module = sys.modules.get("__main__")
if _app_module and hasattr(_app_module, "app"):
    app = _app_module.app
else:
    from app import app

from services import SESSIONS, HISTORY_DIR
from utils import safe_write_parquet, infer_fields


# ── 预处理 ──

@app.route("/api/preprocess", methods=["POST"])
def preprocess_data():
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
        before = len(df)

        # ── 列操作 ──
        if strategy == "drop_column":
            if col in df.columns:
                df.drop(columns=[col], inplace=True)
                applied.append(f"删除列: {col}")
        elif strategy == "rename_column":
            new_name = act.get("newName", "")
            if col in df.columns and new_name and new_name not in df.columns:
                df.rename(columns={col: new_name}, inplace=True)
                applied.append(f"重命名: {col} → {new_name}")

        # ── 缺失值处理 ──
        elif strategy == "drop_na_rows":
            if col in df.columns:
                df.dropna(subset=[col], inplace=True)
                applied.append(f"删除'{col}'含空行: {before - len(df)} 行")
        elif strategy == "drop_na_rows_any":
            df.dropna(inplace=True)
            applied.append(f"删除所有含空行: {before - len(df)} 行")
        elif strategy == "fill_mean":
            if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                val = df[col].mean()
                df[col] = df[col].fillna(val)
                applied.append(f"{col} 填充均值: {val:.4f}")
        elif strategy == "fill_median":
            if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                val = df[col].median()
                df[col] = df[col].fillna(val)
                applied.append(f"{col} 填充中位数: {val:.4f}")
        elif strategy == "fill_mode":
            if col in df.columns:
                mode_vals = df[col].mode()
                val = mode_vals[0] if len(mode_vals) > 0 else ""
                df[col] = df[col].fillna(val)
                applied.append(f"{col} 填充众数")
        elif strategy == "fill_value":
            val = act.get("value", 0)
            if col in df.columns:
                if pd.api.types.is_numeric_dtype(df[col]):
                    try: val = float(val)
                    except (ValueError, TypeError): pass
                df[col] = df[col].fillna(val)
                applied.append(f"{col} 填充值: {val}")
        elif strategy == "fill_forward":
            if col in df.columns:
                df[col] = df[col].fillna(method="ffill")
                applied.append(f"{col} 前向填充")
        elif strategy == "fill_backward":
            if col in df.columns:
                df[col] = df[col].fillna(method="bfill")
                applied.append(f"{col} 后向填充")

        # ── 文本清洗 ──
        elif strategy == "trim_whitespace":
            if col in df.columns and df[col].dtype == "object":
                df[col] = df[col].astype(str).str.strip()
                applied.append(f"{col} 去除首尾空格")
        elif strategy == "to_lowercase":
            if col in df.columns:
                df[col] = df[col].astype(str).str.lower()
                applied.append(f"{col} 转为小写")
        elif strategy == "to_uppercase":
            if col in df.columns:
                df[col] = df[col].astype(str).str.upper()
                applied.append(f"{col} 转为大写")
        elif strategy == "replace_value":
            old_val = act.get("oldValue", "")
            new_val = act.get("newValue", "")
            if col in df.columns:
                count = (df[col] == old_val).sum()
                df[col] = df[col].replace(old_val, new_val)
                applied.append(f"{col} 替换: {old_val}→{new_val} ({count}处)")

        # ── 数值清洗 ──
        elif strategy == "to_numeric":
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
                applied.append(f"{col} 转为数值")
        elif strategy == "round_values":
            decimals = int(act.get("decimals", 2))
            if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                df[col] = df[col].round(decimals)
                applied.append(f"{col} 四舍五入至{decimals}位")

        # ── 异常值处理 ──
        elif strategy == "winsorize":
            lower = float(act.get("lower", 0.01))
            upper = float(act.get("upper", 0.99))
            if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                lo = df[col].quantile(lower)
                hi = df[col].quantile(upper)
                df[col] = df[col].clip(lo, hi)
                applied.append(f"{col} 缩尾处理 ({lower:.0%}-{upper:.0%})")
        elif strategy == "drop_outliers_iqr":
            multiplier = float(act.get("multiplier", 1.5))
            if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                q1, q3 = df[col].quantile(0.25), df[col].quantile(0.75)
                iqr = q3 - q1
                lower, upper = q1 - multiplier * iqr, q3 + multiplier * iqr
                df = df[(df[col] >= lower) & (df[col] <= upper)]
                applied.append(f"{col} IQR去异常值: 保留{len(df)}/{before}行")

        # ── 行操作 ──
        elif strategy == "remove_duplicates":
            subset = [c for c in (act.get("subset", []) or []) if c in df.columns]
            df.drop_duplicates(subset=subset or None, inplace=True)
            applied.append(f"删除重复行: {before - len(df)} 行")
        elif strategy == "drop_na_cols_threshold":
            threshold = float(act.get("threshold", 0.5))
            min_count = int((1 - threshold) * len(df))
            df.dropna(axis=1, thresh=min_count, inplace=True)
            applied.append(f"删除缺失率>{threshold:.0%}的列")

        # ── 编码 ──
        elif strategy == "onehot_encode":
            if col in df.columns:
                dummies = pd.get_dummies(df[col], prefix=col, drop_first=True)
                df = pd.concat([df, dummies], axis=1)
                applied.append(f"{col} One-Hot编码: {len(dummies.columns)}列")
        elif strategy == "label_encode":
            if col in df.columns:
                codes = {v: i for i, v in enumerate(df[col].dropna().unique())}
                df[col + "_编码"] = df[col].map(codes)
                applied.append(f"{col} 标签编码: {len(codes)}类")

    safe_write_parquet(fp, df)
    fields = infer_fields(df)
    return jsonify({"success": True, "applied": applied,
                    "fields": fields, "rowCount": len(df), "colCount": len(df.columns)})


# ── 导出 ──

@app.route("/api/export/data", methods=["GET"])
def export_data():
    sid = request.args.get("sessionId", "")
    fmt = request.args.get("format", "xlsx")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    fp = SESSIONS[sid]["filepath"]
    df = pd.read_parquet(fp)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if fmt == "csv":
        buf = BytesIO()
        df.to_csv(buf, index=False, encoding="utf-8-sig")
        buf.seek(0)
        return send_file(buf, mimetype="text/csv", as_attachment=True,
                         download_name=f"data_export_{ts}.csv")
    buf = BytesIO()
    df.to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name=f"data_export_{ts}.xlsx")


@app.route("/api/export/chart", methods=["POST"])
def export_chart():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    b64_data = body.get("image", "")
    chart_name = body.get("name", "chart")
    if "," in b64_data:
        b64_data = b64_data.split(",", 1)[1]
    try:
        img_bytes = base64.b64decode(b64_data)
    except Exception:
        return jsonify({"success": False, "error": "图片数据无效"}), 400
    safe_name = chart_name.replace(" ", "_").replace("/", "_")
    return send_file(BytesIO(img_bytes), mimetype="image/png",
                     as_attachment=True, download_name=f"{safe_name}.png")


@app.route("/api/export/<rid>")
def export_report(rid):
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
