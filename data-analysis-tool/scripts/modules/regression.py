"""数据分析 Skill — 回归分析模块

简单线性回归 / 多元回归 / 逻辑回归 + VIF 诊断 + 残差诊断。
"""

import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class RegressionAnalyzer(BaseAnalyzer):
    """回归分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        sub_method = params.get("subMethod", "simple_linear")
        dependent_var = params["dependentVar"]
        independent_vars = params.get("independentVars", [])
        alpha = params.get("alpha", 0.05)

        df = self.df
        text_lines = []
        tables = []
        charts = []
        all_stats = {"sampleSize": len(df)}

        y = df[dependent_var].dropna()
        valid_idx = y.index
        X = df.loc[valid_idx, independent_vars].dropna()
        valid_idx = X.index
        y = y.loc[valid_idx]

        if sub_method in ("simple_linear", "multiple_linear"):
            result = self._ols_regression(y, X, sub_method, alpha)
        elif sub_method in ("logistic_binary", "logistic_multinomial"):
            result = self._logistic_regression(y, X, sub_method, alpha)
        else:
            result = {"text": f"Unknown: {sub_method}", "tables": [], "charts": [], "stats": {}}

        text_lines.append(result.get("text", ""))
        tables.extend(result.get("tables", []))
        charts.extend(result.get("charts", []))
        all_stats.update(result.get("stats", {}))

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _ols_regression(self, y, X, sub_method: str, alpha: float) -> dict:
        try:
            import statsmodels.api as sm
        except ImportError:
            return {"text": "需要安装 statsmodels: pip install statsmodels", "tables": [], "charts": [], "stats": {}}

        X_sm = sm.add_constant(X)
        model = sm.OLS(y, X_sm).fit()
        text = str(model.summary())
        charts = []

        # 残差诊断
        try:
            fig, axes = plt.subplots(1, 2, figsize=(12, 5))
            axes[0].scatter(model.fittedvalues, model.resid, alpha=0.6)
            axes[0].axhline(y=0, color="red", linestyle="--")
            axes[0].set_xlabel("Fitted values"); axes[0].set_ylabel("Residuals")
            axes[0].set_title("Residuals vs Fitted")
            stats.probplot(model.resid, dist="norm", plot=axes[1])
            axes[1].set_title("Q-Q Plot")
            chart_path = self._save_chart(fig, "regression-diagnostics")
            charts.append(chart_path)
        except Exception:
            pass

        # 预测值 vs 实际值
        try:
            fig2, ax2 = plt.subplots(figsize=(8, 6))
            ax2.scatter(y, model.fittedvalues, alpha=0.6)
            mn, mx = min(y.min(), model.fittedvalues.min()), max(y.max(), model.fittedvalues.max())
            ax2.plot([mn, mx], [mn, mx], "r--", linewidth=1.5, label="Perfect Fit")
            ax2.set_xlabel("Actual Values"); ax2.set_ylabel("Predicted Values")
            ax2.set_title("Predicted vs Actual"); ax2.legend()
            chart_path2 = self._save_chart(fig2, "regression-predicted-vs-actual")
            charts.append(chart_path2)
        except Exception:
            pass

        # 系数图
        try:
            coef_names = ["Const"] + list(X.columns)
            coef_vals = list(np.asarray(model.params))
            fig3, ax3 = plt.subplots(figsize=(max(8, len(coef_names) * 1.2), 6))
            colors = ["steelblue" if v >= 0 else "coral" for v in coef_vals]
            ax3.barh(coef_names, coef_vals, color=colors, alpha=0.8)
            ax3.axvline(x=0, color="black", linewidth=0.5)
            ax3.set_xlabel("Coefficient Value"); ax3.set_title("Regression Coefficients")
            chart_path3 = self._save_chart(fig3, "regression-coefficients")
            charts.append(chart_path3)
        except Exception:
            pass

        # VIF
        if len(X.columns) > 1:
            try:
                from statsmodels.stats.outliers_influence import variance_inflation_factor
                vif_data = {col: variance_inflation_factor(X.values, i) for i, col in enumerate(X.columns)}
                text += "\n\nVIF:\n" + "\n".join(f"  {k}: {v:.2f}" for k, v in vif_data.items())
            except Exception:
                pass

        rows = [
            ["R²", f"{model.rsquared:.4f}"], ["Adj. R²", f"{model.rsquared_adj:.4f}"],
            ["F-statistic", f"{model.fvalue:.4f}"], ["F p-value", f"{model.f_pvalue:.4f}"],
            ["N", str(len(y))],
        ]

        # 提取各变量回归系数的 p 值、t 值、系数
        coef_stats = {}
        try:
            for name in model.params.index:
                safe_name = "intercept" if name == "const" else str(name).replace(" ", "_").replace(".", "_")
                coef_stats[f"coef_{safe_name}"] = float(model.params[name])
                coef_stats[f"t_{safe_name}"] = float(model.tvalues[name])
                coef_stats[f"p_{safe_name}"] = float(model.pvalues[name])
        except Exception:
            pass

        stats_dict = {"R2": model.rsquared, "Adj_R2": model.rsquared_adj, "F": model.fvalue, "F_p": model.f_pvalue, "_regression_version": 3}
        stats_dict.update(coef_stats)

        return {"text": text, "tables": [{"title": "OLS 回归摘要", "headers": ["统计量", "值"], "rows": rows}], "charts": charts, "stats": stats_dict}

    def _logistic_regression(self, y, X, sub_method: str, alpha: float) -> dict:
        try:
            import statsmodels.api as sm
        except ImportError:
            return {"text": "需要安装 statsmodels: pip install statsmodels", "tables": [], "charts": [], "stats": {}}

        X_sm = sm.add_constant(X)
        model = sm.Logit(y, X_sm).fit(disp=False)
        text = str(model.summary())

        # Odds Ratio
        odds_ratios = np.exp(model.params)
        text += "\n\nOdds Ratios:\n"
        for name, or_val in zip(["const"] + list(X.columns), odds_ratios):
            text += f"  {name}: {or_val:.4f}\n"

        try:
            y_pred = (model.predict(X_sm) > 0.5).astype(int)
            from sklearn.metrics import confusion_matrix, accuracy_score
            cm = confusion_matrix(y, y_pred)
            acc = accuracy_score(y, y_pred)
            text += f"\nConfusion Matrix:\n{cm}\nAccuracy: {acc:.4f}"
        except Exception:
            acc = None

        rows = [["Pseudo R²", f"{model.prsquared:.4f}"], ["N", str(len(y))]]
        if acc: rows.append(["Accuracy", f"{acc:.4f}"])
        return {"text": text, "tables": [{"title": "Logistic 回归", "headers": ["统计量", "值"], "rows": rows}], "charts": [], "stats": {"pseudo_R2": model.prsquared}}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        path = chart_dir / f"{name.replace(' ', '_')}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
