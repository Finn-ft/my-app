"""多因子打分引擎 — 八大因子加权计算 + 机器学习增强，输出排名"""
import logging
import numpy as np
from datetime import datetime

from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor

import data_fetcher as df
from scanner import SignalScanner, SIGNALS

logger = logging.getLogger(__name__)
_scanner = SignalScanner()

# ML 模型特征：10 类技术信号
ML_FEATURES = [sig for sig, _ in SIGNALS]

# 信号权重：强信号（反转/趋势确认）加分更多，用于技术因子加权
SIGNAL_WEIGHTS = {
    "macd_golden": 8,        # MACD金叉
    "ma_breakout": 6,        # 均线突破
    "rsi_oversold": 5,       # RSI超卖反弹
    "boll_squeeze": 3,       # 布林收口（仅变盘预警）
    "volume_breakout": 8,    # 放量突破
    "kdj_golden": 5,         # KDJ低位金叉
    "macd_divergence": 12,   # MACD底背离（强反转）
    "new_high_breakout": 12, # 突破新高（强趋势确认）
    "volume_price_rise": 8,  # 量价齐升
    "bias_rebound": 6,       # 乖离率超跌反弹
}

# 默认因子权重（可由 learner 动态覆盖）
DEFAULT_WEIGHTS = {
    "momentum": 0.18,     # 动量
    "value": 0.14,        # 价值
    "quality": 0.10,      # 质量
    "sentiment": 0.12,    # 情绪
    "technical": 0.16,    # 技术
    "volatility": 0.10,   # 波动率
    "fund_flow": 0.12,    # 资金流
    "turnover": 0.08,     # 换手率
}


