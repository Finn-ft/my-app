"""数据分析工具 — 核心路由层
index / upload / visitors / security headers / debug / auth
"""
import os, json, uuid, time, logging, html as html_mod
from datetime import datetime
from pathlib import Path
from collections import defaultdict
from functools import wraps

import pandas as pd
from flask import request, jsonify, send_file, session, redirect, url_for
import sys

# 兼容 python app.py（模块名 __main__）和 import app 两种启动方式
_app_module = sys.modules.get("__main__")
if _app_module and hasattr(_app_module, "app"):
    app = _app_module.app
else:
    from app import app

from services import (
    SESSIONS, SESSIONS_LOCK, UPLOAD_DIR,
    cleanup_sessions, infer_fields as _unused_infer_fields,
)
from utils import (
    validate_file_type, read_dataframe, clean_dataframe, convert_and_encode,
)


# ── 登录频率限制 ──

_login_attempts = defaultdict(list)


def _check_rate_limit(ip):
    """检查 IP 的登录尝试频率。1 分钟内最多 5 次。返回 (是否超限, 剩余次数)。"""
    now = time.time()
    _login_attempts[ip] = [t for t in _login_attempts[ip] if now - t < 60]
    if len(_login_attempts[ip]) >= 5:
        return True, 0
    return False, 5 - len(_login_attempts[ip])


# ── 访客记录 + 全局登录保护 ──

VISITOR_LOG = []
# 无需登录即可访问的路径
PUBLIC_PATHS = {"/login", "/api/login", "/api/logout"}


@app.before_request
def track_visitor_and_check_auth():
    """记录访客信息，并对非公开路径执行登录检查。"""
    ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    VISITOR_LOG.append({
        "ip": (ip or "unknown").split(",")[0].strip(),
        "path": request.path,
        "time": datetime.now().strftime("%H:%M:%S"),
        "ua": (request.headers.get("User-Agent", "") or "")[:80],
    })
    if len(VISITOR_LOG) > 200:
        VISITOR_LOG.pop(0)

    # 登录检查：跳过公开路径和静态资源
    if request.path in PUBLIC_PATHS:
        return
    if request.path.startswith("/static/"):
        return
    if not session.get("logged_in"):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "未登录，请先登录"}), 401
        return redirect(url_for("login_page"))


@app.route("/")
def index():
    return send_file(Path(__file__).parent / "templates" / "index.html")


@app.route("/test")
def test_upload_page():
    return send_file(str(Path(__file__).parent / "templates" / "upload_test.html"))


# ── 认证路由 ──

@app.route("/login")
def login_page():
    """登录页面。已登录用户直接跳转主页。"""
    if session.get("logged_in"):
        return redirect(url_for("index"))
    return send_file(Path(__file__).parent / "templates" / "login.html")


@app.route("/api/login", methods=["POST"])
def api_login():
    """登录验证接口。校验用户名密码，设置 session（含限流和 session fixation 防护）。"""
    ip = (request.headers.get("X-Forwarded-For", request.remote_addr) or "").split(",")[0].strip()

    # 频率限制
    blocked, remaining = _check_rate_limit(ip)
    if blocked:
        return jsonify({"success": False, "error": "尝试次数过多，请 1 分钟后再试"}), 429

    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not username or not password:
        _login_attempts[ip].append(time.time())
        return jsonify({"success": False, "error": "请输入用户名和密码"}), 400

    # 从 app 模块读取配置的凭证，使用常量时间比较
    try:
        from app import LOGIN_USERNAME, verify_password
    except ImportError:
        LOGIN_USERNAME = os.environ.get("LOGIN_USERNAME") or ""
        verify_password = lambda pw: False

    if not LOGIN_USERNAME:
        _login_attempts[ip].append(time.time())
        logging.getLogger(__name__).error("登录凭证未配置")
        return jsonify({"success": False, "error": "服务器登录配置错误"}), 500

    if username == LOGIN_USERNAME and verify_password(password):
        session.clear()  # 防 session fixation：登录前清除旧 session
        session["logged_in"] = True
        session["username"] = username
        session.permanent = True
        _login_attempts.pop(ip, None)  # 登录成功后清除尝试记录
        return jsonify({"success": True, "username": username})

    _login_attempts[ip].append(time.time())
    return jsonify({"success": False, "error": "用户名或密码错误"}), 401


@app.route("/api/logout", methods=["POST"])
def api_logout():
    """登出接口。清除 session 并返回登录页地址。"""
    session.clear()
    return jsonify({"success": True, "redirect": "/login"})


