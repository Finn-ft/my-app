"""数据适配层 — 腾讯/新浪数据源（东方财富被封时的备选方案）
所有函数内置重试 + 磁盘缓存，失败返回空值不崩溃。
"""
import logging, time, os, json
from datetime import datetime, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import akshare as ak

logger = logging.getLogger(__name__)

# ── 缓存层 ──

CACHE_DIR = Path(__file__).parent.parent / "models" / "kline_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
_constituent_cache = {}
_constituent_cache_file = Path(__file__).parent.parent / "models" / "constituents.json"
_name_cache = {}  # 股票代码→名称映射（从成分股数据获取）
_spot_df_cache = None
_spot_cache_time = 0
_index_cache = None
_index_cache_time = 0
_kline_cache = {}


# ── 重试机制 ──

def _retry(func, *args, max_retries=2, **kwargs):
    """带重试的 API 调用包装。连接错误时等待后重试。"""
    import time as _time
    last_err = None
    for attempt in range(max_retries):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            last_err = e
            msg = str(e)[:80]
            if any(k in msg for k in ["RemoteDisconnected", "Connection", "timeout", "Read timed"]):
                if attempt < max_retries - 1:
                    _time.sleep((attempt + 1) * 2)
                    continue
            break
    raise last_err


# ── 代码格式转换 ──

def _to_tx_code(code):
    """将6位代码转为腾讯格式（sh600000 / sz000001）。"""
    code = str(code).zfill(6)
    if code.startswith(("60", "68")):
        return "sh" + code
    return "sz" + code


# ── 成分股 ──

def get_index_constituents(pool="hs300"):
    """获取成分股列表（新浪源，当天缓存磁盘）。"""
    today = datetime.now().strftime("%Y%m%d")
    cache_key = f"{pool}_{today}"
    _load_constituent_cache()
    if cache_key in _constituent_cache:
        return _constituent_cache[cache_key]

    idx_map = {"hs300": "000300", "zz500": "000905"}
    symbol = idx_map.get(pool)
    codes = []
    try:
        if symbol:
            df = _retry(ak.index_stock_cons_sina, symbol=symbol)
            codes = df["code"].astype(str).str.zfill(6).tolist()
            # 顺便缓存股票名称
            for _, row in df.iterrows():
                c = str(row["code"]).zfill(6)
                n = str(row.get("name", "") or "")
                if n and c not in _name_cache:
                    _name_cache[c] = n
        elif pool == "all":
            for s in ["000300", "000905"]:
                try:
                    df = _retry(ak.index_stock_cons_sina, symbol=s)
                    codes += df["code"].astype(str).str.zfill(6).tolist()
                    for _, row in df.iterrows():
                        c = str(row["code"]).zfill(6)
                        n = str(row.get("name", "") or "")
                        if n and c not in _name_cache:
                            _name_cache[c] = n
                except Exception:
                    pass
            codes = list(set(codes))
    except Exception as e:
        logger.warning("获取成分股失败(%s): %s", pool, str(e)[:80])
        # 用旧缓存
        if cache_key in _constituent_cache:
            codes = _constituent_cache[cache_key]
        elif _constituent_cache:
            latest = sorted(_constituent_cache.keys())[-1]
            codes = _constituent_cache[latest]

    if codes:
        _constituent_cache[cache_key] = codes
        _save_constituent_cache()
    logger.info("成分股 %s: %d 只", pool, len(codes))
    return codes


def _load_constituent_cache():
    global _constituent_cache
    if _constituent_cache:
        return True
    try:
        if _constituent_cache_file.exists():
            with open(_constituent_cache_file, encoding="utf-8") as f:
                _constituent_cache = json.load(f)
            today = datetime.now().strftime("%Y%m%d")
            _constituent_cache = {k: v for k, v in _constituent_cache.items() if today in k}
            return True
    except Exception:
        pass
    return False


def _save_constituent_cache():
    try:
        with open(_constituent_cache_file, "w", encoding="utf-8") as f:
            json.dump(_constituent_cache, f)
    except Exception:
        pass


# ── 预筛选 ──

