"""数据分析工具 — 纯工具函数
无 Flask 依赖，不访问 app 全局状态。
"""
import os, re, base64, shutil, tempfile
from io import BytesIO
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
try:
    plt.rcParams["font.sans-serif"] = ["Noto Sans SC", "SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
except Exception:
    pass

import pandas as pd
import numpy as np

# chardet 用于 CSV 编码检测，非必需依赖
try:
    import chardet
except ImportError:
    chardet = None


# ── Parquet 安全写入 ──

def safe_write_parquet(fp, df):
    """原子写入：先写备份，成功再替换。避免写入中途崩溃损坏数据。
    首次写入时无备份文件，直接写入后返回。
    """
    backup = fp + ".bak"
    if not os.path.exists(fp):
        # 首次写入，无需备份
        df.to_parquet(fp)
        return
    shutil.copy2(fp, backup)
    try:
        df.to_parquet(fp)
        os.remove(backup)
    except Exception:
        shutil.copy2(backup, fp)
        raise


# ── 字段推断 ──

def infer_fields(df):
    """推断 DataFrame 各列的类型与统计信息。"""
    fields = []
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            kind = "numeric"
        elif pd.api.types.is_datetime64_any_dtype(df[col]):
            kind = "datetime"
        else:
            kind = "categorical"
        fields.append({
            "name": str(col),
            "kind": kind,
            "uniqueCount": int(df[col].nunique()),
            "missingCount": int(df[col].isna().sum()),
            "sampleValues": [str(v) for v in df[col].dropna().head(5).tolist()]
        })
    return fields


# ── 数字清洗 ──

def clean_number(val):
    """清洗数字字符串：去除逗号/货币符号/括号。"""
    if not isinstance(val, str):
        return val
    for ch in [",", "，", "¥", "￥", "$", "€", "£", "元", " ", "　"]:
        val = val.replace(ch, "")
    val = re.sub(r"\([^)]*\)", "", val)
    val = re.sub(r"（[^）]*）", "", val)
    return val.strip()


# ── 图表工具 ──

def charts_base64(paths):
    """将 PNG 文件路径列表转为 base64 data URL 列表。"""
    result = []
    for p in paths:
        if os.path.exists(p):
            with open(p, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            result.append({
                "name": os.path.basename(p).replace(".png", ""),
                "base64": f"data:image/png;base64,{b64}"
            })
    return result


def make_chart_hook(tmp_dir, extra_files):
    """创建图表保存钩子，注入到 analyzer._save_chart。返回闭包函数。"""
    def _web_chart(fig, name, _tmp=tmp_dir, _ef=extra_files):
        p = os.path.join(_tmp, "{}.png".format(name.replace(" ", "_").replace("/", "_")))
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        _ef.append(p)
        return p
    return _web_chart


# ── 数值字段提取 ──

def numeric_cols(method, params, ds):
    """分析所需的数值字段列表。"""
    non_numeric_methods = {"chisquare", "friedman", "profiling"}
    if method in non_numeric_methods:
        return []

    fields_key_methods = {"reliability"}
    if method in fields_key_methods:
        return params.get("fields", ds.get("fields", []))

    key_map = {"correlation": "fields", "clustering": "fields", "anomaly": "fields",
               "factor": "fields", "normality": "fields", "reliability": "fields"}
    key = key_map.get(method)
    if method in ("descriptive", "hypothesis", "timeseries"):
        flds = params.get("fields", [])
        if flds:
            return flds
        return [params.get("valueField", ds.get("valueField", ""))]
    elif key == "valueField":
        return [params.get("valueField", ds.get("valueField", ""))]
    elif key == "fields":
        return params.get("fields", ds.get("fields", []))
    elif method == "regression":
        return [params.get("dependentVar", "")] + params.get("independentVars", [])
    elif method == "logistic":
        return [params.get("dependentVar", "")] + params.get("independentVars", [])
    elif method in ("decision_tree", "random_forest"):
        return [params.get("dependentVar", "")] + params.get("independentVars", [])
    elif method == "ancova":
        return [params.get("dependentVar", ""), params.get("covariate", "")]
    return ds.get("fields", [])


# ── 文件解析 ──

def validate_file_type(raw, ext):
    """校验文件魔数，防止仅靠扩展名绕过。"""
    if len(raw) < 4:
        return False
    magic_map = {
        ".xlsx": [b"PK\x03\x04"],
        ".xls":  [b"\xd0\xcf\x11\xe0"],
    }
    expected = magic_map.get(ext)
    if expected is None:
        return True  # CSV 无固定魔数
    return any(raw[:len(m)].startswith(m) for m in expected)


def read_dataframe(raw, ext):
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


def clean_dataframe(df, raw, ext):
    """清洗 DataFrame：智能表头检测、Unnamed 列清理。"""
    if ext in (".xlsx", ".xls") and all(str(c).startswith("Unnamed") for c in df.columns) and len(df) > 1:
        for i in range(min(10, len(df))):
            if len(df.iloc[i].dropna()) >= 2:
                df = pd.read_excel(BytesIO(raw), engine="openpyxl", header=i).dropna(how="all").reset_index(drop=True)
                break

    if any(not str(c).startswith("Unnamed") for c in df.columns):
        df = df.loc[:, ~df.columns.astype(str).str.match(r"^Unnamed")]
    if len(df.columns) == 0 or all(str(c).startswith("Unnamed") for c in df.columns):
        if len(df) > 0:
            df.columns = [str(v) if pd.notna(v) else f"列{i}" for i, v in enumerate(df.iloc[0])]
            df = df.iloc[1:].reset_index(drop=True)
    return df


def convert_and_encode(df):
    """类型转换 + 低基数分类自动编码。返回 (df, encodings)。"""
    for col in df.columns:
        if not (pd.api.types.is_string_dtype(df[col]) or df[col].dtype == "object"):
            continue
        nums = pd.to_numeric(df[col].apply(clean_number), errors="coerce")
        non_null = df[col].dropna()
        if len(non_null) > 0 and nums.notna().sum() / len(non_null) >= 0.8:
            df[col] = nums
        else:
            df[col] = df[col].fillna("").astype(str)

    encodings = {}
    for col in [c for c in df.columns if pd.api.types.is_string_dtype(df[c]) or df[c].dtype == "object"]:
        uv = df[col].dropna().unique()
        if 2 <= len(uv) <= 10:
            cmap = {str(v): i for i, v in enumerate(df[col].value_counts().index)}
            ec = f"{col}_编码"
            df[ec] = df[col].map(cmap).astype(float)
            encodings[ec] = {"source": col, "mapping": {str(k): int(v) for k, v in cmap.items()}}
    return df, encodings
