"""数据分析 — 正则化回归模块
Ridge(L2) / Lasso(L1) / ElasticNet — 防止过拟合，自动特征选择
"""
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.linear_model import Ridge, Lasso, ElasticNet
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import cross_val_score
from modules.base import BaseAnalyzer


class RegularizedAnalyzer(BaseAnalyzer):
    """正则化回归分析器：Ridge / Lasso / ElasticNet"""

    def _save_chart(self, fig, name):
        return fig

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        dep_var = params.get("dependentVar", "")
        indep_vars = params.get("independentVars", [])
        sub_method = params.get("subMethod", "ridge")  # ridge | lasso | elasticnet
        alpha = float(params.get("alpha", 1.0))
        l1_ratio = float(params.get("l1Ratio", 0.5))  # for ElasticNet

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {}

        if not dep_var or not indep_vars:
            text_lines.append("请选择因变量和至少一个自变量")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        valid_indep = [v for v in indep_vars if v in df.columns and v != dep_var]
        if dep_var not in df.columns or not valid_indep:
            text_lines.append("所选字段不存在于数据中")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        sub = df[[dep_var] + valid_indep].dropna()
        if len(sub) < 10:
            text_lines.append(f"有效样本量过小 (N={len(sub)})")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        y = sub[dep_var].values
        X = sub[valid_indep].values.astype(float)
        n, p = X.shape

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        method_names = {"ridge": "Ridge 回归 (L2)", "lasso": "Lasso 回归 (L1)", "elasticnet": "ElasticNet"}
        method_label = method_names.get(sub_method, sub_method)

        text_lines.append(f"=== {method_label} ===")
        text_lines.append(f"因变量: {dep_var}  自变量({p}): {', '.join(valid_indep)}")
        text_lines.append(f"样本量: {n}  正则化强度 α={alpha}")

        # ── 模型拟合 ──
        if sub_method == "ridge":
            model = Ridge(alpha=alpha)
        elif sub_method == "lasso":
            model = Lasso(alpha=alpha, max_iter=5000, random_state=42)
        else:
            model = ElasticNet(alpha=alpha, l1_ratio=l1_ratio, max_iter=5000, random_state=42)

        model.fit(X_scaled, y)
        y_pred = model.predict(X_scaled)
        residuals = y - y_pred

        r2 = model.score(X_scaled, y)
        mse = np.mean(residuals ** 2)
        cv_scores = cross_val_score(model, X_scaled, y, cv=min(5, n // 3))
        text_lines.append(f"R² = {r2:.4f}  MSE = {mse:.4f}  CV-R² = {cv_scores.mean():.4f} (±{cv_scores.std():.4f})")

        # ── 系数表 ──
        coefs = model.coef_
        intercept = model.intercept_
        text_lines.append(f"\n截距: {intercept:.4f}")
        text_lines.append("\n系数表:")
        text_lines.append(f"{'变量':<16} {'系数':>10} {'|系数|':>10}")
        text_lines.append("-" * 38)

        nonzero = 0
        coef_rows = [["变量", "系数", "|系数|"]]
        for i, name in enumerate(valid_indep):
            coeff = float(coefs[i])
            text_lines.append(f"{name:<16} {coeff:>10.4f} {abs(coeff):>10.4f}")
            coef_rows.append([name, f"{coeff:.4f}", f"{abs(coeff):.4f}"])
            if abs(coeff) > 1e-8:
                nonzero += 1
        tables.append({"title": "系数表", "headers": coef_rows[0], "rows": coef_rows[1:]})

        text_lines.append(f"\n非零系数: {nonzero}/{p} (Lasso/ElasticNet 可自动特征选择)")

        all_stats["r_squared"] = r2
        all_stats["mse"] = mse
        all_stats["cv_r2_mean"] = cv_scores.mean()
        all_stats["nonzero_coefs"] = nonzero

        # ── 残差图 ──
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        axes[0].scatter(y_pred, residuals, alpha=0.6, edgecolors="none")
        axes[0].axhline(y=0, color="r", linestyle="--", alpha=0.5)
        axes[0].set_xlabel("预测值"); axes[0].set_ylabel("残差")
        axes[0].set_title("残差图"); axes[0].grid(True, alpha=0.3)

        axes[1].scatter(y, y_pred, alpha=0.6, edgecolors="none")
        axes[1].plot([y.min(), y.max()], [y.min(), y.max()], "r--", alpha=0.5)
        axes[1].set_xlabel("实际值"); axes[1].set_ylabel("预测值")
        axes[1].set_title("预测 vs 实际"); axes[1].grid(True, alpha=0.3)

        # 系数路径图（多 alpha 对比）
        if p > 1:
            alphas = np.logspace(-3, 2, 50)
            coef_path = np.zeros((len(alphas), p))
            for j, a in enumerate(alphas):
                if sub_method == "ridge":
                    m = Ridge(alpha=a)
                elif sub_method == "lasso":
                    m = Lasso(alpha=a, max_iter=5000)
                else:
                    m = ElasticNet(alpha=a, l1_ratio=l1_ratio, max_iter=5000)
                m.fit(X_scaled, y)
                coef_path[j] = m.coef_

            fig2, ax2 = plt.subplots(figsize=(10, 5))
            for i in range(p):
                ax2.plot(alphas, coef_path[:, i], label=valid_indep[i], linewidth=1.5)
            ax2.set_xscale("log"); ax2.set_xlabel("α (log scale)"); ax2.set_ylabel("系数值")
            ax2.set_title("系数路径图"); ax2.legend(loc="best", fontsize=8); ax2.grid(True, alpha=0.3)
            if hasattr(self, "_save_chart"):
                self._save_chart(fig2, "系数路径图")
            charts_.append("coef_path.png")

        if hasattr(self, "_save_chart"):
            self._save_chart(fig, "回归诊断图")
        charts_.append("reg_diag.png")

        plt.close("all")
        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}
