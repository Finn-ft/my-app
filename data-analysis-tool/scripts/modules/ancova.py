"""数据分析 Skill — 协方差分析 (ANCOVA) 模块
控制协变量后比较组间差异：调整均值、F检验、效应量 η²p
"""
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import pandas as pd
import statsmodels.api as sm
from statsmodels.formula.api import ols
from statsmodels.stats.anova import anova_lm
from modules.base import BaseAnalyzer


class AncovaAnalyzer(BaseAnalyzer):
    """协方差分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        dep_var = params.get("dependentVar", "")       # 因变量
        group_field = params.get("groupField", "")       # 分组因素
        covariate = params.get("covariate", "")          # 协变量

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {}

        if not dep_var or not group_field or not covariate:
            # 尝试从 independentVars 中取协变量
            indep = params.get("independentVars", [])
            if indep and dep_var and group_field:
                covariate = indep[0]

        if not dep_var or not group_field:
            return {"text": "请选择因变量（连续）、分组变量（分类）和协变量（连续）", "tables": [], "charts": [], "stats": {}}

        if not covariate:
            return {"text": "请选择协变量字段", "tables": [], "charts": [], "stats": {}}

        for c in [dep_var, group_field, covariate]:
            if c not in df.columns:
                return {"text": f"字段「{c}」不存在", "tables": [], "charts": [], "stats": {}}

        sub = df[[dep_var, group_field, covariate]].dropna()
        if len(sub) < 15:
            return {"text": f"有效样本量过小 (N={len(sub)})", "tables": [], "charts": [], "stats": {}}

        # 检查分组数量
        groups = sub[group_field].unique()
        if len(groups) < 2:
            return {"text": f"分组变量至少需要 2 个类别，当前仅 {len(groups)} 个", "tables": [], "charts": [], "stats": {}}

        try:
            # 用 statsmodels ols 做 ANCOVA
            # 需要安全地处理列名（不含特殊字符）
            safe_dv = "dv"
            safe_group = "grp"
            safe_cov = "cov"

            df_model = sub.copy()
            df_model.columns = [safe_dv, safe_group, safe_cov]
            df_model[safe_group] = df_model[safe_group].astype(str)

            formula = f"{safe_dv} ~ C({safe_group}) + {safe_cov}"
            model = ols(formula, data=df_model).fit()
            anova_table = anova_lm(model, typ=2)

            text_lines.append("=== 协方差分析 (ANCOVA) ===")
            text_lines.append(f"因变量: {dep_var}")
            text_lines.append(f"分组因素: {group_field} (类别数: {len(groups)})")
            text_lines.append(f"协变量: {covariate}")
            text_lines.append(f"有效样本: {len(sub)}")
            text_lines.append("")

            # ANOVA 表
            anova_rows = []
            for factor, row in anova_table.iterrows():
                f_val = row.get("F", np.nan)
                p_val = row.get("PR(>F)", np.nan)
                ss = row.get("sum_sq", 0)
                df_val = row.get("df", 0)
                eta_sq = ss / (ss + anova_table.loc["Residual", "sum_sq"]) if "Residual" in anova_table.index and ss > 0 else 0

                factor_name = {"C(grp)": group_field, "cov": covariate, "Residual": "残差"}.get(factor, str(factor))
                sig = ""
                if not np.isnan(p_val):
                    sig = "***" if p_val < 0.001 else "**" if p_val < 0.01 else "*" if p_val < 0.05 else ""
                anova_rows.append([factor_name, f"{ss:.2f}", str(int(df_val)), f"{f_val:.2f}" if not np.isnan(f_val) else "-", f"{p_val:.4f}" if not np.isnan(p_val) else "-", f"{eta_sq:.3f}", sig])

            tables.append({"title": "ANCOVA 表 (Type II)", "headers": ["来源", "平方和", "df", "F", "p", "η²p", "显著性"], "rows": anova_rows})

            # 调整均值
            grand_mean_cov = df_model[safe_cov].mean()
            adj_means = []
            for g in sorted(df_model[safe_group].unique()):
                g_data = df_model[df_model[safe_group] == g]
                mean_dv = g_data[safe_dv].mean()
                mean_cov = g_data[safe_cov].mean()
                # 调整均值 = 未调整均值 - 系数 * (组均值 - 总均值)
                coef_cov = model.params.get(safe_cov, 0)
                adj_mean = mean_dv - coef_cov * (mean_cov - grand_mean_cov)
                adj_means.append([str(g), str(len(g_data)), f"{mean_dv:.3f}", f"{adj_mean:.3f}"])

            tables.append({"title": "各组调整均值", "headers": ["分组", "n", "原始均值", "调整均值"], "rows": adj_means})

            # 提取 p 值
            if f"C({safe_group})" in anova_table.index:
                p_group = anova_table.loc[f"C({safe_group})", "PR(>F)"]
                all_stats["group_p_value"] = p_group
            if safe_cov in anova_table.index:
                p_cov = anova_table.loc[safe_cov, "PR(>F)"]
                all_stats["covariate_p_value"] = p_cov

            all_stats["sampleSize"] = len(sub)
            all_stats["r_squared"] = model.rsquared

        except Exception as e:
            return {"text": f"ANCOVA 分析失败: {str(e)[:200]}", "tables": [], "charts": [], "stats": {}}

        # 分组-协变量散点图
        try:
            fig, ax = plt.subplots(figsize=(8, 5))
            colors = plt.cm.Set2(np.linspace(0, 1, len(groups)))
            for i, g in enumerate(sorted(df_model[safe_group].unique())):
                gd = df_model[df_model[safe_group] == g]
                ax.scatter(gd[safe_cov], gd[safe_dv], c=[colors[i]], label=str(g), alpha=0.7, edgecolors="k", s=50)
            ax.set_xlabel(covariate)
            ax.set_ylabel(dep_var)
            ax.set_title(f"ANCOVA: {dep_var} ~ {group_field} + {covariate}")
            ax.legend(title=group_field)
            p = self._save_chart(fig, f"ancova-{dep_var}")
            charts_.append(p)
        except Exception:
            pass

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
