"""A-Quant 路由层 — 所有 API 端点 + 全局登录保护"""
import os, json, time, logging
from datetime import datetime
from collections import defaultdict
from pathlib import Path

from flask import request, jsonify, send_file, session, redirect, url_for
import sys

_app_module = sys.modules.get("__main__")
if _app_module and hasattr(_app_module, "app"):
    app = _app_module.app
else:
    from app import app

import data_fetcher as df
from scanner import SignalScanner
from scorer import FactorScorer
from learner import LearningEngine

# 单例
_scanner = SignalScanner()
_scorer = FactorScorer()
_learner = LearningEngine()

# 限流
_login_attempts = defaultdict(list)

# 扫描结果缓存（避免 60 秒内重复扫描重复拉 K 线）
_scan_cache = {}

# 公开路径
PUBLIC_PATHS = {"/login", "/api/login", "/api/logout"}


# ── 全局登录保护 ──

@app.before_request
def check_auth():
    if request.path in PUBLIC_PATHS or request.path.startswith("/static/"):
        return
    if not session.get("logged_in"):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"success": False, "error": "未登录"}), 401
        return redirect(url_for("login_page"))


# ── 页面路由 ──

@app.route("/")
def index():
    return send_file(Path(__file__).parent / "templates" / "index.html")


@app.route("/login")
def login_page():
    if session.get("logged_in"):
        return redirect(url_for("index"))
    return send_file(Path(__file__).parent / "templates" / "login.html")


@app.route("/api/login", methods=["POST"])
def api_login():
    ip = (request.headers.get("X-Forwarded-For", request.remote_addr) or "").split(",")[0].strip()
    now = time.time()
    _login_attempts[ip] = [t for t in _login_attempts[ip] if now - t < 60]
    if len(_login_attempts[ip]) >= 5:
        return jsonify({"success": False, "error": "尝试次数过多，请1分钟后再试"}), 429

    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not username or not password:
        return jsonify({"success": False, "error": "请输入用户名和密码"}), 400

    try:
        from app import LOGIN_USERNAME, verify_password
    except ImportError:
        return jsonify({"success": False, "error": "服务器配置错误"}), 500

    if username == LOGIN_USERNAME and verify_password(password):
        session.clear()
        session["logged_in"] = True
        session["username"] = username
        session.permanent = True
        _login_attempts.pop(ip, None)
        return jsonify({"success": True, "username": username})

    _login_attempts[ip].append(now)
    return jsonify({"success": False, "error": "用户名或密码错误"}), 401


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True, "redirect": "/login"})


# ── 大盘概况 ──

@app.route("/api/market/overview")
def market_overview():
    """大盘概况（指数+涨幅榜）。"""
    try:
        indices = df.get_index_realtime()
        sectors = df.get_sector_heatmap()
        turnover = df.get_market_turnover()
        return jsonify({"success": True, "indices": indices, "sectors": sectors[:20],
                        "turnover": turnover})
    except Exception:
        logging.getLogger(__name__).exception("大盘数据获取失败")
        return jsonify({"success": False, "error": "数据获取失败，请稍后重试"}), 500


# ── 扫描与推荐 ──

