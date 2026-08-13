"""多因子打分引擎 — 五大因子加权计算，输出排名"""
import logging
import numpy as np
from datetime import datetime

import data_fetcher as df
from scanner import SignalScanner

logger = logging.getLogger(__name__)
_scanner = SignalScanner()

# 默认因子权重（可由 learner 动态覆盖）
DEFAULT_WEIGHTS = {
    "momentum": 0.25,    # 动量
    "value": 0.20,       # 价值
    "quality": 0.15,     # 质量
    "sentiment": 0.20,   # 情绪
    "technical": 0.20,   # 技术
}


class FactorScorer:
    """多因子打分器。"""

    def __init__(self, weights=None):
        self.weights = weights or DEFAULT_WEIGHTS.copy()

    def score_stocks(self, stock_signals, quotes_map=None, top=10):
        """对信号扫描结果打分排名（批量获取基本面，避免 N+1）。"""
        # 批量获取基本面数据（一次全市场请求，1分钟内缓存）
        codes = list(stock_signals.keys())
        fin_batch = df.get_financial_data_batch(codes)
        results = []
        for code, signals in stock_signals.items():
            # 从 data_fetcher 缓存获取K线（已被 scanner 预热过）
            kline = df.get_daily_kline(code)
            fin = fin_batch.get(code, {})
            scores = {}
            scores["momentum"] = self._calc_momentum(kline)
            scores["value"] = self._calc_value_from_batch(fin)
            scores["quality"] = self._calc_quality_from_batch(fin)
            scores["sentiment"] = self._calc_sentiment(kline)
            scores["technical"] = self._calc_technical(code, kline, signals)

            total = sum(scores[k] * self.weights.get(k, 0) for k in scores)

            name = code
            price = 0
            change_pct = 0
            if quotes_map and code in quotes_map:
                q = quotes_map[code]
                name = q.get("name", code)
                price = q.get("price", 0)
                change_pct = q.get("change_pct", 0)

            results.append({
                "code": str(code),
                "name": str(name),
                "price": float(price),
                "change_pct": float(change_pct),
                "total_score": float(round(total, 1)),
                "factors": {str(k): float(round(v, 1)) for k, v in scores.items()},
                "signals": [str(s) for s in signals],
            })

        results.sort(key=lambda x: x["total_score"], reverse=True)
        return results[:top]

    # ── 因子计算（每个返回 0-100 分）──

    def _calc_momentum(self, kline):
        """动量因子：短期涨跌幅和价格位置。"""
        if kline.empty or len(kline) < 22:
            return 50
        close = kline["close"].values
        ret5 = (close[-1] / close[-6] - 1) if len(close) >= 6 else 0
        ret20 = (close[-1] / close[-21] - 1) if len(close) >= 21 else 0
        score = 50
        score += min(ret5 * 200, 25)   # 5日强势加分
        score += min(ret20 * 100, 15)  # 20日趋势加分
        # 价格相对20日位置
        high20 = np.max(close[-20:])
        low20 = np.min(close[-20:])
        if high20 > low20:
            position = (close[-1] - low20) / (high20 - low20)
            score += (position - 0.5) * 20
        return float(max(0, min(100, score)))

    def _calc_value_from_batch(self, fin):
        """价值因子：PE/PB 相对水平。"""
        pe = fin.get("pe", 0)
        pb = fin.get("pb", 0)
        if not pe and not pb:
            return 50
        score = 50
        # PE：适中区间10-30最佳，太高或太低扣分
        if pe > 0:
            if 10 <= pe <= 30:
                score += 20
            elif 30 < pe <= 60:
                score += 5
            elif pe > 100:
                score -= 15
            else:
                score += 10
        if pb > 0:
            if 1 <= pb <= 5:
                score += 15
            elif pb > 10:
                score -= 10
        return float(max(0, min(100, score)))

    def _calc_quality_from_batch(self, fin):
        """质量因子：简化版，基于市值规模。"""
        mv = fin.get("total_mv", 0)
        if not mv:
            return 50
        # 市值越大，质量分越高
        if mv > 1e12:   # 千亿以上
            return 85
        elif mv > 5e11:
            return 75
        elif mv > 1e11:
            return 65
        elif mv > 5e10:
            return 55
        return 45

    def _calc_sentiment(self, kline):
        """情绪因子：成交额变化。"""
        if kline.empty or len(kline) < 22:
            return 50
        volume = kline["volume"].values
        if len(volume) < 22:
            return 50
        avg_vol = np.mean(volume[-22:-1])
        if avg_vol == 0:
            return 50
        vol_ratio = volume[-1] / avg_vol
        score = 50
        if 1.2 <= vol_ratio <= 3:
            score += max(0, (vol_ratio - 1) * 15)
        elif vol_ratio > 3:
            score -= 10  # 异常放量可能有问题
        return float(max(0, min(100, score)))

    def _calc_technical(self, code, kline, signals):
        """技术因子：信号共振数量 + 技术指标强度。"""
        base = SignalScanner.calc_signal_strength(code, kline)
        bonus = min(len(signals), 5) * 8
        return min(base + bonus, 100)
