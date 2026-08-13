"""数据分析 — 逐步回归模块
前向选择 / 后向淘汰 / 双向逐步 — 基于 AIC/BIC/p-value 自动筛选变量
"""
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from scipy import stats
import statsmodels.api as sm
from modules.base import BaseAnalyzer


class StepwiseAnalyzer(BaseAnalyzer):
    """逐步回归分析器：前向/后向/双向"""

    def _save_chart(self, fig, name):
        return fig

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        dep_var = params.get("dependentVar", "")
        indep_vars = params.get("independentVars", [])
        direction = params.get("direction", "both")  # forward | backward | both
        criterion = params.get("criterion", "aic")    # aic | bic | pvalue
        p_threshold = float(params.get("pThreshold", 0.05))

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {}

        if not dep_var or not indep_vars:
            text_lines.append("请选择因变量和候选自变量")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        valid_indep = [v for v in indep_vars if v in df.columns and v != dep_var]
        if dep_var not in df.columns or not valid_indep:
            text_lines.append("所选字段不存在于数据中")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        sub = df[[dep_var] + valid_indep].dropna()
        if len(sub) < len(valid_indep) + 5:
            text_lines.append(f"样本量 ({len(sub)}) 不足，每变量至少需要5个样本")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        y = sub[dep_var].values.astype(float)
        X_full = sub[valid_indep].values.astype(float)
        n, p_total = X_full.shape

        direction_labels = {"forward": "前向选择", "backward": "后向淘汰", "both": "双向逐步"}
        dir_label = direction_labels.get(direction, direction)
        cri_label = {"aic": "AIC", "bic": "BIC", "pvalue": f"p < {p_threshold}"}.get(criterion, criterion)

        text_lines.append(f"=== 逐步回归 ({dir_label}) ===")
        text_lines.append(f"因变量: {dep_var}  候选变量({p_total}): {', '.join(valid_indep)}")
        text_lines.append(f"筛选标准: {cri_label}  N={n}")

        # ── 逐步选择 ──
        var_names = valid_indep[:]
        selected = []  # 已选变量索引
        steps = []

        def fit_ols(indices):
            if not indices:
                return sm.OLS(y, np.ones((n, 1))).fit()  # 仅截距模型
            X_sel = X_full[:, indices]
            X_const = sm.add_constant(X_sel)
            return sm.OLS(y, X_const).fit()

        def get_criterion_value(model):
            if criterion == "aic":
                return model.aic
            elif criterion == "bic":
                return model.bic
            else:  # pvalue
                return None

        remaining = list(range(p_total))
        changed = True

        while changed and len(steps) < 30:
            changed = False

            # ── 前向步 ──
            if direction in ("forward", "both") and remaining:
                best_val = np.inf
                best_idx = None
                for idx in remaining:
                    candidate = selected + [idx]
                    m = fit_ols(candidate)
                    val = get_criterion_value(m)
                    if criterion == "pvalue":
                        pval = m.pvalues[-1]  # 最后一个变量的 p 值
                        if pval < p_threshold and (best_idx is None or pval < best_val):
                            best_val = pval
                            best_idx = idx
                    elif val < best_val:
                        best_val = val
                        best_idx = idx

                if best_idx is not None:
                    selected.append(best_idx)
                    remaining.remove(best_idx)
                    changed = True
                    m = fit_ols(selected)
                    steps.append({
                        "action": "+",
                        "variable": var_names[best_idx],
                        "aic": m.aic,
                        "bic": m.bic,
                        "r2": m.rsquared,
                        "n_vars": len(selected),
                    })

            # ── 后向步 ──
            if direction in ("backward", "both") and len(selected) > 1:
                worst_val = -np.inf
                worst_idx = None
                for i, idx in enumerate(selected):
                    candidate = [s for j, s in enumerate(selected) if j != i]
                    m = fit_ols(candidate)
                    val = get_criterion_value(m)
                    if criterion == "pvalue":
                        pvals = m.pvalues[1:]
                        max_p = pvals.max()
                        if max_p > p_threshold and max_p > worst_val:
                            worst_val = max_p
                            worst_idx = i
                    elif val < worst_val or worst_idx is None:
                        worst_val = val
                        worst_idx = i if val < get_criterion_value(fit_ols(selected)) else None

                if worst_idx is not None:
                    removed = selected.pop(worst_idx)
                    remaining.append(removed)
                    changed = True
                    m = fit_ols(selected)
                    steps.append({
                        "action": "-",
                        "variable": var_names[removed],
                        "aic": m.aic,
                        "bic": m.bic,
                        "r2": m.rsquared,
                        "n_vars": len(selected),
                    })

        # ── 最终模型 ──
        if not selected:
            text_lines.append("\n未选出显著变量")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        final_model = fit_ols(selected)
        text_lines.append(f"\n最终模型 ({len(selected)} 变量):")
        text_lines.append(f"R² = {final_model.rsquared:.4f}  Adj.R² = {final_model.rsquared_adj:.4f}")
        text_lines.append(f"AIC = {final_model.aic:.2f}  BIC = {final_model.bic:.2f}")
        text_lines.append(f"F = {final_model.fvalue:.4f}  p = {final_model.f_pvalue:.4f}")

        # 系数表
        coef_rows = [["变量", "系数", "标准误", "t值", "p值", "VIF"]]
        text_lines.append(f"\n{'变量':<14} {'系数':>10} {'标准误':>10} {'t值':>8} {'p值':>8}")
        text_lines.append("-" * 55)

        # 兼容 numpy array 和 pandas Series
        _params = np.asarray(final_model.params)
        _bse = np.asarray(final_model.bse)
        _tvalues = np.asarray(final_model.tvalues)
        _pvalues = np.asarray(final_model.pvalues)
        for i, idx in enumerate(selected):
            name = var_names[idx]
            coeff = _params[i + 1]  # +1 skip intercept
            se = _bse[i + 1]
            tval = _tvalues[i + 1]
            pval = _pvalues[i + 1]
            text_lines.append(f"{name:<14} {coeff:>10.4f} {se:>10.4f} {tval:>8.3f} {pval:>8.4f}")
            coef_rows.append([name, f"{coeff:.4f}", f"{se:.4f}", f"{tval:.3f}", f"{pval:.4f}", "-"])
            # 将每个变量的系数和 p 值加入 stats
            safe_name = name.replace(' ', '_').replace('.', '_')
            all_stats[f"coef_{safe_name}"] = round(float(coeff), 4)
            all_stats[f"p_{safe_name}"] = round(float(pval), 6)
        # Intercept 也加入
        all_stats["coef_intercept"] = round(float(_params[0]), 4)
        all_stats["p_intercept"] = round(float(_pvalues[0]), 6)
        tables.append({"title": "最终模型系数", "headers": coef_rows[0], "rows": coef_rows[1:]})

        # 步进记录表
        if steps:
            step_rows = [["步", "操作", "变量", "AIC", "BIC", "R²", "变量数"]]
            for i, s in enumerate(steps):
                step_rows.append([str(i+1), s["action"], s["variable"],
                                  f"{s['aic']:.2f}", f"{s['bic']:.2f}",
                                  f"{s['r2']:.4f}", str(s["n_vars"])])
            tables.append({"title": "逐步选择过程", "headers": step_rows[0], "rows": step_rows[1:]})

        all_stats["r_squared"] = final_model.rsquared
        all_stats["adj_r2"] = final_model.rsquared_adj
        all_stats["aic"] = final_model.aic
        all_stats["bic"] = final_model.bic
        all_stats["f_stat"] = final_model.fvalue
        all_stats["f_pvalue"] = final_model.f_pvalue
        all_stats["n_selected"] = len(selected)

        # AIC/BIC 变化图
        if len(steps) > 1:
            fig, ax = plt.subplots(figsize=(8, 4))
            step_n = list(range(len(steps)))
            aics = [s["aic"] for s in steps]
            bics = [s["bic"] for s in steps]
            ax.plot(step_n, aics, "o-", label="AIC", linewidth=2)
            ax.plot(step_n, bics, "s--", label="BIC", linewidth=2)
            ax.set_xlabel("步数"); ax.set_ylabel("值"); ax.set_title("AIC / BIC 变化")
            ax.legend(); ax.grid(True, alpha=0.3)
            if hasattr(self, "_save_chart"):
                self._save_chart(fig, "AIC-BIC变化")
            charts_.append("aic_bic.png")

        plt.close("all")
        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}
