"""数据分析 Skill — 时间序列分析模块

STL 分解 / 移动平均 / ACF-PACF 自相关 / 季节性检测。
"""

import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class TimeseriesAnalyzer(BaseAnalyzer):
    """时间序列分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        sub_method = params.get("subMethod", "stl_decomposition")
        date_field = params.get("dateField", ds.get("dateField", ""))
        value_field = params.get("valueField", ds.get("valueField", ""))

        df = self.df
        if date_field in df.columns:
            df = df.sort_values(date_field)
        series = df[value_field].dropna().reset_index(drop=True)

        text_lines = []
        tables = []
        charts = []
        all_stats = {"sampleSize": len(series)}

        if sub_method == "stl_decomposition":
            result = self._stl_decompose(series, params)
        elif sub_method == "moving_average":
            result = self._moving_average(series, params)
        elif sub_method == "autocorrelation":
            result = self._autocorrelation(series, params)
        elif sub_method == "seasonality_detect":
            result = self._seasonality_detect(series)
        else:
            result = {"text": f"Unknown: {sub_method}", "tables": [], "charts": [], "stats": {}}

        text_lines.append(result.get("text", ""))
        tables.extend(result.get("tables", []))
        charts.extend(result.get("charts", []))
        all_stats.update(result.get("stats", {}))

        # ADF 平稳性检验：对所有数值字段逐字段检验平稳性
        numeric_cols = [c for c in df.select_dtypes(include=[np.number]).columns
                        if df[c].dropna().shape[0] >= 20]
        stationary_count = 0
        if numeric_cols:
            try:
                from statsmodels.tsa.stattools import adfuller
            except ImportError:
                adfuller = None
            if adfuller is not None:
                for col in numeric_cols:
                    col_data = df[col].dropna()
                    try:
                        adf_result = adfuller(col_data.values, autolag='AIC')
                        all_stats[f"{col}_adf_stat"] = float(adf_result[0])
                        all_stats[f"{col}_adf_p"] = float(adf_result[1])
                        if adf_result[1] < 0.05:
                            stationary_count += 1
                    except Exception:
                        pass
        all_stats["n_stationary"] = stationary_count

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _stl_decompose(self, series, params: dict) -> dict:
        try:
            from statsmodels.tsa.seasonal import STL
        except ImportError:
            return {"text": "需要安装 statsmodels: pip install statsmodels", "tables": [], "charts": [], "stats": {}}

        period = params.get("period", 7)
        model = params.get("model", "additive")
        stl = STL(series, period=period, seasonal=7)
        result = stl.fit()

        text = f"STL 分解 (period={period}, model={model}):\n"
        text += f"Trend range: [{result.trend.min():.2f}, {result.trend.max():.2f}]\n"
        text += f"Seasonal range: [{result.seasonal.min():.2f}, {result.seasonal.max():.2f}]\n"
        text += f"Residual std: {result.resid.std():.4f}\n"

        # 四分图
        fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True)
        axes[0].plot(series.values, linewidth=0.8); axes[0].set_ylabel("Original")
        axes[1].plot(result.trend, linewidth=0.8); axes[1].set_ylabel("Trend")
        axes[2].plot(result.seasonal, linewidth=0.8); axes[2].set_ylabel("Seasonal")
        axes[3].plot(result.resid, linewidth=0.8); axes[3].set_ylabel("Residual")
        axes[3].set_xlabel("Time")
        chart_path = self._save_chart(fig, f"stl-decomposition-period{period}")
        return {"text": text, "tables": [], "charts": [chart_path], "stats": {"trend_std": float(result.trend.std()), "seasonal_std": float(result.seasonal.std()), "resid_std": float(result.resid.std())}}

    def _moving_average(self, series, params: dict) -> dict:
        window = params.get("window", 7)
        ma_type = params.get("maType", "simple")

        if ma_type == "weighted":
            weights = np.arange(1, window + 1)
            weights = weights / weights.sum()
            ma = series.rolling(window=window).apply(lambda x: np.sum(x * weights), raw=True)
        else:
            ma = series.rolling(window=window).mean()

        text = f"移动平均 (window={window}, type={ma_type}):\n"
        text += f"Original mean: {series.mean():.4f}, MA mean: {ma.mean():.4f}\n"
        text += f"First MA value at index {window-1}: {ma.iloc[window-1]:.4f}\n"

        fig, ax = plt.subplots(figsize=(12, 6))
        ax.plot(series.values, alpha=0.5, label="Original", linewidth=0.8)
        ax.plot(ma.values, label=f"MA({window})", linewidth=1.2)
        ax.legend(); ax.set_title(f"Moving Average (window={window})")
        chart_path = self._save_chart(fig, f"moving-average-w{window}")
        return {"text": text, "tables": [], "charts": [chart_path], "stats": {"original_mean": float(series.mean()), "ma_mean": float(ma.mean())}}

    def _autocorrelation(self, series, params: dict) -> dict:
        try:
            from statsmodels.tsa.stattools import acf, pacf
        except ImportError:
            return {"text": "需要安装 statsmodels: pip install statsmodels", "tables": [], "charts": [], "stats": {}}

        nlags = params.get("nlags", min(40, len(series) // 4))
        acf_vals = acf(series.dropna(), nlags=nlags)
        pacf_vals = pacf(series.dropna(), nlags=nlags)
        ci = 2.0 / np.sqrt(len(series))

        text = "自相关分析:\n"
        text += f"ACF(1) = {acf_vals[1]:.4f}, PACF(1) = {pacf_vals[1]:.4f}\n"
        text += f"95% CI: ±{ci:.4f}\n"

        fig, axes = plt.subplots(2, 1, figsize=(10, 8))
        axes[0].bar(range(len(acf_vals)), acf_vals); axes[0].axhline(y=ci, color="red", linestyle="--"); axes[0].axhline(y=-ci, color="red", linestyle="--")
        axes[0].set_title("ACF"); axes[0].set_xlabel("Lag"); axes[0].set_ylabel("ACF")
        axes[1].bar(range(len(pacf_vals)), pacf_vals); axes[1].axhline(y=ci, color="red", linestyle="--"); axes[1].axhline(y=-ci, color="red", linestyle="--")
        axes[1].set_title("PACF"); axes[1].set_xlabel("Lag"); axes[1].set_ylabel("PACF")
        chart_path = self._save_chart(fig, "acf-pacf")

        return {"text": text, "tables": [{"title": "ACF/PACF", "headers": ["Lag"] + [str(i) for i in range(nlags+1)], "rows": [["ACF"] + [f"{v:.4f}" for v in acf_vals], ["PACF"] + [f"{v:.4f}" for v in pacf_vals]]}], "charts": [chart_path], "stats": {"acf_1": float(acf_vals[1]), "pacf_1": float(pacf_vals[1])}}

    def _seasonality_detect(self, series) -> dict:
        try:
            from statsmodels.tsa.stattools import acf
        except ImportError:
            return {"text": "需要安装 statsmodels: pip install statsmodels", "tables": [], "charts": [], "stats": {}}

        nlags = min(int(len(series) / 2), 100)
        acf_vals = acf(series.dropna(), nlags=nlags)
        ci = 2.0 / np.sqrt(len(series))
        peaks = [(i, acf_vals[i]) for i in range(2, len(acf_vals)) if abs(acf_vals[i]) > ci]

        text = "季节性检测:\n"
        if peaks:
            best_lag, best_val = max(peaks, key=lambda x: abs(x[1]))
            strength = abs(best_val)
            text += f"检测到季节性模式: 周期 = {best_lag}, 强度 = {strength:.4f}\n"
            text += f"候选周期: " + ", ".join(f"lag={lag}(r={val:.3f})" for lag, val in peaks[:5])
        else:
            text += "未检测到显著季节性模式"

        return {"text": text, "tables": [], "charts": [], "stats": {"has_seasonality": len(peaks) > 0, "best_period": max(peaks, key=lambda x: abs(x[1]))[0] if peaks else None}}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        path = chart_dir / f"{name.replace(' ', '_')}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