@app.route("/_debug_paths")
def debug_paths():
    """调试端点。仅在 Flask debug 模式下可用。"""
    if not app.debug:
        return jsonify({"success": False, "error": "Not found"}), 404
    import inspect
    lines = []
    for p in sys.path:
        mp = os.path.join(p, 'modules', 'regression.py')
        if os.path.isfile(mp):
            with open(mp, encoding='utf-8') as f:
                has = 'coef_stats' in f.read()
            lines.append(f'[{"NEW" if has else "OLD"}] {mp}')
    lines.append('---')
    import modules.regression as mr
    lines.append(f'Loaded: {mr.__file__}')
    src = inspect.getsource(mr.RegressionAnalyzer._ols_regression)
    has_coef = 'coef_stats' in src
    lines.append(f'Has coef_stats in source: {has_coef}')
    return '<br>'.join(lines)


# ── 文件上传 ──

@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"success": False, "error": "未接收到文件"}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"success": False, "error": "文件名为空"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext == ".et":
        return jsonify({"success": False, "error": "WPS .et 格式不支持，请在 WPS 中另存为 .xlsx 后上传"}), 400
    if ext not in (".csv", ".xlsx", ".xls"):
        return jsonify({"success": False, "error": f"不支持: {ext}，请上传 CSV 或 Excel"}), 400

    try:
        raw = file.read()
        if not validate_file_type(raw, ext):
            return jsonify({"success": False, "error": f"文件类型不匹配，扩展名 {ext} 与内容不符"}), 400

        df = read_dataframe(raw, ext)
        if df.empty:
            return jsonify({"success": False, "error": "文件无数据"}), 400
        df = clean_dataframe(df, raw, ext)
        df, encodings = convert_and_encode(df)

        cleanup_sessions()
        sid = str(uuid.uuid4())
        UPLOAD_DIR.mkdir(exist_ok=True)
        cp = UPLOAD_DIR / f"{sid}.parquet"
        df.to_parquet(str(cp))
        with SESSIONS_LOCK:
            SESSIONS[sid] = {"filepath": str(cp), "created": time.time(), "derived_columns": {}, "fileName": file.filename}

        # 将 sid 存入 Flask session，实现跨页面数据共享
        session["sid"] = sid
        session["fileName"] = file.filename

        from utils import infer_fields
        fields = infer_fields(df)
        for f in fields:
            if f["name"] in encodings:
                f["kind"] = "numeric"
                f["encodedFrom"] = encodings[f["name"]]["source"]
                f["encoding"] = encodings[f["name"]]["mapping"]

        return jsonify({"success": True, "sessionId": sid, "fileName": file.filename,
                        "rowCount": len(df), "colCount": len(df.columns),
                        "fields": fields, "encodings": encodings,
                        "preview": df.head(100).fillna("").to_dict(orient="records")})
    except Exception as e:
        logging.getLogger(__name__).exception("文件解析失败: %s", e)
        return jsonify({"success": False, "error": "文件解析失败，请检查文件格式是否有效"}), 400


# ── 跨页面数据会话 API ──

@app.route("/api/session")
def get_current_session():
    """获取当前数据会话的完整信息（字段、行列数等）。用于方法页面初始化。"""
    sid = session.get("sid", "")
    if not sid or sid not in SESSIONS:
        return jsonify({"success": False, "error": "无可用数据，请先上传文件"}), 400
    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        from utils import infer_fields
        fields = infer_fields(df)
        # 标记派生列
        for f in fields:
            if f["name"] in SESSIONS[sid].get("derived_columns", {}):
                f["kind"] = "derived"
        return jsonify({"success": True, "sessionId": sid,
                        "fileName": SESSIONS[sid].get("fileName", "未知文件"),
                        "rowCount": len(df), "colCount": len(df.columns),
                        "fields": fields})
    except Exception as e:
        logging.getLogger(__name__).exception("获取会话信息失败")
        return jsonify({"success": False, "error": "会话数据读取失败"}), 500


@app.route("/api/check-session")
def check_session():
    """轻量检查：当前是否有可用的数据会话。方法页面加载时调用。"""
    sid = session.get("sid", "")
    if not sid or sid not in SESSIONS:
        return jsonify({"success": True, "hasData": False})
    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        return jsonify({"success": True, "hasData": True, "sessionId": sid,
                        "fileName": SESSIONS[sid].get("fileName", ""),
                        "rowCount": len(df), "colCount": len(df.columns)})
    except Exception:
        return jsonify({"success": True, "hasData": False})


