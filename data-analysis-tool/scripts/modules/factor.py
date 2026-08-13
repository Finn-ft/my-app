"""数据分析 Skill — 因子分析模块

探索性因子分析（EFA），基于 sklearn.decomposition.FactorAnalysis。
输出因子载荷矩阵、方差解释率、因子得分（可保存为派生列用于后续分析）。
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy.stats import chi2 as chi2_dist
from sklearn.decomposition import FactorAnalysis
from sklearn.preprocessing import StandardScaler
from modules.base import BaseAnalyzer


class FactorAnalyzer(BaseAnalyzer):
    """探索性因子分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        fields = params.get("fields", ds.get("fields", []))
        n_factors = int(params.get("n_factors", 3))

        df = self.df

        # 字段校验
        if len(fields) < 2:
            return {"text": "因子分析需要至少 2 个参与字段", "tables": [], "charts": [], "stats": {}}

        # NaN 对齐：用 valid_mask 保证因子得分长度 = DataFrame 长度
        valid_mask = df[fields].notna().all(axis=1)
        X_full = df.loc[valid_mask, fields].values
        n_valid = len(X_full)

        if n_valid < 5:
            return {"text": f"有效样本量不足 ({n_valid})，因子分析至少需要 5 个样本", "tables": [], "charts": [], "stats": {}}

        if n_factors > len(fields):
            n_factors = min(len(fields), n_valid)
            self.warnings.append(f"因子数已自动调整为 {n_factors}（不超过字段数）")
        if n_factors < 1:
            n_factors = 1

        # 标准化 + 因子分析
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_full)

        # Bartlett's test of sphericity + KMO
        bartlett_chi2 = None
        bartlett_p = None
        kmo = None
        if n_valid > len(fields):
            try:
                # 相关矩阵
                corr = np.corrcoef(X_scaled.T)
                det_corr = np.linalg.det(corr)
                if det_corr > 0:
                    n = n_valid
                    p = len(fields)
                    chi2_val = -(n - 1 - (2 * p + 5) / 6) * np.log(det_corr)
                    bartlett_df = p * (p - 1) / 2
                    bartlett_chi2 = float(chi2_val)
                    bartlett_p = float(1.0 - chi2_dist.cdf(chi2_val, bartlett_df))
                # KMO
                inv_corr = np.linalg.inv(corr)
                r_sq = 0.0
                p_sq = 0.0
                for i in range(len(fields)):
                    for j in range(len(fields)):
                        if i != j:
                            r_sq += corr[i, j] ** 2
                            p_sq += (-inv_corr[i, j] / np.sqrt(inv_corr[i, i] * inv_corr[j, j])) ** 2
                if r_sq + p_sq > 0:
                    kmo = float(r_sq / (r_sq + p_sq))
            except Exception as e:
                self.warnings.append(f"Bartlett/KMO 检验执行失败: {e}")

        fa = FactorAnalysis(n_components=n_factors, random_state=42)
        fa.fit(X_scaled)
        scores_full = fa.transform(X_scaled)  # shape: (n_valid, n_factors)

        # ===== 构建文本输出 =====
        text = f"探索性因子分析 (EFA) — {n_factors} 因子:\n"
        text += f"参与字段: {', '.join(fields[:10])}"
        if len(fields) > 10:
            text += f" ... 等 {len(fields)} 个字段"
        text += f"\n有效样本量: {n_valid}\n"

        # 方差解释
        factor_var = np.var(scores_full, axis=0, ddof=1)
        total_var = np.sum(factor_var)
        ratio = factor_var / total_var
        cumsum = np.cumsum(ratio)

        text += f"\n{'Factor':<10} {'Variance':<14} {'Proportion':<14} {'Cumulative':<14}\n"
        for i in range(n_factors):
            text += f"Factor{i+1:<5} {factor_var[i]:<14.4f} {ratio[i]*100:<14.2f} {cumsum[i]*100:<14.2f}\n"

        # 载荷矩阵
        loadings = fa.components_.T  # shape: (n_variables, n_factors)
        text += "\n因子载荷矩阵 (Factor Loadings):\n"
        text += f"{'Variable':<14} " + " ".join(f"Factor{i+1:<12}" for i in range(n_factors)) + "\n"
        for i, field in enumerate(fields):
            text += f"{field:<14} " + " ".join(f"{loadings[i, j]:<12.4f}" for j in range(n_factors)) + "\n"

        # ===== 构建表格 =====
        # 方差解释表
        var_rows = [[f"Factor{i+1}", f"{factor_var[i]:.4f}", f"{ratio[i]*100:.2f}%",
                     f"{cumsum[i]*100:.2f}%"] for i in range(n_factors)]
        tables = [{"title": "方差解释", "headers": ["因子", "方差", "解释率", "累计解释率"],
                   "rows": var_rows}]

        # 载荷矩阵表
        load_rows = [[fields[i]] + [f"{loadings[i, j]:.4f}" for j in range(n_factors)]
                     for i in range(len(fields))]
        tables.append({"title": "因子载荷矩阵", "headers": ["变量"] + [f"Factor{i+1}" for i in range(n_factors)],
                        "rows": load_rows})

        # ===== 图表：方差解释碎石图 =====
        fig, ax = plt.subplots(figsize=(10, 6))
        comps = range(1, n_factors + 1)
        bars = ax.bar(comps, ratio * 100, alpha=0.8, color="steelblue", label="个体解释率")
        line = ax.plot(comps, cumsum * 100, "r-o", linewidth=2, markersize=8, label="累计解释率")
        for i, (v, cv) in enumerate(zip(ratio, cumsum)):
            ax.text(i + 1, v * 100 + 1.5, f"{v*100:.1f}%", ha="center", fontsize=9)
        ax.set_xlabel("因子")
        ax.set_ylabel("方差解释率 (%)")
        ax.set_title(f"因子分析碎石图 ({n_factors} 因子)")
        ax.set_xticks(comps)
        ax.legend(loc="center right")
        chart_path = self._save_chart(fig, "factor-scree-碎石图")
        charts = [chart_path]

        # 载荷热力图（前两个因子）
        if n_factors >= 2 and len(fields) >= 2:
            fig2, ax2 = plt.subplots(figsize=(max(8, len(fields) * 0.6), max(6, n_factors * 1.2)))
            im = ax2.imshow(loadings, cmap="RdBu_r", aspect="auto", vmin=-1, vmax=1)
            ax2.set_xticks(range(n_factors))
            ax2.set_xticklabels([f"Factor{i+1}" for i in range(n_factors)])
            ax2.set_yticks(range(len(fields)))
            ax2.set_yticklabels(fields, fontsize=9)
            for i in range(len(fields)):
                for j in range(n_factors):
                    ax2.text(j, i, f"{loadings[i, j]:.2f}", ha="center", va="center",
                             fontsize=8, color="white" if abs(loadings[i, j]) > 0.5 else "black")
            ax2.set_title("因子载荷热力图")
            plt.colorbar(im, ax=ax2, label="Loading")
            chart_path2 = self._save_chart(fig2, "factor-loadings-heatmap")
            charts.append(chart_path2)

        # ===== 构建派生列（因子得分） =====
        derived_columns = {}
        for i in range(n_factors):
            # 填充 NaN 到无效行
            full_scores = np.full(len(df), np.nan)
            full_scores[valid_mask.values] = scores_full[:, i]
            derived_columns[f"Factor{i+1}"] = {
                "data": full_scores.tolist(),
                "origin": f"factor:n{n_factors}",
                "type": "factor_score"
            }

        # ===== 构建 stats =====
        stats = {
            "n_factors": n_factors,
            "n_variables": len(fields),
            "bartlett_chi2": bartlett_chi2,
            "bartlett_p": bartlett_p,
            "kmo": kmo,
            "explained_variance": factor_var.tolist(),
            "explained_variance_ratio": ratio.tolist(),
            "loadings": loadings.tolist(),
            "_derived_columns": derived_columns
        }

        return {"text": text, "tables": tables, "charts": charts, "stats": stats}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        path = chart_dir / f"{name.replace(' ', '_')}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