class FactorScorer:
    """多因子打分器。"""

    def __init__(self, weights=None):
        self.weights = weights or DEFAULT_WEIGHTS.copy()
        self._ml_model = None
        self._ml_weight = 0.0  # ML 分数融合权重（随训练样本量动态调整）
        self._ml_train_len = -1
        self._predictor = None  # 自监督回归预测器（预测未来收益期望）
        self._pred_weight = 0.0

    def train_ml(self, history):
        """从历史推荐记录训练 ML 模型（信号组合 → 命中概率）。"""
        X, y = [], []
        for rec in history:
            if not rec.get("evaluated"):
                continue
            for stock in rec.get("stocks", []):
                hit = stock.get("hit")
                if hit is None:
                    continue
                signals = stock.get("signals", []) or []
                X.append([1 if s in signals else 0 for s in ML_FEATURES])
                y.append(1 if hit in (True, "True", "true", 1) else 0)
        # 各类别最少样本校验，避免小样本/失衡导致过拟合
        pos = sum(y)
        neg = len(y) - pos
        if len(X) < 10 or pos < 3 or neg < 3:
            self._ml_model = None
            self._ml_weight = 0.0
            self._ml_train_len = 0
            return False
        # 样本量未变且已有模型，跳过重复训练（样本量才是真实缓存键）
        if self._ml_model is not None and len(X) == self._ml_train_len:
            return True
        model = GradientBoostingClassifier(n_estimators=100, max_depth=2,
                                           class_weight="balanced", random_state=42)
        model.fit(X, y)
        self._ml_model = model
        # 融合权重随样本量增长，上限 0.3
        self._ml_weight = min(0.3, len(X) / 100)
        self._ml_train_len = len(X)
        logger.info("ML 模型训练完成: %d 样本(命中%d/未命中%d), 融合权重 %.2f",
                    len(X), pos, neg, self._ml_weight)
        return True

    def _predict_hit_prob(self, signals):
        """用 ML 模型预测信号组合的命中概率（0-1）。"""
        if self._ml_model is None:
            return 0.5
        feat = [[1 if s in signals else 0 for s in ML_FEATURES]]
        return float(self._ml_model.predict_proba(feat)[0][1])

    # ── 自监督预测器（从历史K线学习未来收益）──

    @staticmethod
    def _ema(data, period):
        """指数移动平均。"""
        alpha = 2 / (period + 1)
        result = np.zeros_like(data, dtype=float)
        result[0] = data[0]
        for i in range(1, len(data)):
            result[i] = alpha * data[i] + (1 - alpha) * result[i - 1]
        return result

    @staticmethod
    def _rsi_value(close, period=14):
        """RSI(14) 当前值（0-100）。"""
        if len(close) < period + 1:
            return 50.0
        deltas = np.diff(close)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        if avg_loss == 0:
            return 100.0 if avg_gain > 0 else 50.0
        rs = avg_gain / avg_loss
        return float(100 - 100 / (1 + rs))

    @staticmethod
    def _macd_diff(close):
        """MACD 的 DIF - DEA（金叉/死叉强度）。"""
        if len(close) < 35:
            return 0.0
        ema12 = FactorScorer._ema(close, 12)
        ema26 = FactorScorer._ema(close, 26)
        dif = ema12 - ema26
        dea = FactorScorer._ema(dif, 9)
        return float(dif[-1] - dea[-1])

    @staticmethod
    def _extract_features(close, high, low, volume, t):
        """提取 t 时刻的 7 维技术特征向量。"""
        c = close[:t + 1]
        v = volume[:t + 1]
        h = high[:t + 1]
        l = low[:t + 1]
        rsi = FactorScorer._rsi_value(c)
        macd_diff = FactorScorer._macd_diff(c)
        ret5 = (c[-1] / c[-6] - 1) if len(c) >= 6 else 0.0
        ret20 = (c[-1] / c[-21] - 1) if len(c) >= 21 else 0.0
        rets = np.diff(c[-21:]) / c[-21:-1] if len(c) >= 22 else np.array([0.0])
        volatility = float(np.std(rets)) if len(rets) > 0 else 0.0
        avg_vol5 = np.mean(v[-6:-1]) if len(v) >= 6 else 0.0
        volume_ratio = float(v[-1] / avg_vol5) if avg_vol5 > 0 else 1.0
        high20 = np.max(h[-20:]) if len(h) >= 20 else np.max(h)
        low20 = np.min(l[-20:]) if len(l) >= 20 else np.min(l)
        price_position = float((c[-1] - low20) / (high20 - low20)) if high20 > low20 else 0.5
        return [rsi, macd_diff, ret5, ret20, volatility, volume_ratio, price_position]

    def train_predictor(self, klines):
        """从历史K线自监督构建训练集，训练未来收益回归模型。"""
        X, y = [], []
        for kline in klines.values():
            if kline is None or kline.empty or len(kline) < 40:
                continue
            close = kline["close"].values.astype(float)
            high = kline["high"].values.astype(float)
            low = kline["low"].values.astype(float)
            volume = kline["volume"].values.astype(float)
            # 对每个历史时点计算特征 + 未来5日收益标签
            for t in range(30, len(close) - 6):
                X.append(FactorScorer._extract_features(close, high, low, volume, t))
                y.append((close[t + 5] / close[t] - 1))
        if len(X) < 100:
            self._predictor = None
            self._pred_weight = 0.0
            return False
        X = np.array(X)
        y = np.array(y)
        model = GradientBoostingRegressor(n_estimators=100, max_depth=3, random_state=42)
        model.fit(X, y)
        self._predictor = model
        self._pred_weight = min(0.3, len(X) / 20000)
        logger.info("自监督预测器训练完成: %d 样本, 融合权重 %.2f", len(X), self._pred_weight)
        return True

    def _predict_return(self, kline):
        """预测单只股票的未来收益期望（小数，如 0.03 = 3%）。"""
        if self._predictor is None or kline is None or kline.empty or len(kline) < 30:
            return 0.0
        close = kline["close"].values.astype(float)
        high = kline["high"].values.astype(float)
        low = kline["low"].values.astype(float)
        volume = kline["volume"].values.astype(float)
        feat = FactorScorer._extract_features(close, high, low, volume, len(close) - 1)
        return float(self._predictor.predict([feat])[0])

    def score_stocks(self, stock_signals, quotes_map=None, top=10):
        """对信号扫描结果打分排名（批量获取基本面，避免 N+1）。"""
        # 批量获取基本面数据（一次全市场请求，1分钟内缓存）
        codes = list(stock_signals.keys())
        fin_batch = df.get_financial_data_batch(codes)
        # 第一阶段：收集 K 线（已缓存），训练自监督预测器
        klines = {code: df.get_daily_kline(code) for code in codes}
        self.train_predictor(klines)

        results = []
        for code, signals in stock_signals.items():
            # 从 data_fetcher 缓存获取K线（已被 scanner 预热过）
            kline = klines.get(code)
            fin = fin_batch.get(code, {})
            scores = {}
            scores["momentum"] = self._calc_momentum(kline)
            scores["value"] = self._calc_value_from_batch(fin)
            scores["quality"] = self._calc_quality_from_batch(fin)
            scores["sentiment"] = self._calc_sentiment(kline)
            scores["technical"] = self._calc_technical(code, kline, signals)
            scores["volatility"] = self._calc_volatility(kline)
            scores["fund_flow"] = self._calc_fund_flow(fin)
            scores["turnover"] = self._calc_turnover(fin)

            total = sum(scores[k] * self.weights.get(k, 0) for k in scores)
            # ML 增强：预测信号组合命中概率，融合到总分
            if self._ml_model is not None:
                ml_prob = self._predict_hit_prob(signals)
                total = total * (1 - self._ml_weight) + ml_prob * 100 * self._ml_weight
            # 自监督预测：预测未来收益期望，融合到总分（收益 +5% 映射 +25 分）
            if self._predictor is not None:
                pred = self._predict_return(kline)
                total = total * (1 - self._pred_weight) + (50 + pred * 500) * self._pred_weight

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
        """动量因子：多周期涨跌幅和价格位置。"""
        if kline.empty or len(kline) < 22:
            return 50
        close = kline["close"].values
        ret5 = (close[-1] / close[-6] - 1) if len(close) >= 6 else 0
        ret20 = (close[-1] / close[-21] - 1) if len(close) >= 21 else 0
        ret60 = (close[-1] / close[-61] - 1) if len(close) >= 61 else 0
        score = 50
        score += min(ret5 * 200, 20)   # 5日强势加分
        score += min(ret20 * 100, 15)  # 20日趋势加分
        score += min(ret60 * 50, 10)   # 60日中期趋势加分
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
        """技术因子：信号加权共振 + 技术指标强度。"""
        base = SignalScanner.calc_signal_strength(code, kline)
        bonus = sum(SIGNAL_WEIGHTS.get(s, 5) for s in signals)
        return min(base + bonus, 100)

    def _calc_volatility(self, kline):
        """波动率因子：20日收益率波动率适中(2%-8%)最优，过低缺动能、过高风险大。"""
        if kline.empty or len(kline) < 21:
            return 50
        close = kline["close"].values
        returns = np.diff(close[-21:]) / close[-21:-1]
        vol = float(np.std(returns))
        score = 50
        if 0.02 <= vol <= 0.08:
            score += 25
        elif vol < 0.02:
            score += 5
        elif vol < 0.15:
            score -= 10
        else:
            score -= 25
        return float(max(0, min(100, score)))

    def _calc_fund_flow(self, fin):
        """资金流因子：主力净流入方向与强度（占流通市值比例）。"""
        flow = fin.get("fund_flow", 0)
        float_mv = fin.get("float_mv", 0)
        if not float_mv:
            return 50
        # 主力净流入(万元) / 流通市值(万元)，比例映射到 -20~30 分
        ratio = flow / (float_mv * 10000)
        score = 50 + min(max(ratio * 1000, -20), 30)
        return float(max(0, min(100, score)))

    def _calc_turnover(self, fin):
        """换手率因子：换手率适中(3%-10%)反映活跃度，过高炒作、过低低迷。"""
        tr = fin.get("turnover_rate", 0)
        if not tr:
            return 50
        score = 50
        if 3 <= tr <= 10:
            score += 25
        elif 1 <= tr < 3:
            score += 10
        elif 10 < tr <= 20:
            score += 5
        elif tr > 20:
            score -= 10
        else:
            score -= 5
        return float(max(0, min(100, score)))