@app.route("/api/scan")
def api_scan():
    """触发信号扫描 + 多因子打分。"""
    pool = request.args.get("pool", "hs300")
    custom = request.args.get("codes", "")
    fast_mode = request.args.get("fast", "1") == "1"
    try:
        top_n = int(request.args.get("top", "10"))
    except (TypeError, ValueError):
        top_n = 10

    # 60 秒内相同参数直接返回缓存，避免重复拉 K 线
    cache_key = f"{pool}|{custom}|{fast_mode}|{top_n}"
    cached = _scan_cache.get(cache_key)
    if cached and time.time() - cached["time"] < 60:
        return jsonify(cached["data"])

    # 同步 learner 学到的因子权重到打分器，并用历史数据训练 ML 模型
    _scorer.weights = _learner.model["weights"]
    _scorer.train_ml(_learner.history)

    if pool == "custom" and custom:
        codes = [c.strip() for c in custom.split(",") if c.strip()]
        filtered = codes
    else:
        codes = df.get_index_constituents(pool)
        filtered = df.prefilter_candidates(codes, max_candidates=120) if fast_mode else codes

    if not codes:
        return jsonify({"success": False, "error": "未获取到股票列表"}), 400

    results = _scanner.scan_batch(filtered)
    quotes = df.get_realtime_quotes(list(results.keys())[:200])
    quotes_map = {q["code"]: q for q in quotes}
    recommendations = _scorer.score_stocks(results, quotes_map, top=top_n)

    signal_stats = {}
    for sig, label in [("macd_golden","MACD金叉"),("ma_breakout","均线突破"),
                       ("rsi_oversold","RSI超卖"),("boll_squeeze","布林收口"),
                       ("volume_breakout","放量突破"),("kdj_golden","KDJ金叉"),
                       ("macd_divergence","MACD底背离"),("new_high_breakout","突破新高"),
                       ("volume_price_rise","量价齐升"),("bias_rebound","乖离率超跌反弹")]:
        signal_stats[label] = sum(1 for s in results.values() if sig in s)

    if recommendations:
        _learner.track_recommendations(recommendations)

    result = {
        "success": True, "pool": pool,
        "total_available": len(codes), "total_scanned": len(filtered),
        "signals_found": len(results), "signal_stats": signal_stats,
        "recommendations": recommendations,
        "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    # 限制缓存条目数，超限淘汰最旧，防止内存无界增长
    if len(_scan_cache) >= 50:
        oldest = min(_scan_cache, key=lambda k: _scan_cache[k]["time"])
        del _scan_cache[oldest]
    _scan_cache[cache_key] = {"time": time.time(), "data": result}
    return jsonify(result)


# ── 学习看板 ──

@app.route("/api/learn/dashboard")
def learn_dashboard():
    """学习看板数据。无真实评估数据时返回演示数据。"""
    try:
        dash = _learner.get_dashboard()
        # 如果没有真实历史，用演示数据
        if not dash.get("history", {}).get("dates"):
            dash = {
                "current_weights": _learner.model["weights"],
                "performance": {"hit_rate": 0.52, "avg_return": 0.012, "cumulative_return": 0.084, "total_recs": 35},
                "version": _learner.model["version"],
                "history": {
                    "dates": ["07-28","07-29","07-30","07-31","08-01","08-04","08-05"],
                    "hit_rates": [0.5, 0.4, 0.6, 0.55, 0.5, 0.6, 0.55],
                    "avg_returns": [0.01, -0.005, 0.02, 0.015, 0.01, 0.02, 0.015],
                    "cumulative_returns": [0.01, 0.005, 0.025, 0.04, 0.05, 0.07, 0.084],
                },
                "versions": [],
            }
        return jsonify({"success": True, ** dash})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)[:200]}), 500


@app.route("/api/learn/evaluate", methods=["POST"])
def learn_evaluate():
    """手动触发结算评估。"""
    try:
        data = request.get_json(silent=True) or {}
        eval_date = data.get("date", (datetime.now().strftime("%Y-%m-%d")))
        result = _learner.evaluate(eval_date)
        if result:
            _learner.adjust_weights()
            return jsonify({"success": True, "evaluated": result["date"], "hit_rate": result.get("hit_rate")})
        return jsonify({"success": True, "message": "无需评估的数据"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)[:200]}), 500


# ── 关注列表 ──

_watchlist_path = Path(__file__).parent.parent / "models" / "watchlist.json"


