"""数据分析 Skill — 自动数据画像模块

一键生成数据质量报告：分布直方图、相关性热力图、缺失值总览。
"""

import numpy as np
import pandas as pd
from scipy import stats
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class ProfilingAnalyzer(BaseAnalyzer):
    """自动数据画像分析器。"""

    def analyze(self) -> dict:
        ds = self.config.get("dataSource", {})
        params = self.config.get("method", {}).get("params", {})
        fields = params.get("fields", ds.get("fields", []))
        df = self.df

        text_lines = ["=== 数据画像报告 ===\n"]
        text_lines.append(f"总行数: {len(df)}, 总列数: {len(df.columns)}")
        text_lines.append(f"缺失值总计: {df.isna().sum().sum()} 个")
        text_lines.append(f"重复行: {df.duplicated().sum()} 行\n")
        tables = []
        charts = []
        all_stats = {"sampleSize": len(df)}

        # ── 字段概览表 ──
        field_rows = []
        numeric_fields = []
        for col in df.columns:
            s = df[col]
            missing = int(s.isna().sum())
            unique = int(s.nunique())
            if pd.api.types.is_numeric_dtype(s):
                num_data = s.dropna()
                field_rows.append([str(col), "数值", str(len(num_data)), str(missing),
                                   f"{num_data.mean():.2f}" if len(num_data) > 0 else "-",
                                   f"{num_data.std():.2f}" if len(num_data) > 0 else "-",
                                   str(unique)])
                numeric_fields.append(str(col))
            else:
                field_rows.append([str(col), "分类", str(len(s.dropna())), str(missing),
                                   "-", "-", str(unique)])

        tables.append({"title": "字段概览", "headers": ["字段", "类型", "有效值", "缺失", "均值", "标准差", "唯一值数"],
                       "rows": field_rows})

        # ── 直方图（每个数值字段） ──
        for col in numeric_fields[:6]:  # 最多 6 个直方图
            try:
                data = df[col].dropna().values
                if len(data) < 2:
                    continue
                fig, ax = plt.subplots(figsize=(8, 4))
                ax.hist(data, bins=min(30, len(data) // 3), color="steelblue", edgecolor="white", alpha=0.8)
                ax.set_xlabel(col)
                ax.set_ylabel("频数")
                ax.set_title(f"分布直方图: {col}")
                chart_path = self._save_chart(fig, f"profile-hist-{col}")
                charts.append(chart_path)
            except Exception:
                pass

        # ── 相关性热力图 ──
        if len(numeric_fields) >= 2:
            try:
                corr = df[numeric_fields[:10]].corr()
                fig, ax = plt.subplots(figsize=(max(8, len(corr.columns) * 0.8),
                                                max(6, len(corr.columns) * 0.7)))
                im = ax.imshow(corr, cmap="RdBu_r", aspect="auto", vmin=-1, vmax=1)
                ax.set_xticks(range(len(corr.columns)))
                ax.set_xticklabels(corr.columns, rotation=45, ha="right", fontsize=9)
                ax.set_yticks(range(len(corr.columns)))
                ax.set_yticklabels(corr.columns, fontsize=9)
                for i in range(len(corr.columns)):
                    for j in range(len(corr.columns)):
                        ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center",
                                fontsize=7, color="white" if abs(corr.iloc[i, j]) > 0.5 else "black")
                ax.set_title("相关性矩阵")
                plt.colorbar(im, ax=ax, label="r")
                chart_path = self._save_chart(fig, "profile-correlation-heatmap")
                charts.append(chart_path)

                # 相关性表
                corr_rows = []
                cols = list(corr.columns)
                corr_rows.append(["字段"] + cols)
                for i, c1 in enumerate(cols):
                    corr_rows.append([c1] + [f"{corr.iloc[i, j]:.3f}" for j in range(len(cols))])
                tables.append({"title": "相关性矩阵", "headers": corr_rows[0], "rows": corr_rows[1:]})
            except Exception:
                pass

        # ── 缺失值总览 ──
        missing_cols = [(col, int(df[col].isna().sum())) for col in df.columns if df[col].isna().sum() > 0]
        if missing_cols:
            missing_cols.sort(key=lambda x: -x[1])
            mis_rows = [[c, str(n), f"{n/len(df)*100:.1f}%"] for c, n in missing_cols]
            tables.append({"title": "缺失值总览", "headers": ["字段", "缺失数", "缺失率"], "rows": mis_rows})
            text_lines.append(f"含缺失字段: {len(missing_cols)} 个")
        else:
            text_lines.append("无缺失值")

        text_lines.append(f"\n数值字段: {len(numeric_fields)} 个")
        text_lines.append(f"分类字段: {len(df.columns) - len(numeric_fields)} 个")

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
