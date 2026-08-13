"""技术信号扫描引擎 — 6类技术信号检测，并发批量扫描（10线程）"""
import logging
import numpy as np
import pandas as pd
from datetime import datetime

import data_fetcher as df

logger = logging.getLogger(__name__)

# 信号定义：(信号名, 中文标签)
SIGNALS = [
    ("macd_golden", "MACD金叉"),
    ("ma_breakout", "均线突破"),
    ("rsi_oversold", "RSI超卖反弹"),
    ("boll_squeeze", "布林带收口"),
    ("volume_breakout", "放量突破"),
    ("kdj_golden", "KDJ低位金叉"),
    ("macd_divergence", "MACD底背离"),
    ("new_high_breakout", "突破新高"),
    ("volume_price_rise", "量价齐升"),
    ("bias_rebound", "乖离率超跌反弹"),
]


class SignalScanner:
    """技术信号扫描器，支持并发批量扫描。"""

    def __init__(self):
        pass  # 缓存由 data_fetcher 统一管理

    def scan_batch(self, codes, progress_callback=None):
        """并发批量扫描。先并发拉取所有K线，再本地计算信号。"""
        total = len(codes)
        if progress_callback:
            progress_callback(0, total)
        # 并发获取 K 线（16 线程）
        klines = df.fetch_klines_concurrent(codes, days=120, max_workers=16)
        if progress_callback:
            progress_callback(total // 2, total)
        # 本地计算信号
        results = {}
        for i, code in enumerate(codes):
            kline = klines.get(code)
            if kline is None or kline.empty or len(kline) < 60:
                continue
            signals = self._scan_kline(code, kline)
            if signals:
                results[code] = signals
            if progress_callback and i % 20 == 0:
                progress_callback(total // 2 + i // 2, total)
        if progress_callback:
            progress_callback(total, total)
        return results

    def _scan_kline(self, code, kline):
        """基于已获取的K线计算信号。返回信号列表。"""
        close = kline["close"].values
        high = kline["high"].values
        low = kline["low"].values
        volume = kline["volume"].values
        signals = []
        try:
            if self._check_macd_golden(close):
                signals.append("macd_golden")
        except Exception:
            pass
        try:
            if self._check_ma_breakout(close, volume):
                signals.append("ma_breakout")
        except Exception:
            pass
        try:
            if self._check_rsi_oversold(close):
                signals.append("rsi_oversold")
        except Exception:
            pass
        try:
            if self._check_boll_squeeze(close):
                signals.append("boll_squeeze")
        except Exception:
            pass
        try:
            if self._check_volume_breakout(close, volume):
                signals.append("volume_breakout")
        except Exception:
            pass
        try:
            if self._check_kdj_golden(high, low, close):
                signals.append("kdj_golden")
        except Exception:
            pass
        try:
            if self._check_macd_divergence(close):
                signals.append("macd_divergence")
        except Exception:
            pass
        try:
            if self._check_new_high_breakout(close):
                signals.append("new_high_breakout")
        except Exception:
            pass
        try:
            if self._check_volume_price_rise(close, volume):
                signals.append("volume_price_rise")
        except Exception:
            pass
        try:
            if self._check_bias_rebound(close):
                signals.append("bias_rebound")
        except Exception:
            pass
        return signals

    # ── 信号检测 ──

    def _check_macd_golden(self, close):
        """MACD 金叉：DIF 上穿 DEA。"""
        if len(close) < 35:
            return False
        ema12 = self._ema(close, 12)
        ema26 = self._ema(close, 26)
        dif = ema12 - ema26
        dea = self._ema(dif, 9)
        # 最近3天内有金叉
        for i in range(-3, 1):
            idx = i - 1
            if idx < -len(dif):
                continue
            if dif[i - 1] < dea[i - 1] and dif[i] > dea[i]:
                return True
        return False

    def _check_ma_breakout(self, close, volume):
        """均线突破：收盘价突破20日均线 且 成交量放大。"""
        if len(close) < 22:
            return False
        ma20 = np.mean(close[-21:-1])
        ma_vol = np.mean(volume[-21:-1]) if len(volume) >= 22 else np.mean(volume[-11:-1])
        # 今日收盘突破
        today_close = close[-1]
        today_vol = volume[-1]
        return today_close > ma20 and today_vol > ma_vol * 1.2

    def _check_rsi_oversold(self, close):
        """RSI(14) 从超卖区(<30)回升。"""
        if len(close) < 16:
            return False
        rsi = self._calc_rsi(close, 14)
        # 最近3天内从<30回升
        for i in range(-3, 1):
            idx = i
            if rsi[idx] > 30 and rsi[idx - 1] < 30:
                return True
        return False

    def _check_boll_squeeze(self, close):
        """布林带收口：带宽缩窄到近期低点，预示变盘。"""
        if len(close) < 40:
            return False
        ma20 = np.convolve(close, np.ones(20) / 20, mode="valid")
        std20 = np.array([np.std(close[i - 19:i + 1]) for i in range(19, len(close))])
        bandwidth = (std20 * 2) / ma20
        if len(bandwidth) < 20:
            return False
        # 当前带宽 < 过去20天最小值的1.3倍
        current = bandwidth[-1]
        hist_min = np.min(bandwidth[-20:])
        return current < hist_min * 1.3 and current < 0.15

    def _check_volume_breakout(self, close, volume):
        """放量突破：成交量>20日均量1.5倍 且 涨幅>3%。"""
        if len(close) < 22 or len(volume) < 22:
            return False
        avg_vol = np.mean(volume[-22:-1])
        today_change = (close[-1] - close[-2]) / close[-2]
        return volume[-1] > avg_vol * 1.5 and today_change > 0.03

    def _check_kdj_golden(self, high, low, close):
        """KDJ 低位金叉：K上穿D 且 < 30。"""
        if len(close) < 10:
            return False
        k, d, j = self._calc_kdj(high, low, close)
        # 最近3天内K上穿D且值<30
        for i in range(-2, 1):
            idx = i
            if k[idx] > d[idx] and k[idx - 1] < d[idx - 1] and k[idx] < 30:
                return True
        return False

    def _check_macd_divergence(self, close):
        """MACD底背离：股价创40日新低，但DIF未创新低（看涨）。"""
        if len(close) < 40:
            return False
        ema12 = self._ema(close, 12)
        ema26 = self._ema(close, 26)
        dif = ema12 - ema26
        cur_low = close[-1]
        hist_low = np.min(close[-40:-1])
        if cur_low >= hist_low:
            return False
        # 股价创新低，但 DIF 当前值高于前40天 DIF 低点
        prev_dif_low = np.min(dif[-40:-1])
        return dif[-1] > prev_dif_low

    def _check_new_high_breakout(self, close):
        """突破新高：收盘价突破60日最高价。"""
        if len(close) < 61:
            return False
        hist_high = np.max(close[-61:-1])
        return close[-1] > hist_high

    def _check_volume_price_rise(self, close, volume):
        """量价齐升：连续3日收盘价上涨且成交量递增。"""
        if len(close) < 4 or len(volume) < 4:
            return False
        c = close[-4:]
        v = volume[-4:]
        price_rising = c[1] > c[0] and c[2] > c[1] and c[3] > c[2]
        vol_rising = v[1] > v[0] and v[2] > v[1] and v[3] > v[2]
        return price_rising and vol_rising

    def _check_bias_rebound(self, close):
        """乖离率超跌反弹：BIAS(20)近期曾低于-8%后回升。"""
        if len(close) < 22:
            return False
        ma20 = np.mean(close[-21:])
        if ma20 == 0:
            return False
        cur_bias = (close[-1] - ma20) / ma20 * 100
        if cur_bias >= 0:
            return False
        # 最近3天内曾深度超跌（<-8%），当前已回升
        for i in range(-3, 0):
            ma = np.mean(close[i - 21:i])
            if ma == 0:
                continue
            bias = (close[i] - ma) / ma * 100
            if bias < -8 and cur_bias > bias:
                return True
        return False

    # ── 技术指标计算 ──

    @staticmethod
    def _ema(data, period):
        alpha = 2 / (period + 1)
        result = np.zeros_like(data)
        result[0] = data[0]
        for i in range(1, len(data)):
            result[i] = alpha * data[i] + (1 - alpha) * result[i - 1]
        return result

    @staticmethod
    def _calc_rsi(prices, period=14):
        deltas = np.diff(prices)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        avg_gain = np.convolve(gains, np.ones(period) / period, mode="full")[:len(gains)]
        avg_loss = np.convolve(losses, np.ones(period) / period, mode="full")[:len(gains)]
        # 用 SMA 方式
        result = np.zeros(len(prices))
        result[:period] = 50
        for i in range(period, len(prices)):
            avg_gain[i] = (avg_gain[i - 1] * (period - 1) + gains[i - 1]) / period
            avg_loss[i] = (avg_loss[i - 1] * (period - 1) + losses[i - 1]) / period
            if avg_loss[i] == 0:
                result[i] = 100
            else:
                rs = avg_gain[i] / avg_loss[i]
                result[i] = 100 - (100 / (1 + rs))
        return result

    @staticmethod
    def _calc_kdj(high, low, close, n=9):
        """计算 KDJ 指标。返回 (k, d, j)。"""
        k = np.zeros(len(close))
        d = np.zeros(len(close))
        j = np.zeros(len(close))
        for i in range(n - 1, len(close)):
            hh = np.max(high[i - n + 1:i + 1])
            ll = np.min(low[i - n + 1:i + 1])
            rsv = (close[i] - ll) / (hh - ll) * 100 if hh != ll else 50
            if i == n - 1:
                k[i] = 50
                d[i] = 50
            else:
                k[i] = 2 / 3 * k[i - 1] + 1 / 3 * rsv
                d[i] = 2 / 3 * d[i - 1] + 1 / 3 * k[i]
            j[i] = 3 * k[i] - 2 * d[i]
        return k[-10:], d[-10:], j[-10:]

    @staticmethod
    def calc_signal_strength(code, kline):
        """计算信号共振强度（0-100）。越接近100表示信号越明确。"""
        # 用于 scorer 的技术因子，基于技术指标位置打分
        if kline.empty or len(kline) < 30:
            return 0
        close = kline["close"].values
        score = 0
        try:
            rsi = SignalScanner._calc_rsi(close, 14)
            rsi_val = rsi[-1]
            if 30 <= rsi_val <= 70:
                score += 30
            elif 20 <= rsi_val < 30:
                score += 20
        except Exception:
            pass
        try:
            ma20 = np.mean(close[-20:])
            if close[-1] > ma20:
                score += 25
        except Exception:
            pass
        try:
            std20 = np.std(close[-20:])
            ma_close = np.mean(close[-20:])
            if ma_close > 0:
                cv = std20 / ma_close
                if 0.02 < cv < 0.08:
                    score += 20
        except Exception:
            pass
        try:
            vol = kline["volume"].values
            avg_vol = np.mean(vol[-20:])
            if avg_vol > 0 and vol[-1] > avg_vol:
                score += 15
        except Exception:
            pass
        return min(score, 100)