def prefilter_candidates(codes, max_candidates=120):
    """用腾讯行情预筛选活跃股。连接失败时直接返回前N只。"""
    spot = _get_spot_cached()
    if spot is None or len(spot) < 100:
        return codes[:max_candidates]
    try:
        target = set(str(c).zfill(6) for c in codes)
        # 向量化：先过滤目标子集，再用布尔索引筛选活跃股（避免遍历全市场）
        codes_series = spot["code"].astype(str).str[-6:]
        sub = spot[codes_series.isin(target)].copy()
        sub["zdf_num"] = pd.to_numeric(sub["zdf"], errors="coerce").abs()
        sub["pe_num"] = pd.to_numeric(sub["pe_ttm"], errors="coerce")
        active = sub[(sub["zdf_num"] >= 0.5) & (sub["pe_num"] > 0) & (sub["pe_num"] < 500)]
        active = active.sort_values("zdf_num", ascending=False).head(max_candidates)
        filtered = active["code"].astype(str).str[-6:].tolist()
        logger.info("预筛选: %d → %d 只活跃股", len(codes), len(filtered))
        return filtered if filtered else codes[:max_candidates]
    except Exception as e:
        logger.warning("预筛选失败: %s", str(e)[:80])
        return codes[:max_candidates]


# ── 行情数据 ──

def _get_spot_cached():
    """获取腾讯全市场行情（带缓存，交易时段30秒有效）。"""
    global _spot_df_cache, _spot_cache_time
    now = time.time()
    # 全市场行情拉取本身需数秒，TTL 若过短会导致缓存永远无法命中
    _ttl = 30 if _is_trading_time() else 120
    if _spot_df_cache is not None and now - _spot_cache_time < _ttl:
        return _spot_df_cache
    try:
        _spot_df_cache = _retry(ak.stock_zh_a_spot_tx)
        _spot_cache_time = now
        return _spot_df_cache
    except Exception as e:
        logger.warning("行情数据获取失败: %s", str(e)[:80])
        return _spot_df_cache  # 返回旧缓存


def get_realtime_quotes(codes):
    """获取实时行情。失败时用成分股名称缓存兜底。"""
    codes = [str(c).zfill(6) for c in codes]
    target = set(codes)

    # 确保名称缓存已加载（从成分股数据）
    if not _name_cache:
        try:
            for pool in ["hs300", "zz500"]:
                get_index_constituents(pool)
        except Exception:
            pass

    spot = _get_spot_cached()
    quotes = []
    if spot is not None and not spot.empty:
        try:
            import pandas as _pd
            # 向量化：先按代码列过滤出目标子集，再遍历（避免遍历全市场数千行）
            codes_series = spot["code"].astype(str).str[-6:]
            sub = spot[codes_series.isin(target)]
            for _, row in sub.iterrows():
                c = str(row["code"])[-6:]
                raw_name = row.get("name", "")
                name = str(raw_name) if _pd.notna(raw_name) and raw_name else _name_cache.get(c, "")
                quotes.append({
                    "code": c,
                    "name": name if name else c,
                    "price": float(row.get("zxj", 0) or 0),
                    "change_pct": float(row.get("zdf", 0) or 0),
                    "volume": float(row.get("volume", 0) or 0),
                    "turnover": float(row.get("turnover", 0) or 0),
                    "pe": float(row.get("pe_ttm", 0) or 0),
                })
                target.discard(c)
        except Exception as e:
            logger.warning("行情筛选失败: %s", str(e)[:80])

    # 未匹配的用名称缓存兜底
    for c in target:
        name = _name_cache.get(c, c)
        quotes.append({"code": c, "name": name, "price": 0, "change_pct": 0, "volume": 0, "turnover": 0, "pe": 0})
    return quotes


def get_financial_data_batch(codes=None):
    """批量获取基本面数据（从腾讯行情缓存）。"""
    spot = _get_spot_cached()
    if spot is None:
        return {}
    try:
        if codes is None:
            return spot
        target = set(str(c).zfill(6) for c in codes)
        result = {}
        # 向量化：只遍历匹配的目标子集，并补充换手率/资金流等字段
        codes_series = spot["code"].astype(str).str[-6:]
        sub = spot[codes_series.isin(target)]
        for _, row in sub.iterrows():
            c = str(row["code"])[-6:]
            result[c] = {
                "pe": float(row.get("pe_ttm", 0) or 0),
                "pb": float(row.get("pn", 0) or 0),  # pn 字段即市净率
                "total_mv": float(row.get("zsz", 0) or 0),
                "float_mv": float(row.get("ltsz", 0) or 0),
                "turnover_rate": float(row.get("hsl", 0) or 0),
                "fund_flow": float(row.get("zljlr", 0) or 0),
                "volume_ratio": float(row.get("lb", 0) or 0),
            }
        return result
    except Exception as e:
        logger.warning("基本面筛选失败: %s", str(e)[:80])
        return {}


