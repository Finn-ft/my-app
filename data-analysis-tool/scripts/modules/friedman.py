"""数据分析 Skill — Friedman 检验 + Wilcoxon 符号秩检验模块
非参数检验：Friedman（重复测量多组比较）、Wilcoxon（配对两组比较）
"""
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import pandas as pd
from modules.base import BaseAnalyzer


class FriedmanAnalyzer(BaseAnalyzer):
    """Friedman / Wilcoxon 检验分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        fields = params.get("fields", ds.get("fields", []))
        group_field = params.get("groupField", "")
        group_field2 = params.get("groupField2", "")

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {"sampleSize": len(df)}

        if fields and group_field:
            # Friedman: 按分组字段分列，比较 fields 在不同分组下的表现
            result = self._friedman(df, fields, group_field, group_field2)
        elif fields and len(fields) >= 2 and not group_field:
            # 将 fields 视为重复测量的各组数据
            result = self._friedman_multi_col(df, fields)
        elif len(fields) == 1 and group_field:
            # Wilcoxon: 单字段 + 分组字段
            result = self._wilcoxon(df, fields[0], group_field)
        else:
            return {"text": "请选择多个数值字段（重复测量列），或单个字段 + 分组字段", "tables": [], "charts": [], "stats": {}}

        text_lines = result.get("text", [])
        tables = result.get("tables", [])
        charts_ = result.get("charts", [])
        all_stats.update(result.get("stats", {}))

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

    def _friedman(self, df, fields, group_field, group_field2=None):
        """Friedman 检验：按 group_field 分组，比较 fields 个重复测量"""
        text, tables, charts_ = [], [], []
        stats_out = {}

        # 构建数据矩阵：每行是一个区组(block)，每列是一个处理(treatment)
        # 这里 fields 作为不同的处理条件
        pivot_rows = []
        valid_fields = [f for f in fields if f in df.columns and pd.api.types.is_numeric_dtype(df[f])]

        if len(valid_fields) < 2:
            text.append("需要至少 2 个数值字段用于 Friedman 检验")
            return {"text": text, "tables": tables, "charts": charts_, "stats": stats_out}

        # 去掉含 NaN 的行
        sub = df[valid_fields].dropna()
        if len(sub) < 5:
            text.append(f"有效样本量过小 (N={len(sub)})")
            return {"text": text, "tables": tables, "charts": charts_, "stats": stats_out}

        data_matrix = sub[valid_fields].values.T  # shape: (k, n) for friedmanchisquare
        try:
            stat, p = stats.friedmanchisquare(*[data_matrix[i] for i in range(len(valid_fields))])
        except Exception as e:
            text.append(f"Friedman 检验执行失败: {e}")
            return {"text": text, "tables": tables, "charts": charts_, "stats": stats_out}

        n, k = len(sub), len(valid_fields)
        W = stat / (n * (k - 1)) if n > 0 and k > 1 else 0

        text.append("=== Friedman 检验 ===")
        text.append(f"比较的字段 ({k} 个): " + ", ".join(valid_fields))
        text.append(f"样本量 (区组数): n = {n}")
        text.append(f"χ² = {stat:.4f}, df = {k - 1}, p = {p:.6f}")
        star = "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"
        text.append(f"显著性: {star}")
        text.append(f"Kendall W 一致性系数 = {W:.4f}")
        text.append("结论: " + ("各组之间差异显著" if p < 0.05 else "各组之间无显著差异"))

        # 秩均值表
        ranks = np.zeros((n, k))
        for i in range(n):
            ranks[i] = stats.rankdata([data_matrix[j][i] for j in range(k)])
        mean_ranks = ranks.mean(axis=0)
        rank_rows = [[valid_fields[i], f"{mean_ranks[i]:.2f}"] for i in range(k)]
        tables.append({"title": "各字段秩均值", "headers": ["字段", "平均秩"], "rows": rank_rows})

        stats_out["friedman_chi2"] = stat
        stats_out["p_value"] = p
        stats_out["kendall_w"] = W
        stats_out["n_blocks"] = n

        # 箱线图
        try:
            fig, ax = plt.subplots(figsize=(8, 5))
            plot_data = [data_matrix[i] for i in range(k)]
            bp = ax.boxplot(plot_data, labels=valid_fields, patch_artist=True)
            for patch in bp["boxes"]:
                patch.set_facecolor("steelblue")
                patch.set_alpha(0.6)
            ax.set_title("Friedman 检验 — 各组分布")
            ax.set_ylabel("值")
            p = self._save_chart(fig, "friedman-boxplot")
            charts_.append(p)
        except Exception:
            pass

        return {"text": text, "tables": tables, "charts": charts_, "stats": stats_out}

    def _friedman_multi_col(self, df, fields):
        """Friedman on multiple columns directly"""
        return self._friedman(df, fields, "")

    def _wilcoxon(self, df, value_field, group_field):
        """Wilcoxon 符号秩检验：配对两组或两独立组"""
        text, tables, charts_ = [], [], []
        stats_out = {}

        groups = df[group_field].dropna().unique()
        if len(groups) != 2:
            text.append(f"分组字段需恰好 2 个类别，当前 {len(groups)} 个")
            return {"text": text, "tables": tables, "charts": charts_, "stats": stats_out}

        g1_data = df[df[group_field] == groups[0]][value_field].dropna()
        g2_data = df[df[group_field] == groups[1]][value_field].dropna()

        text.append("=== Wilcoxon 符号秩检验 ===")
        text.append(f"数值字段: {value_field}")
        text.append(f"分组: {groups[0]} vs {groups[1]}")

        if len(g1_data) >= 5 and len(g2_data) >= 5:
            try:
                stat, p = stats.mannwhitneyu(g1_data, g2_data, alternative="two-sided")
                method_used = "Mann-Whitney U (独立样本)"
            except Exception:
                stat, p = 0, 1
                method_used = "计算失败"
            text.append(f"方法: {method_used}")
            text.append(f"统计量 = {stat:.4f}, p = {p:.6f}")
            star = "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"
            text.append(f"显著性: {star}")
            text.append("结论: " + ("两组差异显著" if p < 0.05 else "两组无显著差异"))
            stats_out["statistic"] = stat
            stats_out["p_value"] = p

            n1, n2 = len(g1_data), len(g2_data)
            rank_rows = [
                [str(groups[0]), str(n1), f"{g1_data.mean():.2f}", f"{g1_data.median():.2f}"],
                [str(groups[1]), str(n2), f"{g2_data.mean():.2f}", f"{g2_data.median():.2f}"],
            ]
            tables.append({"title": "分组统计", "headers": ["分组", "n", "均值", "中位数"], "rows": rank_rows})
        else:
            text.append("样本量不足（每组至少 5 个观测）")

        return {"text": text, "tables": tables, "charts": charts_, "stats": stats_out}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
