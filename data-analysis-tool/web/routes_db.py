"""数据分析工具 — 数据库与 LLM 路由
/api/db/*  /api/interpret
"""
import re, json, uuid, time, logging

import pandas as pd
from flask import request, jsonify
import sys

_app_module = sys.modules.get("__main__")
if _app_module and hasattr(_app_module, "app"):
    app = _app_module.app
else:
    from app import app

from services import (
    SESSIONS, SESSIONS_LOCK, UPLOAD_DIR,
    cleanup_sessions,
)
from utils import infer_fields


# ── 数据库直连 ──

@app.route("/api/db/status", methods=["GET"])
def db_status():
    """检查数据库连接状态。"""
    from db import get_db_connection, _find_database_url
    url = _find_database_url()
    if not url:
        return jsonify({"connected": False, "error": "未配置 DATABASE_URL"})
    masked = re.sub(r":([^:@]+)@", ":****@", url)
    conn, db_type = get_db_connection()
    if conn:
        try:
            conn.close()
        except Exception:
            pass
        return jsonify({"connected": True, "dbType": db_type, "url": masked})
    return jsonify({"connected": False, "error": db_type, "url": masked})


@app.route("/api/db/tables", methods=["GET"])
def db_tables():
    """列出数据库中的所有表。"""
    from db import get_db_connection, list_tables
    conn, db_type = get_db_connection()
    if conn is None:
        return jsonify({"success": False, "error": db_type}), 400
    try:
        tables = list_tables(conn, db_type)
        return jsonify({"success": True, "tables": tables, "dbType": db_type})
    finally:
        try:
            conn.close()
        except Exception:
            pass


@app.route("/api/db/load", methods=["POST"])
def db_load():
    """从数据库表加载数据，创建一个新会话。"""
    from db import get_db_connection, list_tables, load_table_data

    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400
    table_name = body.get("table", "")
    if not table_name:
        return jsonify({"success": False, "error": "请指定表名"}), 400

    conn, db_type = get_db_connection()
    if conn is None:
        return jsonify({"success": False, "error": db_type}), 400

    try:
        tables = list_tables(conn, db_type)
        if table_name not in tables:
            return jsonify({"success": False, "error": f"表「{table_name}」不存在。可用表: {', '.join(tables[:10])}"}), 400

        columns, rows = load_table_data(conn, db_type, table_name)
        if not columns:
            return jsonify({"success": False, "error": "表为空或无法读取"}), 400

        df = pd.DataFrame(rows, columns=columns)

        cleanup_sessions()
        sid = str(uuid.uuid4())
        UPLOAD_DIR.mkdir(exist_ok=True)
        cp = UPLOAD_DIR / f"{sid}.parquet"
        df.to_parquet(str(cp))
        with SESSIONS_LOCK:
            SESSIONS[sid] = {"filepath": str(cp), "created": time.time(), "derived_columns": {}}

        fields = infer_fields(df)
        return jsonify({
            "success": True, "sessionId": sid,
            "fileName": f"[DB] {table_name}",
            "rowCount": len(df), "colCount": len(df.columns),
            "fields": fields, "encodings": {},
            "preview": df.head(100).fillna("").to_dict(orient="records"),
        })
    except Exception as e:
        logging.getLogger(__name__).exception("数据库加载失败: %s", e)
        return jsonify({"success": False, "error": "数据库加载失败，请检查表结构和连接"}), 500
    finally:
        try:
            conn.close()
        except Exception:
            pass


# ── LLM 分析解读 ──

@app.route("/api/interpret", methods=["POST"])
def llm_interpret():
    """调用 LLM 对分析结果生成自然语言解读。"""
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"success": False, "error": "请求体为空"}), 400

    from llm import get_interpretation, is_available

    if not is_available():
        return jsonify({
            "success": False,
            "error": "未配置 ANTHROPIC_API_KEY。请在项目根目录 .env 文件中添加 ANTHROPIC_API_KEY=your_key"
        }), 400

    method_label = body.get("methodLabel", "")
    stats = body.get("stats", {})
    text = body.get("text", "")
    tables = body.get("tables", [])
    sample_size = body.get("sampleSize", 0)

    interpretation, error = get_interpretation(method_label, stats, text, tables, sample_size)

    if error:
        return jsonify({"success": False, "error": error}), 500

    return jsonify({"success": True, "interpretation": interpretation})
