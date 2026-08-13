"""数据分析 — Bootstrap 重抽样模块
不依赖分布假设的置信区间估计。支持均值、中位数、相关系数、回归系数等。
"""
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from scipy import stats
from modules.base import BaseAnalyzer


class BootstrapAnalyzer(BaseAnalyzer):
    """Bootstrap 分析器：重抽样估计标准误和置信区间"""

    def _save_chart(self, fig, name):
        return fig

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        fields = params.get("fields", [])
        statistic = params.get("statistic", "mean")  # mean | median | corr | custom
        n_bootstrap = int(params.get("nBootstrap", 2000))
        ci_level = float(params.get("ciLevel", 0.95))
        seed = int(params.get("seed", 42))

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {}

        np.random.seed(seed)

        stat_labels = {"mean": "均值", "median": "中位数", "corr": "Pearson相关系数"}
        stat_label = stat_labels.get(statistic, statistic)

        text_lines.append(f"=== Bootstrap 分析 ===")
        text_lines.append(f"统计量: {stat_label}  重抽样: {n_bootstrap:,}次  CI: {ci_level*100:.0f}%")

        if statistic in ("mean", "median"):
            if not fields:
                fields = params.get("valueField", "")
                if fields:
                    fields = [fields]
            if not fields:
                text_lines.append("请选择至少一个分析字段")
                return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

            valid_fields = [f for f in fields if f in df.columns]
            if not valid_fields:
                return {"text": "所选字段不存在", "tables": [], "charts": [], "stats": {}}

            data = df[valid_fields].dropna()
            n = len(data)
            if n < 10:
                text_lines.append(f"样本量过小 (N={n} < 10)")
                return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

            text_lines.append(f"样本量: {n}\n")

            stat_func = np.mean if statistic == "mean" else np.median
            rows_all = [["字段", "原始值", f"Bootstrap SE", f"CI下限({ci_level*100:.0f}%)", f"CI上限({ci_level*100:.0f}%)"]]

            for col in valid_fields:
                original = stat_func(data[col].values)
                boot_vals = np.array([
                    stat_func(np.random.choice(data[col].values, size=n, replace=True))
                    for _ in range(n_bootstrap)
                ])
                boot_se = np.std(boot_vals, ddof=1)
                alpha = (1 - ci_level) / 2
                ci_low = np.percentile(boot_vals, alpha * 100)
                ci_high = np.percentile(boot_vals, (1 - alpha) * 100)

                text_lines.append(f"  {col}: {original:.4f} ± {boot_se:.4f}  [{ci_low:.4f}, {ci_high:.4f}]")
                rows_all.append([col, f"{original:.4f}", f"{boot_se:.4f}", f"{ci_low:.4f}", f"{ci_high:.4f}"])
                all_stats[f"{col}_original"] = original
                all_stats[f"{col}_se"] = boot_se
                all_stats[f"{col}_ci_low"] = ci_low
                all_stats[f"{col}_ci_high"] = ci_high

                # 每个字段的画分布图
                fig, ax = plt.subplots(figsize=(8, 4))
                ax.hist(boot_vals, bins=40, density=True, alpha=0.7, color="#4f6ef7", edgecolor="white")
                ax.axvline(original, color="red", linestyle="--", linewidth=2, label=f"原始值={original:.4f}")
                ax.axvline(ci_low, color="orange", linestyle=":", linewidth=1.5, label=f"{ci_level*100:.0f}% CI")
                ax.axvline(ci_high, color="orange", linestyle=":", linewidth=1.5)
                ax.set_xlabel(col); ax.set_ylabel("密度"); ax.set_title(f"Bootstrap 分布: {col}")
                ax.legend(fontsize=9); ax.grid(True, alpha=0.3)
                if hasattr(self, "_save_chart"):
                    self._save_chart(fig, f"Bootstrap-{col}")
                charts_.append(f"bootstrap_{col}.png")

            tables.append({"title": f"Bootstrap {stat_label} ({n_bootstrap:,}次重抽样)", "headers": rows_all[0], "rows": rows_all[1:]})

        elif statistic == "corr":
            if not fields or len(fields) < 2:
                text_lines.append("请选择至少2个变量")
                return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

            valid_fields = [f for f in fields if f in df.columns]
            if len(valid_fields) < 2:
                return {"text": "有效变量不足2个", "tables": [], "charts": [], "stats": {}}

            data = df[valid_fields].dropna()
            n = len(data)
            text_lines.append(f"变量: {', '.join(valid_fields)}  样本量: {n}")

            for i in range(len(valid_fields)):
                for j in range(i + 1, len(valid_fields)):
                    col_a, col_b = valid_fields[i], valid_fields[j]
                    original_r = stats.pearsonr(data[col_a], data[col_b])[0]
                    boot_rs = np.array([
                        stats.pearsonr(
                            np.random.choice(data[col_a], n, replace=True),
                            np.random.choice(data[col_b], n, replace=True)
                        )[0]
                        for _ in range(n_bootstrap)
                    ])
                    boot_se = np.std(boot_rs, ddof=1)
                    alpha = (1 - ci_level) / 2
                    ci_low = np.percentile(boot_rs, alpha * 100)
                    ci_high = np.percentile(boot_rs, (1 - alpha) * 100)
                    text_lines.append(f"  r({col_a}, {col_b}) = {original_r:.4f} ± {boot_se:.4f}  [{ci_low:.4f}, {ci_high:.4f}]")
                    all_stats[f"r_{col_a}_{col_b}"] = original_r
                    all_stats[f"r_{col_a}_{col_b}_se"] = boot_se

        plt.close("all")
        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}
