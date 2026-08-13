"""数据分析 Skill — 正态性与假设前提检查模块

对数值字段执行正态性检验（Shapiro-Wilk）、方差齐性检验（Levene），
生成 QQ 图，输出交通灯式汇总表，帮助用户在假设检验前判断参数方法是否适用。
"""

import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class NormalityAnalyzer(BaseAnalyzer):
    """正态性与假设前提检查分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        fields = params.get("fields", ds.get("fields", []))
        group_field = params.get("groupField", ds.get("groupField", ""))

        df = self.df
        text_lines = ["=== 假设检验前提检查 ===\n"]
        tables = []
        charts = []
        all_stats = {"sampleSize": len(df)}

        if not fields:
            return {"text": "请选择至少一个数值字段", "tables": [], "charts": [], "stats": {}}

        # ── 正态性检验（Shapiro-Wilk） ──
        normality_rows = []
        for field in fields:
            if field not in df.columns:
                continue
            data = df[field].dropna().values
            n = len(data)
            if n < 3:
                normality_rows.append([field, str(n), "-", "-", "-", "样本不足"])
                continue

            # Shapiro-Wilk
            w_stat, w_p = stats.shapiro(data) if n <= 5000 else (float("nan"), float("nan"))
            # 保存 Shapiro-Wilk 统计量到 stats
            if not np.isnan(w_stat):
                all_stats[f"{field}_shapiro_w"] = float(w_stat)
            if not np.isnan(w_p):
                all_stats[f"{field}_shapiro_p"] = float(w_p)
            # 偏度与峰度
            skew = float(stats.skew(data))
            kurt = float(stats.kurtosis(data))

            # 判断
            if n > 5000:
                verdict = "样本过大用KS"
            elif w_p >= 0.05:
                verdict = "正态 ✓"
            else:
                verdict = "非正态 ✗"

            normality_rows.append([
                field, str(n),
                "%.4f" % w_stat if not np.isnan(w_stat) else "N/A",
                "%.4f" % w_p if not np.isnan(w_p) else "N/A",
                "%.3f" % skew, "%.3f" % kurt, verdict
            ])

            # QQ 图
            try:
                fig, ax = plt.subplots(figsize=(6, 5))
                stats.probplot(data, dist="norm", plot=ax)
                ax.set_title(f"Q-Q Plot: {field}")
                chart_path = self._save_chart(fig, f"normality-qq-{field}")
                charts.append(chart_path)
            except Exception:
                pass

        n_headers = ["字段", "样本量", "W统计量", "p值", "偏度", "峰度", "判断"]
        tables.append({"title": "正态性检验 (Shapiro-Wilk)", "headers": n_headers, "rows": normality_rows})

        normal_count = sum(1 for r in normality_rows if "正态" in str(r[-1]))
        text_lines.append(f"正态性检验: {normal_count}/{len(normality_rows)} 个字段符合正态分布")

        # ── 方差齐性检验（Levene） ──
        if group_field and group_field in df.columns:
            levene_rows = []
            for field in fields:
                if field not in df.columns:
                    continue
                groups_data = []
                group_names = []
                for name, group in df.groupby(group_field):
                    vals = group[field].dropna().values
                    if len(vals) >= 2:
                        groups_data.append(vals)
                        group_names.append(str(name))

                if len(groups_data) < 2:
                    levene_rows.append([field, "-", "-", "分组不足"])
                    continue

                try:
                    l_stat, l_p = stats.levene(*groups_data)
                    # 保存 Levene 统计量到 stats
                    all_stats[f"{field}_levene_stat"] = float(l_stat)
                    all_stats[f"{field}_levene_p"] = float(l_p)
                    verdict = "齐性 ✓" if l_p >= 0.05 else "不齐 ✗"
                    levene_rows.append([field, "%.4f" % l_stat, "%.4f" % l_p, verdict])
                except Exception:
                    levene_rows.append([field, "-", "-", "计算失败"])

            if levene_rows:
                l_headers = ["字段", "Levene统计量", "p值", "判断"]
                tables.append({"title": f"方差齐性检验 (Levene) — 分组: {group_field}",
                               "headers": l_headers, "rows": levene_rows})
                homo_count = sum(1 for r in levene_rows if "齐性" in str(r[-1]))
                text_lines.append(f"方差齐性检验: {homo_count}/{len(levene_rows)} 个字段符合方差齐性")

        # ── has_normal: 任一字段 Shapiro p >= 0.05 即为 1，否则为 0 ──
        has_normal = 0
        for key, val in all_stats.items():
            if key.endswith("_shapiro_p") and isinstance(val, (int, float)) and val >= 0.05:
                has_normal = 1
                break
        all_stats["has_normal"] = has_normal

        # ── 汇总建议 ──
        text_lines.append("\n建议:")
        text_lines.append("- 正态 + 齐性 → 参数检验（t检验、ANOVA）")
        text_lines.append("- 正态不齐 → Welch t检验 或 非参数检验")
        text_lines.append("- 非正态 → Mann-Whitney U / Kruskal-Wallis")
        text_lines.append("- 大样本(>5000) → Kolmogorov-Smirnov 检验替代 Shapiro-Wilk")
        text_lines.append("\n标记说明: ✓ 前提满足 | ✗ 前提不满足")

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe_name = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe_name}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