@app.route("/api/clear-session", methods=["POST"])
def clear_data_session():
    """清除当前数据会话，释放 parquet 文件。"""
    sid = session.pop("sid", None)
    session.pop("fileName", None)
    if sid:
        from services import remove_session
        remove_session(sid)
    return jsonify({"success": True})


# ── 方法页面路由 ──

@app.route("/method/<name>")
def method_page(name):
    """服务通用分析方法页面模板。方法名由前端 JS 从 URL 提取。"""
    return send_file(Path(__file__).parent / "templates" / "method.html")


# ── 分析预设 API（服务端存储）──

PRESETS_DIR = Path(__file__).parent / "presets"
PRESETS_DIR.mkdir(exist_ok=True)


def _preset_file(username):
    """获取用户的预设文件路径。"""
    safe = "".join(c for c in username if c.isalnum() or c in "_-")
    return PRESETS_DIR / f"{safe or 'default'}.json"


def _load_presets(username):
    """加载用户的预设。"""
    fp = _preset_file(username)
    if not fp.exists():
        return {}
    try:
        with open(fp, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}


def _save_presets(username, data):
    """保存用户的预设。"""
    fp = _preset_file(username)
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


@app.route("/api/presets", methods=["GET"])
def list_presets():
    """获取当前用户的所有分析预设。"""
    username = session.get("username", "default")
    presets = _load_presets(username)
    return jsonify({"success": True, "presets": presets})


@app.route("/api/presets", methods=["POST"])
def save_preset():
    """保存一个分析预设。"""
    username = session.get("username", "default")
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"success": False, "error": "预设名称不能为空"}), 400
    presets = _load_presets(username)
    presets[name] = {"method": data.get("method", ""),
                     "params": data.get("params", {}),
                     "savedForm": data.get("savedForm", {}),
                     "ts": datetime.now().strftime("%Y-%m-%d")}
    _save_presets(username, presets)
    return jsonify({"success": True, "presets": presets})


@app.route("/api/presets/<name>", methods=["DELETE"])
def delete_preset(name):
    """删除一个分析预设。"""
    username = session.get("username", "default")
    presets = _load_presets(username)
    presets.pop(name, None)
    _save_presets(username, presets)
    return jsonify({"success": True, "presets": presets})


# ── 访客页面 ──

@app.route("/api/visitors")
def view_visitors():
    row_html = ""
    for v in reversed(VISITOR_LOG[-100:]):
        row_html += ("<tr><td>%s</td><td>%s</td><td>%s</td>"
                     "<td style=\"font-size:11px;color:#999\">%s</td></tr>") % (
            html_mod.escape(v["time"]), html_mod.escape(v["ip"]),
            html_mod.escape(v["path"]), html_mod.escape(v.get("ua", "")))
    return """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><title>访客记录</title>
<style>body{font-family:monospace;max-width:900px;margin:20px auto;color:#333}
table{width:100%%;border-collapse:collapse}th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #eee}
th{background:#f5f6fa}</style></head><body>
<h2>访客记录（最近100条）</h2><table><tr><th>时间</th><th>IP</th><th>路径</th><th>UA</th></tr>%s</table>
<p style="color:#999;margin-top:16px">共 %d 条记录</p>
</body></html>""" % (row_html, len(VISITOR_LOG))


# ── 智能分析建议 ──

