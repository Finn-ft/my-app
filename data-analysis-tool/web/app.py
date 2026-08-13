"""数据分析 Web 工具 — Flask 应用入口
启动: python app.py → http://localhost:5000

架构（v3.2 模块化）:
  app.py      — Flask 应用工厂 + 配置 + 主入口（本文件，~100 行）
  routes.py   — 核心路由处理器（index/upload/visitors/安全头/认证）
  services.py — 业务逻辑：会话/分析/历史（~200 行）
  utils.py    — 纯工具函数：图表/解析/字段推断（~200 行）
"""
import os, json, sys, secrets, hashlib, hmac
from pathlib import Path

import numpy as np
import pandas as pd

# 将 scripts/ 加入搜索路径，供 services.py 导入分析模块
SCRIPTS_DIR = str(Path(__file__).parent.parent / "scripts")
sys.path.insert(0, SCRIPTS_DIR)

from flask import Flask

# ── 加载 .env 配置 ──

def _load_env():
    """从项目根目录 .env 读取配置到 os.environ（不覆盖已有环境变量）。"""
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

if not LOGIN_USERNAME or not LOGIN_PASSWORD:
    raise RuntimeError(
        "登录凭证未配置。请在 data-analysis-tool/.env 中设置：\n"
        "  LOGIN_USERNAME=你的用户名\n"
        "  LOGIN_PASSWORD=你的密码\n"
        "  SESSION_SECRET_KEY=随机字符串（至少32字符）\n"
        "参考 .env.example 文件。"
    )


def verify_password(input_password):
    """常量时间密码比较（防时序攻击）。"""
    return hmac.compare_digest(
        hashlib.sha256(LOGIN_PASSWORD.encode("utf-8")).digest(),
        hashlib.sha256(input_password.encode("utf-8")).digest(),
    )


# ── Flask 应用初始化 ──

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB

# Session 配置
_secret = os.environ.get("SESSION_SECRET_KEY")
if not _secret:
    raise RuntimeError("SESSION_SECRET_KEY 未在 .env 中配置")
app.secret_key = _secret
app.config["SESSION_PERMANENT"] = True
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 8  # 8 小时
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Flask JSON 序列化支持 numpy/pandas 类型
_default_json = json.dumps


def _json_dumps(obj, **kwargs):
    def convert(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        if hasattr(pd, 'Timestamp') and isinstance(o, pd.Timestamp):
            return str(o)
        if hasattr(pd, 'NaT') and o is pd.NaT:
            return None
        return str(o)
    return _default_json(obj, default=convert, **kwargs)


app.json.dumps = _json_dumps
app.json_provider_class.dumps = staticmethod(_json_dumps)


# ── 注册路由（必须在 app 创建之后 import） ──

import routes  # noqa: E402  — 核心路由（index/upload/visitors/安全头）
import routes_analysis  # noqa: E402  — 分析路由（analyze/batch/correlation/history/R脚本）
import routes_data  # noqa: E402  — 数据路由（columns/data）
import routes_export  # noqa: E402  — 预处理与导出路由（preprocess/export）
import routes_db  # noqa: E402  — 数据库与LLM路由（db/interpret）

# ── 启动诊断 ──
import sys, os
_reg_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts', 'modules', 'regression.py')
with open(_reg_path, 'r', encoding='utf-8') as _f:
    _has = '_regression_version' in _f.read()
print(f'  [启动诊断] regression.py 包含新代码: {_has}', flush=True)

# ── 启动时恢复会话 ──

from services import restore_sessions, _cleanup_orphan_uploads

_restored = restore_sessions()
_cleanup_orphan_uploads()
if _restored:
    print(f"  [会话恢复] 已恢复 {_restored} 个会话")


# ── 主入口 ──

if __name__ == "__main__":
    import socket

    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))

    if debug and host != "127.0.0.1":
        print("安全警告：debug 模式仅允许在 127.0.0.1 使用，已自动切换")
        host = "127.0.0.1"

    local_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    print("=" * 50)
    print("  数据分析 Web 工具  v3.1")
    print(f"  本机访问 → http://127.0.0.1:{port}")
    print(f"  局域网访问 → http://{local_ip}:{port}")
    print("=" * 50)
    if debug:
        print("  !! 调试模式已开启 !!")

    app.run(host=host, port=port, debug=debug)
