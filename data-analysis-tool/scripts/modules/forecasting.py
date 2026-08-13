"""数据分析 Skill — 时间序列预测模块

ARIMA/SARIMA 自动选参 + 多步预测 + 置信区间。
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class ForecastingAnalyzer(BaseAnalyzer):
    """时间序列预测分析器 — ARIMA/SARIMA 建模与预测。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        value_field = params.get("valueField", ds.get("valueField", ""))
        date_field = params.get("dateField", ds.get("dateField", ""))
        steps = int(params.get("forecastSteps", 10) or 10)
        seasonal = params.get("seasonal", "auto")
        alpha = params.get("alpha", 0.05)

        df = self.df
        if not value_field or value_field not in df.columns:
            return self._error("请选择要预测的数值字段")
        if steps < 1 or steps > 365:
            return self._error("预测步数应在 1-365 之间")

        # 提取时序数据
        if date_field and date_field in df.columns:
            df = df.copy()
            df[date_field] = pd.to_datetime(df[date_field], errors="coerce")
            df = df.dropna(subset=[date_field]).sort_values(date_field)
            series = df[value_field].dropna()
            dates = df[date_field]
        else:
            series = df[value_field].dropna()
            dates = None

        if len(series) < 10:
            return self._error(f"样本量不足（{len(series)}），至少需要 10 个数据点")

        # 检测季节性周期
        period = self._detect_period(series, seasonal)

        # 自动 ARIMA 选参
        try:
            order, seasonal_order = self._auto_arima(series.values, period)
        except Exception as e:
            return self._error(f"ARIMA 参数选择失败: {str(e)[:100]}")

        # 拟合模型并预测
        try:
            result = self._fit_and_forecast(series.values, order, seasonal_order, steps, alpha)
        except Exception as e:
            return self._error(f"模型拟合失败: {str(e)[:150]}")

        # 构建输出
        text = self._build_text(value_field, order, seasonal_order, period, steps, result)
        tables = self._build_tables(result, steps, dates, series)
        charts = self._build_charts(series, result, value_field, steps)
        stats = self._build_stats(result, order, seasonal_order, len(series))

        return {"text": text, "tables": tables, "charts": charts, "stats": stats}

    # ── 内部方法 ──

    def _error(self, msg):
        raise ValueError(msg)

    def _detect_period(self, series, seasonal_mode):
        """检测季节性周期。"""
        if seasonal_mode == "none":
            return None
        if isinstance(seasonal_mode, (int, float)) and seasonal_mode > 1:
            return int(seasonal_mode)
        # 自动检测：尝试常见周期
        try:
            from statsmodels.tsa.stattools import acf
            acf_vals = acf(series.values, nlags=min(len(series)//2, 50))
            # 找第一个显著的自相关峰（滞后 > 1）
            for lag in range(2, len(acf_vals)):
                if acf_vals[lag] > 0.3 and all(acf_vals[lag] >= acf_vals[lag-2:lag+3].max() * 0.8 for _ in [1]):
                    return lag
        except Exception:
            pass
        return None  # 无显著季节性

    def _auto_arima(self, data, period):
        """自动选择 ARIMA 参数（优化网格搜索 + AIC）。"""
        import warnings
        warnings.filterwarnings("ignore")

        best_aic = float("inf")
        best_order = (1, 0, 0)
        best_seasonal = (0, 0, 0, 0)
        n = len(data)

        # 根据数据量动态调整搜索空间
        if n <= 20:
            p_range, d_range, q_range = range(0, 2), range(0, 2), range(0, 2)
        elif n <= 50:
            p_range, d_range, q_range = range(0, 3), range(0, 2), range(0, 3)
        else:
            p_range, d_range, q_range = range(0, 3), range(0, 2), range(0, 3)

        maxiter = 100 if n <= 50 else 150

        for p in p_range:
            for q in q_range:
                for d in d_range:
                    if p == 0 and q == 0:
                        continue
                    if p + q > 4:  # 跳过过于复杂的模型
                        continue
                    try:
                        from statsmodels.tsa.arima.model import ARIMA
                        model = ARIMA(data, order=(p, d, q),
                                      enforce_stationarity=False, enforce_invertibility=False)
                        fitted = model.fit(method_kwargs={"maxiter": maxiter})
                        if fitted.aic < best_aic:
                            best_aic = fitted.aic
                            best_order = (p, d, q)
                    except Exception:
                        continue

        # 季节性搜索（仅在数据充足时）
        if period and period > 1 and n > period * 3:
            for P in range(0, 2):
                for Q in range(0, 2):
                    try:
                        from statsmodels.tsa.arima.model import ARIMA
                        model = ARIMA(data, order=best_order,
                                      seasonal_order=(P, 0, Q, period),
                                      enforce_stationarity=False, enforce_invertibility=False)
                        fitted = model.fit(method_kwargs={"maxiter": maxiter})
                        if fitted.aic < best_aic:
                            best_aic = fitted.aic
                            best_seasonal = (P, 0, Q, period)
                    except Exception:
                        continue

        return best_order, best_seasonal if best_seasonal[3] > 0 else (0, 0, 0, 0)

    def _fit_and_forecast(self, data, order, seasonal_order, steps, alpha):
        """拟合 ARIMA 模型并预测。"""
        from statsmodels.tsa.arima.model import ARIMA

        if seasonal_order and seasonal_order[3] > 0:
            model = ARIMA(data, order=order, seasonal_order=seasonal_order,
                          enforce_stationarity=False, enforce_invertibility=False)
        else:
            model = ARIMA(data, order=order,
                          enforce_stationarity=False, enforce_invertibility=False)

        fitted = model.fit(method_kwargs={"maxiter": 300})
        forecast_result = fitted.get_forecast(steps=steps)
        forecast_mean = forecast_result.predicted_mean
        forecast_ci = forecast_result.conf_int(alpha=alpha)

        # 计算拟合值（用于评估）
        fitted_values = fitted.fittedvalues if hasattr(fitted, 'fittedvalues') else None

        # 残差
        residuals = fitted.resid if hasattr(fitted, 'resid') else None

        return {
            "order": order,
            "seasonal_order": seasonal_order,
            "aic": fitted.aic,
            "bic": fitted.bic,
            "forecast": forecast_mean.tolist(),
            "ci_lower": forecast_ci[:, 0].tolist(),
            "ci_upper": forecast_ci[:, 1].tolist(),
            "fitted_values": fitted_values.tolist() if fitted_values is not None else None,
            "residuals": residuals.tolist() if residuals is not None else None,
            "summary": str(fitted.summary()),
        }

    def _build_text(self, field, order, seasonal_order, period, steps, result):
        lines = [
            f"=== ARIMA 时间序列预测: {field} ===",
            f"模型: ARIMA{order}",
        ]
        if seasonal_order and seasonal_order[3] > 0:
            lines.append(f"季节性: SARIMA{order}x{seasonal_order}")
        if period:
            lines.append(f"检测周期: {period}")
        lines.extend([
            f"AIC: {result['aic']:.2f}  BIC: {result['bic']:.2f}",
            f"预测步数: {steps}",
            "",
            "预测值:",
        ])
        for i, fc in enumerate(result["forecast"][:10], 1):
            lo = result["ci_lower"][i-1]
            hi = result["ci_upper"][i-1]
            lines.append(f"  第{i}步: {fc:.4f}  [{lo:.4f}, {hi:.4f}]")

        if len(result["forecast"]) > 10:
            lines.append(f"  ... 共 {steps} 步")
        return "\n".join(lines)

    def _build_tables(self, result, steps, dates, series):
        tables = []

        # 预测值表
        forecast_rows = []
        for i in range(min(steps, 20)):
            fc = result["forecast"][i]
            lo = result["ci_lower"][i]
            hi = result["ci_upper"][i]
            forecast_rows.append([f"第{i+1}步", f"{fc:.4f}", f"{lo:.4f}", f"{hi:.4f}",
                                  f"{hi-lo:.4f}"])

        tables.append({
            "title": f"ARIMA 预测值（前 {min(steps, 20)} 步）",
            "headers": ["步数", "预测值", "下限", "上限", "区间宽度"],
            "rows": forecast_rows,
        })

        # 模型信息表
        tables.append({
            "title": "模型信息",
            "headers": ["指标", "值"],
            "rows": [
                ["AIC", f"{result['aic']:.2f}"],
                ["BIC", f"{result['bic']:.2f}"],
                ["样本量", str(len(series))],
                ["预测步数", str(steps)],
            ],
        })

        return tables

    def _build_charts(self, series, result, field, steps):
        charts = []
        data = series.values

        try:
            fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))

            # 图1: 历史数据 + 预测 + 置信区间
            n_hist = len(data)
            hist_x = range(n_hist)
            forecast_x = range(n_hist, n_hist + steps)

            ax1.plot(hist_x, data, "b-", alpha=0.7, linewidth=1.5, label="历史数据")
            ax1.plot(forecast_x, result["forecast"], "r-", linewidth=2, label="预测值")
            ax1.fill_between(forecast_x, result["ci_lower"], result["ci_upper"],
                             alpha=0.2, color="red", label="95% 置信区间")
            ax1.axvline(x=n_hist - 1, color="gray", linestyle="--", alpha=0.5)
            ax1.set_title(f"{field} — ARIMA 预测", fontsize=13)
            ax1.set_ylabel("值")
            ax1.legend(loc="upper left", fontsize=9)
            ax1.grid(True, alpha=0.3)

            # 图2: 残差诊断
            if result["residuals"] is not None and len(result["residuals"]) > 0:
                residuals = np.array(result["residuals"])
                residuals = residuals[~np.isnan(residuals)]
                ax2.plot(residuals, "g-", alpha=0.6, linewidth=0.8)
                ax2.axhline(y=0, color="gray", linestyle="--")
                ax2.set_title("残差序列")
                ax2.set_ylabel("残差")
                ax2.grid(True, alpha=0.3)

            fig.tight_layout()
            chart_path = self._save_chart(fig, f"forecast_{field}")
            charts.append(chart_path)
        except Exception as e:
            self.warnings.append(f"预测图生成失败: {str(e)[:80]}")

        return charts

    def _build_stats(self, result, order, seasonal_order, n):
        stats = {
            "sampleSize": n,
            "aic": round(result["aic"], 2),
            "bic": round(result["bic"], 2),
            "order_p": order[0], "order_d": order[1], "order_q": order[2],
        }
        if seasonal_order and seasonal_order[3] > 0:
            stats.update({
                "seasonal_P": seasonal_order[0], "seasonal_D": seasonal_order[1],
                "seasonal_Q": seasonal_order[2], "seasonal_period": seasonal_order[3],
            })
        return stats

    def _save_chart(self, fig, name):
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        path = chart_dir / f"{name.replace(' ', '_')}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