@app.route("/api/suggest", methods=["GET"])
def suggest_methods():
    """根据数据特征推荐合适的分析方法。"""
    sid = request.args.get("sessionId", "")
    if sid not in SESSIONS:
        return jsonify({"success": False, "error": "会话已过期"}), 400
    try:
        df = pd.read_parquet(SESSIONS[sid]["filepath"])
        suggestions = []
        n = len(df)
        num_cols = df.select_dtypes(include=["number"]).columns.tolist()
        cat_cols = df.select_dtypes(exclude=["number", "datetime"]).columns.tolist()
        date_cols = df.select_dtypes(include=["datetime"]).columns.tolist()
        n_num, n_cat = len(num_cols), len(cat_cols)
        miss_rate = df.isna().mean().mean()

        # 数据质量评估
        quality_score = 100 - min(miss_rate * 200, 30) - min(max(0, (20-n)*2), 15)
        quality_score = max(0, round(quality_score))
        if quality_score < 60:
            suggestions.append({"method": "comprehensive", "label": "综合报告",
                "reason": "数据质量评分 " + str(quality_score) + " 分，建议先全面了解数据状况", "priority": 1})
            suggestions.append({"method": "visualization", "label": "可视化图表",
                "reason": "查看缺失值热图和分布，找出需要清洗的地方", "priority": 2})

        # 基础探索（总是推荐）
        suggestions.append({"method": "descriptive", "label": "描述统计",
            "reason": "了解各字段的均值、标准差、分位数等基本特征", "priority": 3})

        # 数值分析推荐
        if n_num >= 2:
            suggestions.append({"method": "correlation", "label": "关联分析",
                "reason": str(n_num) + " 个数值字段，可探索变量间的相关关系", "priority": 4})
        if n_num >= 2:
            suggestions.append({"method": "regression", "label": "回归分析",
                "reason": "构建预测模型，量化自变量对因变量的影响", "priority": 4})

        # 分类对比推荐
        if n_num >= 1 and n_cat >= 1:
            binary_cats = [c for c in cat_cols if 2 <= df[c].nunique() <= 10]
            if binary_cats:
                suggestions.append({"method": "hypothesis", "label": "假设检验",
                    "reason": "有 " + str(len(binary_cats)) + " 个分组变量(" + ", ".join(binary_cats[:3]) + ")，可做组间差异分析", "priority": 5})

        # 时间序列
        if date_cols and n_num >= 1:
            suggestions.append({"method": "forecasting", "label": "时间序列预测",
                "reason": "有日期列 '" + date_cols[0] + "' + 数值列，可做趋势预测", "priority": 5})
        elif n_num >= 1 and n >= 20:
            suggestions.append({"method": "timeseries", "label": "时间序列分析",
                "reason": "样本量 " + str(n) + "，可分析趋势和季节性", "priority": 5})

        # 降维/分类
        if n_num >= 4:
            suggestions.append({"method": "factor", "label": "因子分析",
                "reason": str(n_num) + " 个数值字段，可降维提取潜在因子", "priority": 6})
        if n_num >= 3:
            suggestions.append({"method": "clustering", "label": "聚类与降维",
                "reason": "可探索数据的自然分组结构", "priority": 6})

        # 分类预测
        binary_targets = [c for c in num_cols if df[c].nunique() == 2]
        if binary_targets and n_num >= 2:
            suggestions.append({"method": "logistic", "label": "逻辑回归",
                "reason": "存在二分类字段 '" + binary_targets[0] + "'，可做分类预测", "priority": 7})

        # 机器学习（大数据）
        if n >= 100 and n_num >= 3:
            suggestions.append({"method": "random_forest", "label": "随机森林",
                "reason": "样本量充足(" + str(n) + "行)，可训练集成学习模型", "priority": 8})

        # 正态性
        if n_num >= 1:
            suggestions.append({"method": "normality", "label": "正态性检验",
                "reason": "检验数据是否符合正态分布，决定后续用参数/非参数方法", "priority": 8})

        # 高级方法
        if n_cat >= 1 and n_num >= 2:
            suggestions.append({"method": "ancova", "label": "协方差分析",
                "reason": "有分组变量和协变量，可控制混杂因素", "priority": 9})

        # 排序去重
        suggestions.sort(key=lambda x: (x["priority"], x["label"]))
        # 去重（同 method 只保留第一个）
        seen = set()
        unique = []
        for s in suggestions:
            if s["method"] not in seen:
                seen.add(s["method"])
                unique.append(s)

        return jsonify({
            "success": True,
            "dataProfile": {
                "rows": n, "cols": len(df.columns),
                "numericCols": n_num, "categoricalCols": n_cat,
                "dateCols": len(date_cols),
                "missingRate": round(miss_rate * 100, 1),
                "qualityScore": quality_score,
                "sampleSize": "大样本" if n >= 100 else "中等" if n >= 30 else "小样本",
            },
            "suggestions": unique[:8],
        })
    except Exception:
        logging.getLogger(__name__).exception("智能建议生成失败")
        return jsonify({"success": False, "error": "分析建议生成失败，请重试"}), 500


# ── 安全头 ──

@app.after_request
def security_headers(response):
    for k, v in {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                 "X-XSS-Protection": "1; mode=block", "Referrer-Policy": "strict-origin-when-cross-origin",
                 "Permissions-Policy": "camera=(), microphone=(), geolocation=()"}.items():
        response.headers[k] = v
    return response