def get_financial_data(code):
    """获取单只股票基本面。"""
    batch = get_financial_data_batch([code])
    return batch.get(str(code).zfill(6), {})


# ── K线数据 ──

def get_daily_kline(code, days=120):
    """获取个股日K线（腾讯源，带内存+磁盘缓存）。"""
    code = str(code).zfill(6)
    cache_key = f"{code}_{days}"
    if cache_key in _kline_cache:
        return _kline_cache[cache_key].copy()

    cache_file = CACHE_DIR / f"{code}_{days}.parquet"
    if cache_file.exists():
        try:
            # 交易时段盘中今日bar会持续更新，用短TTL；非交易时段当天有效
            mtime = datetime.fromtimestamp(os.path.getmtime(cache_file))
            age = (datetime.now() - mtime).total_seconds()
            ttl = 1800 if _is_trading_time() else 86400
            if age < ttl:
                df = pd.read_parquet(cache_file)
                _kline_cache[cache_key] = df
                return df.copy()
        except Exception:
            pass

    try:
        tx_code = _to_tx_code(code)
        end = datetime.now().strftime("%Y-%m-%d")
        start = (datetime.now() - timedelta(days=days + 30)).strftime("%Y-%m-%d")
        df = _retry(ak.stock_zh_a_hist_tx, symbol=tx_code, start_date=start, end_date=end, adjust="")
        if df.empty:
            return df
        # 腾讯列名已是英文: date/open/close/high/low/volume
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").tail(days)
        for c in ["open", "high", "low", "close", "volume"]:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce")
        _kline_cache[cache_key] = df
        try:
            df.to_parquet(cache_file)
        except Exception:
            pass
        return df.copy()
    except Exception as e:
        logger.warning("K线获取失败 %s: %s", code, str(e)[:80])
        return pd.DataFrame()


def fetch_klines_concurrent(codes, days=120, max_workers=12):
    """并发获取K线。返回 {code: DataFrame}。"""
    results = {}
    codes = [str(c).zfill(6) for c in codes]
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(get_daily_kline, c, days): c for c in codes}
        for future in as_completed(futures):
            code = futures[future]
            try:
                df = future.result()
                if not df.empty:
                    results[code] = df
            except Exception:
                pass
    return results


# ── 指数数据 ──

def get_index_realtime():
    """获取三大指数实时行情（腾讯接口，交易时段3秒缓存，非交易时段5分钟缓存）。"""
    global _index_cache, _index_cache_time
    now = time.time()
    # 交易时段 3 秒缓存（避免前端自动刷新频繁实时请求），非交易时段 5 分钟缓存
    ttl = 3 if _is_trading_time() else 300
    if _index_cache is not None and now - _index_cache_time < ttl:
        return _index_cache
    try:
        import requests as _requests
        url = "http://qt.gtimg.cn/q=sh000001,sz399001,sz399006,sh000688,bj899050"
        resp = _requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
        resp.encoding = "gbk"
        name_map = {"sh000001": "上证", "sz399001": "深证", "sz399006": "创业板",
                    "sh000688": "科创50", "bj899050": "北证50"}
        result = []
        for line in resp.text.strip().split("\n"):
            if not line.strip() or "=" not in line:
                continue
            try:
                var_name = line.split("=")[0].strip()
                code = var_name.replace("v_", "")
                name = name_map.get(code)
                if not name:
                    continue
                data = line.split('"')[1].split("~")
                price = float(data[3])      # 当前价
                chg = float(data[32])        # 涨跌幅%
                if price > 0:
                    result.append({"name": name, "price": price, "change_pct": round(chg, 2), "volume": 0})
            except (IndexError, ValueError):
                pass
        if result:
            _index_cache = result
            _index_cache_time = now
        return result
    except Exception as e:
        logger.warning("腾讯指数数据失败: %s", str(e)[:80])
        if not _index_cache:
            try:
                return _get_index_from_sina()
            except Exception:
                pass
        return _index_cache or []


