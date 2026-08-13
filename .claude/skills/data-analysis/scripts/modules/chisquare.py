"""数据分析 Skill — 卡方检验模块
支持：独立性检验、拟合优度检验
输出：列联表、χ²值、p值、Cramér V效应量
"""
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import pandas as pd
from modules.base import BaseAnalyzer

class ChiSquareAnalyzer(BaseAnalyzer):
    """卡方检验分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        fields = params.get("fields", ds.get("fields", []))
        sub_method = params.get("subMethod", "independence")
        df = self.df

        text_lines = []
        tables = []
        charts = []
        all_stats = {}

        if sub_method == "independence" and len(fields) >= 2:
            result = self._independence_test(df, fields)
        elif sub_method == "goodness_of_fit" and len(fields) >= 1:
            result = self._goodness_of_fit(df, fields)
        else:
            if len(fields) < 2:
                return {"text": "独立性检验需要至少 2 个分类字段", "tables": [], "charts": [], "stats": {}}
            result = self._independence_test(df, fields)

        text_lines = result.get("text", [])
        tables = result.get("tables", [])
        charts = result.get("charts", [])
        all_stats = result.get("stats", {"sampleSize": len(df)})

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _independence_test(self, df, fields):
        """独立性检验：两个分类变量是否相关"""
        f1, f2 = fields[0], fields[1]
        text, tables, charts_ = [], [], []
        stats_out = {"sampleSize": len(df)}

        # 列联表
        ctab = pd.crosstab(df[f1], df[f2], margins=True, margins_name="合计")
        chi2, p, dof, expected = stats.chi2_contingency(
            pd.crosstab(df[f1], df[f2])
        )
        n = len(df)
        min_dim = min(ctab.shape[0] - 1, ctab.shape[1] - 1)  # 不含 margins
        cramer_v = np.sqrt(chi2 / (n * min_dim)) if min_dim > 0 and n > 0 else 0

        text.append("=== 卡方独立性检验 ===")
        text.append(f"检验变量: {f1} × {f2}")
        text.append(f"χ² = {chi2:.4f}, df = {dof}, p = {p:.6f}")
        star = "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"
        text.append(f"显著性: {star}")
        text.append(f"效应量 Cramér V = {cramer_v:.4f}")
        if p < 0.05:
            text.append("结论: 两个变量之间存在显著关联")
        else:
            text.append("结论: 未发现显著关联")

        # 列联表输出
        headers = [f"{f1} \\ {f2}"] + [str(c) for c in ctab.columns]
        rows = []
        for idx, row in ctab.iterrows():
            rows.append([str(idx)] + [str(int(v)) if not pd.isna(v) else "" for v in row.values])
        tables.append({"title": f"列联表: {f1} × {f2}", "headers": headers, "rows": rows})

        stats_out["chi2"] = chi2
        stats_out["p_value"] = p
        stats_out["df"] = dof
        stats_out["cramer_v"] = cramer_v

        # 堆叠条形图
        try:
            inner = pd.crosstab(df[f1], df[f2])
            fig, ax = plt.subplots(figsize=(8, 5))
            inner.plot(kind="bar", stacked=True, ax=ax, colormap="Set2")
            ax.set_title(f"卡方独立性检验: {f1} × {f2}")
            ax.set_ylabel("频数")
            ax.legend(title=f2)
            p = self._save_chart(fig, f"chisq-{f1}-{f2}")
            charts_.append(p)
        except Exception:
            pass

        return {"text": text, "tables": tables, "charts": charts_, "stats": stats_out}

    def _goodness_of_fit(self, df, fields):
        """拟合优度检验"""
        f = fields[0]
        text, tables, charts_ = [], [], []
        counts = df[f].value_counts()
        # 默认假设等概率分布
        observed = counts.values
        expected_prop = np.ones(len(counts)) / len(counts)
        chi2, p = stats.chisquare(f_obs=observed, f_exp=expected_prop * observed.sum())

        text.append("=== 卡方拟合优度检验 ===")
        text.append(f"检验变量: {f}")
        text.append(f"χ² = {chi2:.4f}, p = {p:.6f}")
        star = "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"
        text.append(f"显著性: {star}")
        text.append("结论: " + ("各类别比例不相等" if p < 0.05 else "各类别比例无显著差异"))

        rows = []
        for cat, obs in counts.items():
            exp = expected_prop[len(rows)] * observed.sum() if len(rows) < len(expected_prop) else 0
            rows.append([str(cat), str(int(obs)), f"{exp:.1f}"])
        tables.append({"title": f"拟合优度: {f}", "headers": ["类别", "观测频数", "期望频数"], "rows": rows})

        return {"text": text, "tables": tables, "charts": charts_, "stats": {"chi2": chi2, "p_value": p, "sampleSize": len(df)}}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