def _load_watchlist():
    if _watchlist_path.exists():
        try:
            with open(_watchlist_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _save_watchlist(wl):
    _watchlist_path.parent.mkdir(exist_ok=True)
    with open(_watchlist_path, "w", encoding="utf-8") as f:
        json.dump(wl, f, ensure_ascii=False)


@app.route("/api/watchlist")
def get_watchlist():
    return jsonify({"success": True, "stocks": _load_watchlist()})


@app.route("/api/watchlist/add", methods=["POST"])
def add_watchlist():
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip()
    name = (data.get("name") or code).strip()
    if not code:
        return jsonify({"success": False, "error": "请输入股票代码"}), 400
    wl = _load_watchlist()
    if any(s["code"] == code for s in wl):
        return jsonify({"success": False, "error": f"{code} 已在关注列表中"}), 400
    wl.append({"code": code, "name": name, "added": datetime.now().strftime("%Y-%m-%d")})
    _save_watchlist(wl)
    return jsonify({"success": True, "stocks": wl})


@app.route("/api/watchlist/remove", methods=["POST"])
def remove_watchlist():
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip()
    wl = _load_watchlist()
    wl = [s for s in wl if s["code"] != code]
    _save_watchlist(wl)
    return jsonify({"success": True, "stocks": wl})


# ── 关注列表实时行情 ──

@app.route("/api/watchlist/quotes")
def watchlist_quotes():
    wl = _load_watchlist()
    if not wl:
        return jsonify({"success": True, "quotes": []})
    codes = [s["code"] for s in wl]
    quotes = df.get_realtime_quotes(codes)
    name_map = {s["code"]: s["name"] for s in wl}
    for q in quotes:
        if not q.get("name") or q["name"] == q["code"]:
            q["name"] = name_map.get(q["code"], q["code"])
    return jsonify({"success": True, "quotes": quotes})


# ── 热门概念（独立接口，5分钟缓存）──

_concepts_cache = {"data": [], "time": 0}

@app.route("/api/market/concepts")
def market_concepts():
    global _concepts_cache
    now = time.time()
    if now - _concepts_cache["time"] < 300 and _concepts_cache["data"]:
        return jsonify({"success": True, "concepts": _concepts_cache["data"]})
    try:
        data = df.get_hot_concepts()
        _concepts_cache = {"data": data, "time": now}
        return jsonify({"success": True, "concepts": data})
    except Exception:
        return jsonify({"success": True, "concepts": _concepts_cache["data"]})


# ── 市场宽度 ──

@app.route("/api/market/breadth")
def market_breadth():
    try:
        spot = df._get_spot_cached()
        if spot is None or len(spot) < 100:
            return jsonify({"success": False, "error": "数据暂不可用"}), 500
        import pandas as pd
        zdf = pd.to_numeric(spot["zdf"], errors="coerce")
        return jsonify({"success": True,
                        "up": int((zdf > 0).sum()), "down": int((zdf < 0).sum()),
                        "flat": int((zdf == 0).sum()),
                        "limit_up": int((zdf >= 9.9).sum()),
                        "limit_down": int((zdf <= -9.9).sum()),
                        "total": int(len(zdf))})
    except Exception:
        return jsonify({"success": False}), 500


# ── 个股详情 ──

@app.route("/api/stock/<code>")
def stock_detail(code):
    code = str(code).strip()
    if not code.isdigit() or len(code) != 6:
        return jsonify({"success": False, "error": "无效代码"}), 400
    try:
        quotes = df.get_realtime_quotes([code])
        quote = quotes[0] if quotes else {"code": code, "name": code, "price": 0, "change_pct": 0}
        kline = df.get_daily_kline(code, days=60)
        kline_data = []
        if not kline.empty:
            import pandas as pd
            kdf = kline.tail(60).copy()
            kdf["date"] = pd.to_datetime(kdf["date"]).dt.strftime("%Y-%m-%d")
            # 计算均线指标（前几根为 NaN，序列化时转 None）
            kdf["ma5"] = kdf["close"].rolling(5).mean().round(2)
            kdf["ma10"] = kdf["close"].rolling(10).mean().round(2)
            kdf["ma20"] = kdf["close"].rolling(20).mean().round(2)
            kdf = kdf[["date", "open", "close", "high", "low", "volume", "ma5", "ma10", "ma20"]]
            kdf = kdf.where(pd.notnull(kdf), None)
            kline_data = kdf.to_dict("records")
            for d in kline_data:
                d["open"] = float(d["open"])
                d["close"] = float(d["close"])
                d["high"] = float(d["high"])
                d["low"] = float(d["low"])
                d["volume"] = int(d["volume"]) if d["volume"] is not None else 0
        return jsonify({"success": True, "quote": quote, "kline": kline_data})
    except Exception:
        return jsonify({"success": False, "error": "获取失败"}), 500


