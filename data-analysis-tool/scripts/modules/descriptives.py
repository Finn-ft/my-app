"""数据分析 Skill — 描述统计模块

计算均值、中位数、标准差、方差、四分位数、偏度、峰度等 12 项统计指标。
支持多字段批量分析和分组统计。
"""

import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class DescriptiveAnalyzer(BaseAnalyzer):
    """描述统计分析器，支持单字段和多字段分析。"""

    def analyze(self) -> dict:
        ds = self.config.get("dataSource", {})
        params = self.config.get("method", {}).get("params", {})
        fields = params.get("fields", [])
        # 兼容旧版单字段 param
        if not fields:
            vf = params.get("valueField", ds.get("valueField", ""))
            if vf:
                fields = [vf]
        group_field = params.get("groupField", ds.get("groupField", ""))

        text_lines = []
        tables = []
        charts = []
        all_stats = {}
        df = self.df

        n_normal = 0

        for value_field in fields:
            if value_field not in df.columns:
                continue
            series = df[value_field].dropna()
            s = self._calc_stats(series)
            all_stats[value_field] = s

            # Shapiro-Wilk 正态性检验
            n = len(series)
            if n > 5000:
                all_stats[f"{value_field}_normality_p"] = "N>5000"
                all_stats[f"{value_field}_normality_w"] = "N>5000"
            elif n >= 3:
                try:
                    sw_w, sw_p = stats.shapiro(series)
                    all_stats[f"{value_field}_normality_p"] = float(sw_p)
                    all_stats[f"{value_field}_normality_w"] = float(sw_w)
                    if sw_p >= 0.05:
                        n_normal += 1
                except Exception:
                    all_stats[f"{value_field}_normality_p"] = None
                    all_stats[f"{value_field}_normality_w"] = None
            else:
                all_stats[f"{value_field}_normality_p"] = None
                all_stats[f"{value_field}_normality_w"] = None

            # 文本报告
            text_lines.append(f"\n=== {value_field} ===")
            text_lines.append(f"N={s['N']}, Mean={s['Mean']:.2f}, Median={s['Median']:.2f}, Std={s['Std']:.2f}")
            text_lines.append(f"Min={s['Min']:.2f}, Max={s['Max']:.2f}, Q1={s['Q1']:.2f}, Q3={s['Q3']:.2f}")
            text_lines.append(f"Skewness={s['Skewness']:.4f}, Kurtosis={s['Kurtosis']:.4f}")

            if group_field and group_field in df.columns:
                # 分组统计
                groups = df.groupby(group_field)[value_field]
                stats_rows = []
                for name, group in groups:
                    rs = self._calc_stats(group.dropna())
                    rs["分组"] = name
                    stats_rows.append(rs)
                if stats_rows:
                    all_stats[f"{value_field}_by_{group_field}"] = stats_rows
                    headers = ["分组", "N", "Mean", "Median", "Std", "Min", "Max", "Q1", "Q3", "Skew", "Kurt"]
                    rows = [[str(r["分组"]), str(r["N"]), f"{r['Mean']:.2f}", f"{r['Median']:.2f}",
                             f"{r['Std']:.2f}", f"{r['Min']:.2f}", f"{r['Max']:.2f}",
                             f"{r['Q1']:.2f}", f"{r['Q3']:.2f}", f"{r['Skewness']:.4f}", f"{r['Kurtosis']:.4f}"]
                            for r in stats_rows]
                    tables.append({"title": f"分组统计对比表（{value_field} by {group_field}）", "headers": headers, "rows": rows})

            # 直方图
            fig, ax = plt.subplots(figsize=(10, 6))
            ax.hist(series, bins="auto", edgecolor="white", alpha=0.8)
            ax.set_xlabel(value_field)
            ax.set_title(f"Distribution of {value_field}")
            charts.append(self._save_chart(fig, f"descriptive-{value_field}-hist"))

            # 箱线图
            fig2, ax2 = plt.subplots(figsize=(8, 6))
            bp = ax2.boxplot(series, vert=True, patch_artist=True, widths=0.5)
            for patch in bp['boxes']:
                patch.set_facecolor('#4f6ef7')
                patch.set_alpha(0.6)
            ax2.set_ylabel(value_field)
            ax2.set_title(f"Box Plot of {value_field}")
            ax2.set_xticklabels([value_field])
            charts.append(self._save_chart(fig2, f"descriptive-{value_field}-box"))

            # Q-Q 图
            if len(series) >= 5:
                fig3, ax3 = plt.subplots(figsize=(8, 6))
                stats.probplot(series, dist="norm", plot=ax3)
                ax3.set_title(f"Q-Q Plot of {value_field}")
                charts.append(self._save_chart(fig3, f"descriptive-{value_field}-qq"))

        # 汇总对比表（多字段时）
        if len(fields) > 1:
            headers = ["字段", "N", "Mean", "Median", "Std", "Min", "Max", "Skewness", "Kurtosis"]
            rows = []
            for f in fields:
                if f in all_stats:
                    r = all_stats[f]
                    rows.append([f, str(r["N"]), f"{r['Mean']:.2f}", f"{r['Median']:.2f}",
                                 f"{r['Std']:.2f}", f"{r['Min']:.2f}", f"{r['Max']:.2f}",
                                 f"{r['Skewness']:.4f}", f"{r['Kurtosis']:.4f}"])
            tables.insert(0, {"title": f"多字段描述统计汇总（{len(fields)} 个字段）", "headers": headers, "rows": rows})

        # Bartlett 方差齐性检验（多字段时）
        bartlett_p = None
        if len(fields) > 1:
            field_series = []
            for f in fields:
                if f in df.columns:
                    field_series.append(df[f].dropna())
            if len(field_series) > 1:
                try:
                    _, bartlett_p = stats.bartlett(*field_series)
                    bartlett_p = float(bartlett_p)
                except Exception:
                    bartlett_p = None

        sample_size = len(df)
        return {
            "text": "\n".join(text_lines),
            "tables": tables,
            "charts": charts,
            "stats": {"sampleSize": sample_size, "n_normal": n_normal, "bartlett_p": bartlett_p, **all_stats},
        }

    def _calc_stats(self, series: np.ndarray) -> dict:
        """计算单列全部 12 项统计指标。"""
        s = series.dropna() if hasattr(series, "dropna") else series
        s = s[~np.isnan(s)] if isinstance(s, np.ndarray) else s
        n = len(s)
        return {
            "N": n,
            "Mean": float(np.mean(s)) if n > 0 else 0,
            "Median": float(np.median(s)) if n > 0 else 0,
            "Std": float(np.std(s, ddof=1)) if n > 1 else 0,
            "Variance": float(np.var(s, ddof=1)) if n > 1 else 0,
            "Min": float(np.min(s)) if n > 0 else 0,
            "Max": float(np.max(s)) if n > 0 else 0,
            "Q1": float(np.percentile(s, 25)) if n > 0 else 0,
            "Q2": float(np.percentile(s, 50)) if n > 0 else 0,
            "Q3": float(np.percentile(s, 75)) if n > 0 else 0,
            "Skewness": float(stats.skew(s, bias=False)) if n > 2 else 0,
            "Kurtosis": float(stats.kurtosis(s, bias=False)) if n > 3 else 0,
            "Missing": int(np.isnan(series).sum()) if hasattr(series, "isna") else 0,
        }

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe_name = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe_name}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