def _get_index_from_daily_kline():
    """回退方案：用日K线最后一行作为指数数据。"""
    idx_map = {"sh000001": "上证", "sz399001": "深证", "sz399006": "创业板"}
    result = []
    for tx_code, name in idx_map.items():
        try:
            df = _retry(ak.stock_zh_index_daily_tx, symbol=tx_code)
            if not df.empty and "close" in df.columns:
                row = df.iloc[-1]
                prev = df.iloc[-2] if len(df) > 1 else row
                chg = (float(row["close"]) - float(prev["close"])) / float(prev["close"]) * 100 if float(prev["close"]) > 0 else 0
                result.append({"name": name, "price": float(row["close"]), "change_pct": round(chg, 2), "volume": 0})
        except Exception:
            pass
    return result


def get_sector_heatmap():
    """用腾讯全市场行情Top涨幅股展示——替代东方财富板块热力图。"""
    spot = _get_spot_cached()
    if spot is None or len(spot) < 100:
        return []
    try:
        df = spot.copy()
        df["zdf_num"] = pd.to_numeric(df["zdf"], errors="coerce")
        df = df[df["zdf_num"].notna() & (df["zdf_num"] > 0)]
        df = df.sort_values("zdf_num", ascending=False).head(15)
        return [{"name": str(row.get("name", "")), "change_pct": float(row["zdf_num"])}
                for _, row in df.iterrows() if str(row.get("name", ""))]
    except Exception as e:
        logger.warning("涨幅榜获取失败: %s", str(e)[:80])
        return []


def is_trading_day(check_date=None):
    if check_date is None:
        check_date = datetime.now()
    wd = check_date.weekday() if isinstance(check_date, datetime) else datetime.strptime(str(check_date)[:8], "%Y%m%d").weekday()
    return wd < 5


def _is_trading_time():
    """判断当前是否在 A 股交易时段内（9:25-11:35, 12:55-15:05）。"""
    if not is_trading_day():
        return False
    now = datetime.now()
    t = now.hour * 60 + now.minute
    return (9 * 60 + 25 <= t <= 11 * 60 + 35) or (12 * 60 + 55 <= t <= 15 * 60 + 5)


# ── 启动时预热 ──

def get_hot_concepts():
    """获取热门概念板块（东方财富概念板块）。"""
    try:
        df = _retry(ak.stock_board_concept_name_em)
        if df is None or df.empty:
            return []
        concepts = []
        for _, row in df.iterrows():
            name = str(row.get("板块名称", ""))
            chg = float(row.get("涨跌幅", 0) or 0)
            if name and abs(chg) > 0.1:
                concepts.append({"name": name, "change_pct": round(chg, 2),
                                "lead": "", "lead_chg": 0})
        concepts.sort(key=lambda x: abs(x["change_pct"]), reverse=True)
        return concepts[:15]
    except Exception as e:
        logger.warning("概念板块获取失败: %s", str(e)[:80])
        return []


def get_market_turnover():
    """获取全市场成交额统计。"""
    spot = _get_spot_cached()
    if spot is None or len(spot) < 100:
        return {"total_amount": 0, "total_volume": 0}
    try:
        import pandas as pd
        # 腾讯行情: turnover=成交额(元), volume=成交量(股)
        amount = pd.to_numeric(spot["turnover"], errors="coerce").sum() / 1e8
        volume = pd.to_numeric(spot["volume"], errors="coerce").sum() / 1e8
        return {"total_amount": round(float(amount), 0), "total_volume": round(float(volume), 0)}
    except Exception:
        return {"total_amount": 0, "total_volume": 0}


def warmup():
    """后台预热：加载指数、成分股和全市场行情数据。"""
    import threading
    def _warm():
        try:
            logger.info("预热开始...")
            get_index_realtime()
            get_index_constituents("hs300")
            _get_spot_cached()  # 预加载全市场行情，避免首次 overview/scan 慢
            get_hot_concepts()  # 预加载概念板块（东财接口较慢，放最后）
            logger.info("预热完成")
        except Exception:
            pass
    t = threading.Thread(target=_warm, daemon=True)
    t.start()
