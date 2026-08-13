"""A-Quant 股票量化分析系统 — Flask 应用入口
启动: python app.py → http://localhost:5001
"""
import sys
sys.dont_write_bytecode = True  # 禁止生成pyc，每次从源码加载
import os, json, hashlib, hmac
from pathlib import Path

import numpy as np
from flask import Flask, jsonify

# ── 加载 .env 配置 ──

def _load_env():
    """从项目根目录 .env 读取配置到 os.environ。"""
    env_path = Path(__file__).parent.parent / ".env"
    if not env_path.exists():
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip('"').strip("'")
            if key not in os.environ:
                os.environ[key] = val

_load_env()

# ── 凭证校验 ──

LOGIN_USERNAME = os.environ.get("LOGIN_USERNAME")
LOGIN_PASSWORD = os.environ.get("LOGIN_PASSWORD")
SESSION_SECRET_KEY = os.environ.get("SESSION_SECRET_KEY")

if not LOGIN_USERNAME or not LOGIN_PASSWORD:
    raise RuntimeError("请在 a-quant/.env 中设置 LOGIN_USERNAME 和 LOGIN_PASSWORD")
if not SESSION_SECRET_KEY:
    raise RuntimeError("请在 a-quant/.env 中设置 SESSION_SECRET_KEY")

def verify_password(pw):
    return hmac.compare_digest(
        hashlib.sha256(LOGIN_PASSWORD.encode()).digest(),
        hashlib.sha256(pw.encode()).digest(),
    )

# ── Flask 初始化 ──

app = Flask(__name__)
app.secret_key = SESSION_SECRET_KEY
app.config["SESSION_PERMANENT"] = True
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 8
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# 模型存储目录
MODELS_DIR = Path(__file__).parent.parent / "models"
MODELS_DIR.mkdir(exist_ok=True)

# 扫描配置
DEFAULT_SCAN_POOL = os.environ.get("DEFAULT_SCAN_POOL", "hs300")
SCAN_INTERVAL = int(os.environ.get("SCAN_INTERVAL", "300"))

# ── 注册路由 ──

import routes  # noqa: E402

# ── 主入口 ──

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    print("=" * 50)
    print("  A-Quant 股票量化分析系统  v1.0")
    print(f"  本机访问 → http://127.0.0.1:{port}")
    print("=" * 50)
    import data_fetcher
    data_fetcher.warmup()  # 后台预加载指数+成分股，减少首次访问延迟
    app.run(host=host, port=port, debug=False, threaded=True)
