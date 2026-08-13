"""数据分析 Skill — 可视化模块

支持的图表类型：
  box       — 箱线图（查看分布和异常值）
  histogram — 直方图 + 密度曲线
  scatter   — 散点图矩阵（多变量关系）
  violin    — 小提琴图
  missing   — 缺失值热图
"""
import numpy as np
import matplotlib.pyplot as plt
try:
    import seaborn as sns
except ImportError:
    sns = None
from modules.base import BaseAnalyzer

CHART_LABELS = {
    "box": "箱线图", "histogram": "直方图+密度", "scatter": "散点图矩阵",
    "violin": "小提琴图", "missing": "缺失值热图",
}


class VisualizationAnalyzer(BaseAnalyzer):
    """可视化分析器 — 支持多种图表类型选择。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        chart_types = params.get("chartTypes", ["box", "histogram"])
        if not chart_types:
            raise ValueError("请至少选择一种图表类型")
        fields = params.get("fields", ds.get("fields", []))
        df = self.df

        if not fields:
            num_cols = df.select_dtypes(include=["number"]).columns.tolist()
            fields = num_cols[:10] if num_cols else list(df.columns[:10])

        charts = []
        text_lines = []
        all_stats = {"sampleSize": len(df), "fields_used": len(fields)}

        for ct in chart_types:
            try:
                if ct == "box":
                    charts.extend(self._boxplot(df, fields))
                elif ct == "histogram":
                    charts.extend(self._histogram(df, fields))
                elif ct == "scatter":
                    charts.extend(self._scatter_matrix(df, fields))
                elif ct == "violin":
                    charts.extend(self._violin(df, fields))
                elif ct == "missing":
                    charts.extend(self._missing_heatmap(df, fields))
            except Exception as e:
                self.warnings.append(f"{CHART_LABELS.get(ct, ct)} 生成失败: {str(e)[:80]}")

        if not charts:
            return {"text": "未生成任何图表，请检查数据", "tables": [], "charts": [], "stats": {}}

        for ct in chart_types:
            if ct in CHART_LABELS:
                text_lines.append(f"- {CHART_LABELS[ct]}：已生成")

        summary = {
            "text": "可视化分析完成，共生成 {} 张图表：\n{}".format(
                len(charts), "\n".join(text_lines)),
            "tables": [{"title": "字段概览", "headers": ["字段", "类型", "缺失数", "唯一值"],
                        "rows": [[f, str(df[f].dtype), int(df[f].isna().sum()),
                                  int(df[f].nunique())] for f in fields[:20]]}],
            "charts": charts,
            "stats": all_stats,
        }
        return summary

    # ── 各图表生成方法 ──

    def _boxplot(self, df, fields):
        """箱线图 — 每张最多 12 列，分多张图。"""
        num_fields = [f for f in fields if pd.api.types.is_numeric_dtype(df[f])]
        if not num_fields:
            return []
        charts = []
        chunk_size = 12
        for i in range(0, len(num_fields), chunk_size):
            chunk = num_fields[i:i + chunk_size]
            fig, ax = plt.subplots(figsize=(max(10, len(chunk) * 1.0), 6))
            df[chunk].boxplot(ax=ax, rot=45)
            ax.set_title(f"箱线图 ({i+1}-{min(i+chunk_size, len(num_fields))})")
            name = f"boxplot_{i//chunk_size+1}" if len(num_fields) > chunk_size else "boxplot"
            charts.append(self._save_chart(fig, name))
        return charts

    def _histogram(self, df, fields):
        """直方图 + 密度曲线 — 每行 3 列。"""
        num_fields = [f for f in fields if pd.api.types.is_numeric_dtype(df[f])]
        if not num_fields:
            return []
        charts = []
        batch = 6
        for start in range(0, len(num_fields), batch):
            chunk = num_fields[start:start + batch]
            n = len(chunk)
            cols = min(3, n)
            rows = (n + cols - 1) // cols
            fig, axes = plt.subplots(rows, cols, figsize=(cols * 5, rows * 3.5))
            axes = np.atleast_1d(axes).flatten()
            for idx, f in enumerate(chunk):
                ax = axes[idx]
                data = df[f].dropna()
                ax.hist(data, bins=min(30, len(data)//10+1), alpha=0.6,
                        color="steelblue", edgecolor="white", density=True)
                try:
                    if sns is not None:
                        sns.kdeplot(data, ax=ax, color="coral", linewidth=2)
                except Exception:
                    pass
                ax.set_title(f, fontsize=10)
                ax.set_xlabel("")
            for idx in range(n, len(axes)):
                axes[idx].set_visible(False)
            fig.tight_layout()
            name = f"histogram_{start//batch+1}" if len(num_fields) > batch else "histogram"
            charts.append(self._save_chart(fig, name))
        return charts

    def _scatter_matrix(self, df, fields):
        """散点图矩阵 — seaborn pairplot。最多 8 列防止过密。"""
        num_fields = [f for f in fields if pd.api.types.is_numeric_dtype(df[f])]
        if len(num_fields) < 2:
            return []
        if len(num_fields) > 8:
            num_fields = num_fields[:8]
            self.warnings.append("散点图矩阵最多 8 列，已自动截取")
        if sns is None:
            return []
        try:
            g = sns.pairplot(df[num_fields].dropna(), diag_kind="kde",
                             plot_kws={"alpha": 0.5, "s": 20})
            g.fig.suptitle("散点图矩阵", y=1.02)
            charts = [self._save_chart(g.fig, "scatter_matrix")]
            return charts
        except Exception:
            fig, ax = plt.subplots(figsize=(8, 6))
            ax.text(0.5, 0.5, "散点图矩阵生成失败\n请检查数据量是否过大",
                    ha="center", va="center", fontsize=14, color="gray")
            ax.set_axis_off()
            return [self._save_chart(fig, "scatter_matrix_error")]

    def _violin(self, df, fields):
        """小提琴图 — 每张最多 10 列。"""
        num_fields = [f for f in fields if pd.api.types.is_numeric_dtype(df[f])]
        if not num_fields:
            return []
        if len(num_fields) > 10:
            num_fields = num_fields[:10]
        fig, ax = plt.subplots(figsize=(max(8, len(num_fields) * 1.2), 6))
        data_for_plot = [df[f].dropna().values for f in num_fields]
        parts = ax.violinplot(data_for_plot, showmeans=True, showmedians=True)
        ax.set_xticks(range(1, len(num_fields) + 1))
        ax.set_xticklabels(num_fields, rotation=45, ha="right", fontsize=9)
        ax.set_title("小提琴图")
        fig.tight_layout()
        return [self._save_chart(fig, "violin")]

    def _missing_heatmap(self, df, fields):
        """缺失值热图 + 缺失率条形图。"""
        disp_fields = fields[:30] if len(fields) > 30 else fields
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, max(6, len(disp_fields) * 0.3)))

        # 缺失热图（采样前 100 行）
        sample = df[disp_fields].head(100)
        missing_mask = sample.isna()
        colors = ["#e8f5e9", "#c62828"]
        ax1.imshow(missing_mask.T, aspect="auto", cmap=plt.matplotlib.colors.ListedColormap(colors))
        ax1.set_yticks(range(len(disp_fields)))
        ax1.set_yticklabels(disp_fields, fontsize=8)
        ax1.set_title(f"缺失值热图（前 {min(100, len(df))} 行）")
        ax1.set_xlabel("行索引")

        # 缺失率条形图
        rates = [(f, df[f].isna().mean() * 100) for f in disp_fields]
        rates.sort(key=lambda x: x[1], reverse=True)
        names, pcts = zip(*rates) if rates else ([], [])
        colors_bar = ["#c62828" if p > 20 else "#f59e0b" if p > 5 else "#10b981" for p in pcts]
        ax2.barh(range(len(names)), pcts, color=colors_bar, alpha=0.8)
        ax2.set_yticks(range(len(names)))
        ax2.set_yticklabels(names, fontsize=8)
        ax2.set_xlabel("缺失率 (%)")
        ax2.set_title("字段缺失率")
        ax2.invert_yaxis()

        fig.tight_layout()
        return [self._save_chart(fig, "missing_heatmap")]

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        path = chart_dir / f"{name.replace(' ', '_')}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)


# 用于模块自检
import pandas as pd
