"""数据分析 Skill — 信度分析模块
Cronbach α 系数、逐项删除后的 α、项目统计量
"""
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import pandas as pd
from modules.base import BaseAnalyzer


class ReliabilityAnalyzer(BaseAnalyzer):
    """信度分析器（Cronbach α）。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        fields = params.get("fields", ds.get("fields", []))

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {"sampleSize": len(df)}

        valid_fields = [f for f in fields if f in df.columns and pd.api.types.is_numeric_dtype(df[f])]

        if len(valid_fields) < 2:
            text_lines.append("信度分析需要至少 2 个数值字段（量表题项）")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        sub = df[valid_fields].dropna()
        if len(sub) < 5:
            text_lines.append(f"有效样本量过小 (N={len(sub)})，信度分析结果不可靠")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        k = len(valid_fields)
        n = len(sub)
        X = sub.values

        # Cronbach α = (k / (k-1)) * (1 - sum(var_i) / var_total)
        item_vars = X.var(axis=0, ddof=1)
        total_var = X.sum(axis=1).var(ddof=1)
        sum_item_vars = item_vars.sum()

        if total_var > 0:
            alpha = (k / (k - 1)) * (1 - sum_item_vars / total_var)
        else:
            alpha = 0.0

        # 逐项删除后的 α
        alpha_if_deleted = []
        for i in range(k):
            cols = [j for j in range(k) if j != i]
            sub_vars = item_vars[cols]
            sub_total_var = X[:, cols].sum(axis=1).var(ddof=1)
            if sub_total_var > 0:
                a_del = ((k - 1) / (k - 2)) * (1 - sub_vars.sum() / sub_total_var) if k > 2 else 0
            else:
                a_del = 0.0
            alpha_if_deleted.append(a_del)

        # 项目-总体相关系数（修正后）
        total_scores = X.sum(axis=1)
        item_total_corr = []
        for i in range(k):
            total_without_i = X[:, [j for j in range(k) if j != i]].sum(axis=1)
            if total_without_i.std() > 0 and X[:, i].std() > 0:
                r = np.corrcoef(X[:, i], total_without_i)[0, 1]
            else:
                r = 0.0
            item_total_corr.append(r)

        text_lines.append("=== 信度分析 (Cronbach α) ===")
        text_lines.append(f"题项数: {k}, 有效样本: {n}")
        text_lines.append(f"Cronbach α = {alpha:.4f}")
        if alpha >= 0.9:
            text_lines.append("评价: 信度极好 (α ≥ 0.9)")
        elif alpha >= 0.8:
            text_lines.append("评价: 信度良好 (0.8 ≤ α < 0.9)")
        elif alpha >= 0.7:
            text_lines.append("评价: 信度可接受 (0.7 ≤ α < 0.8)")
        elif alpha >= 0.6:
            text_lines.append("评价: 信度偏低 (0.6 ≤ α < 0.7)，建议修订题项")
        else:
            text_lines.append("评价: 信度不足 (α < 0.6)，需重新设计量表")

        # 项目统计表
        item_rows = []
        means = X.mean(axis=0)
        stds = X.std(axis=0, ddof=1)
        for i in range(k):
            item_rows.append([
                valid_fields[i],
                f"{means[i]:.3f}",
                f"{stds[i]:.3f}",
                f"{item_total_corr[i]:.3f}",
                f"{alpha_if_deleted[i]:.4f}" if i < len(alpha_if_deleted) else "-",
            ])
        tables.append({
            "title": "项目统计量",
            "headers": ["题项", "均值", "标准差", "修正的项目-总体相关", "删除项后的 α"],
            "rows": item_rows,
        })

        # 汇总表
        tables.append({
            "title": "信度汇总",
            "headers": ["指标", "值"],
            "rows": [
                ["Cronbach α", f"{alpha:.4f}"],
                ["题项数", str(k)],
                ["有效样本", str(n)],
                ["标准化 α", f"{self._standardized_alpha(X):.4f}"],
            ],
        })

        all_stats["cronbach_alpha"] = alpha
        all_stats["n_items"] = k
        all_stats["n_valid"] = n

        # 相关热力图
        try:
            fig, ax = plt.subplots(figsize=(max(6, k * 0.6), max(5, k * 0.5)))
            corr = sub.corr()
            im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
            for r in range(k):
                for c in range(k):
                    ax.text(c, r, f"{corr.iloc[r, c]:.2f}", ha="center", va="center", fontsize=7)
            ax.set_xticks(range(k))
            ax.set_yticks(range(k))
            ax.set_xticklabels(valid_fields, rotation=45, ha="right", fontsize=8)
            ax.set_yticklabels(valid_fields, fontsize=8)
            ax.set_title("题项间相关系数矩阵")
            plt.colorbar(im, ax=ax)
            p = self._save_chart(fig, "reliability-corr")
            charts_.append(p)
        except Exception:
            pass

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

    @staticmethod
    def _standardized_alpha(X):
        """基于标准化变量（相关矩阵）的 α"""
        corr = np.corrcoef(X.T)
        k = X.shape[1]
        if k < 2:
            return 0.0
        eigenvalues = np.linalg.eigvalsh(corr)
        # 基于平均相关的方法
        r_mean = (corr.sum() - k) / (k * (k - 1)) if k > 1 else 0
        return k * r_mean / (1 + (k - 1) * r_mean) if r_mean > 0 else 0.0

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
