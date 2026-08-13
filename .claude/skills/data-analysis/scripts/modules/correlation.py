"""数据分析 Skill — 关联分析模块

Pearson / Spearman / Kendall 相关系数 + 卡方独立性检验 + 相关矩阵热力图。
"""

import numpy as np
from scipy import stats
from scipy.stats import norm
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class CorrelationAnalyzer(BaseAnalyzer):
    """关联分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        fields = params.get("fields", self.config.get("dataSource", {}).get("fields", []))
        sub_method = params.get("subMethod", "auto")
        alpha = params.get("alpha", 0.05)

        df = self.df
        text_lines = []
        tables = []
        charts = []
        all_stats = {"sampleSize": len(df)}

        # 自动选择方法
        if sub_method == "auto":
            sub_method = self._auto_select(df, fields)

        text_lines.append(f"=== {self._method_label(sub_method)} ===\n")

        if sub_method == "chi_square":
            result = self._chi_square(df, fields[0], fields[1], alpha)
        elif len(fields) >= 3 and sub_method != "chi_square":
            # 多变量：相关系数矩阵
            numeric_fields = [f for f in fields if pd.api.types.is_numeric_dtype(df[f])]
            result = self._correlation_matrix(df, numeric_fields, sub_method, alpha)
        else:
            # 双变量
            col1, col2 = fields[0], fields[1]
            result = self._pairwise(df, col1, col2, sub_method, alpha)

        text_lines.append(result.get("text", ""))
        tables.extend(result.get("tables", []))
        charts.extend(result.get("charts", []))
        all_stats.update(result.get("stats", {}))

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _auto_select(self, df, fields: list[str]) -> str:
        if len(fields) < 2:
            return "pearson"
        col1, col2 = fields[0], fields[1]
        is_num1 = pd.api.types.is_numeric_dtype(df[col1])
        is_num2 = pd.api.types.is_numeric_dtype(df[col2])
        if is_num1 and is_num2:
            # 正态性检验
            s1, s2 = df[col1].dropna(), df[col2].dropna()
            if len(s1) >= 3 and len(s2) >= 3:
                _, p1 = stats.shapiro(s1)
                if p1 < 0.05:
                    return "spearman"
            return "pearson"
        return "chi_square"

    def _pairwise(self, df, col1: str, col2: str, method: str, alpha: float) -> dict:
        x, y = df[col1].dropna(), df[col2].dropna()
        # 对齐
        common_idx = x.index.intersection(y.index)
        x, y = x.loc[common_idx], y.loc[common_idx]
        n = len(x)

        if method == "pearson":
            r, p = stats.pearsonr(x, y)
            ci = self._pearson_ci(r, n)
            sig = self._sig_mark(p, alpha)
            text = f"Pearson r({n-2}) = {r:.4f}, p = {p:.4f} {sig}\n95% CI: [{ci[0]:.4f}, {ci[1]:.4f}]"
            rows = [["Pearson r", f"{r:.4f}"], ["p-value", f"{p:.4f}"], ["95% CI", f"[{ci[0]:.4f}, {ci[1]:.4f}]"], ["N", str(n)]]
            stats_out = {"r": r, "p_value": p, "ci_95": ci, "N": n}
        elif method == "spearman":
            rho, p = stats.spearmanr(x, y)
            sig = self._sig_mark(p, alpha)
            text = f"Spearman ρ = {rho:.4f}, p = {p:.4f} {sig}"
            rows = [["Spearman ρ", f"{rho:.4f}"], ["p-value", f"{p:.4f}"], ["N", str(n)]]
            stats_out = {"rho": rho, "p_value": p, "N": n}
        elif method == "kendall":
            tau, p = stats.kendalltau(x, y)
            sig = self._sig_mark(p, alpha)
            text = f"Kendall τ = {tau:.4f}, p = {p:.4f} {sig}"
            rows = [["Kendall τ", f"{tau:.4f}"], ["p-value", f"{p:.4f}"], ["N", str(n)]]
            stats_out = {"tau": tau, "p_value": p, "N": n}
        else:
            return {"text": f"Unknown method: {method}", "tables": [], "charts": [], "stats": {}}

        return {"text": text, "tables": [{"title": self._method_label(method), "headers": ["统计量", "值"], "rows": rows}], "charts": [], "stats": stats_out}

    def _chi_square(self, df, col1: str, col2: str, alpha: float) -> dict:
        import pandas as pd
        crosstab = pd.crosstab(df[col1], df[col2])
        chi2, p, dof, expected = stats.chi2_contingency(crosstab)
        sig = self._sig_mark(p, alpha)
        text = f"卡方独立性检验: χ²({dof}) = {chi2:.4f}, p = {p:.4f} {sig}\n\n列联表:\n{str(crosstab)}"
        return {"text": text, "tables": [{"title": "卡方检验", "headers": ["统计量", "值"], "rows": [["χ²", f"{chi2:.4f}"], ["df", str(dof)], ["p-value", f"{p:.4f}"]]}], "charts": [], "stats": {"chi2": chi2, "p_value": p, "df": dof}}

    def _correlation_matrix(self, df, fields: list[str], method: str, alpha: float) -> dict:
        import pandas as pd
        corr = df[fields].corr(method=method if method != "kendall" else "kendall")
        charts_out = []

        # 热力图
        fig, ax = plt.subplots(figsize=(max(8, len(fields) * 1.2), max(6, len(fields) * 1.0)))
        try:
            import seaborn as sns
            sns.heatmap(corr, annot=True, fmt=".3f", cmap="RdBu_r", center=0, vmin=-1, vmax=1, ax=ax, square=True)
            ax.set_title(f"{self._method_label(method)} Correlation Matrix")
        except ImportError:
            pass
        chart_path = self._save_chart(fig, f"correlation-matrix-{method}")
        charts_out.append(chart_path)

        # 散点图矩阵 (Pair Plot) — 展示所有变量两两关系
        if len(fields) >= 2:
            try:
                n = len(fields)
                fig2, axes = plt.subplots(n, n, figsize=(n * 3, n * 3))
                for i in range(n):
                    for j in range(n):
                        ax = axes[i][j] if n > 1 else axes
                        if i == j:
                            ax.hist(df[fields[i]].dropna(), bins=20, alpha=0.7, color="steelblue")
                            ax.set_xlabel("")
                            ax.set_ylabel("")
                        else:
                            ax.scatter(df[fields[j]], df[fields[i]], alpha=0.5, s=8)
                    if n > 1:
                        axes[i][0].set_ylabel(fields[i], fontsize=10)
                        axes[n-1][i].set_xlabel(fields[i], fontsize=10)
                fig2.suptitle(f"{self._method_label(method)} Pair Plot", fontsize=14)
                fig2.tight_layout()
                chart_path2 = self._save_chart(fig2, f"correlation-pairplot-{method}")
                charts_out.append(chart_path2)
            except Exception:
                pass

        return {"text": f"{self._method_label(method)} 相关系数矩阵:\n{corr.to_string()}", "tables": [{"title": "相关系数矩阵", "headers": [""] + list(corr.columns), "rows": [[idx] + [f"{v:.3f}" for v in row] for idx, row in corr.iterrows()]}], "charts": charts_out, "stats": {}}

    @staticmethod
    def _pearson_ci(r: float, n: int) -> tuple:
        if n <= 3 or abs(r) >= 1: return (r, r)
        z = np.arctanh(r)
        se = 1 / np.sqrt(n - 3)
        z_crit = norm.ppf(0.975)
        return (float(np.tanh(z - z_crit * se)), float(np.tanh(z + z_crit * se)))

    @staticmethod
    def _sig_mark(p: float, alpha: float) -> str:
        if p < 0.001: return "***"
        if p < 0.01: return "**"
        if p < 0.05: return "*"
        if p < 0.1: return "."
        return "ns"

    @staticmethod
    def _method_label(m: str) -> str:
        return {"pearson": "Pearson 相关系数", "spearman": "Spearman 秩相关", "kendall": "Kendall τ", "chi_square": "卡方独立性检验"}.get(m, m)

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe_name = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe_name}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)


import pandas as pd
