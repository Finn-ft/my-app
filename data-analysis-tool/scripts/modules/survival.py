"""数据分析 — 生存分析模块
Kaplan-Meier 生存曲线 + Log-Rank 检验 + Cox 比例风险模型（需 lifelines）
"""
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from scipy import stats as sp_stats
from modules.base import BaseAnalyzer

# lifelines 为可选依赖
try:
    from lifelines import KaplanMeierFitter, CoxPHFitter
    from lifelines.statistics import logrank_test
    HAS_LIFELINES = True
except ImportError:
    HAS_LIFELINES = False


class SurvivalAnalyzer(BaseAnalyzer):
    """生存分析器：Kaplan-Meier + Log-Rank + Cox PH"""

    def _save_chart(self, fig, name):
        return fig  # 由 web 层 monkey-patch

    def analyze(self) -> dict:
        if not HAS_LIFELINES:
            return {
                "text": "生存分析需要 lifelines 库。\n请运行: pip install lifelines",
                "tables": [], "charts": [], "stats": {}
            }

        params = self.config.get("method", {}).get("params", {})
        time_col = params.get("timeField", "")
        event_col = params.get("eventField", "")
        group_col = params.get("groupField", "")
        sub_method = params.get("subMethod", "km")

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {}

        if not time_col or not event_col:
            text_lines.append("请选择时间字段和事件字段")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        # 准备数据
        valid_cols = [c for c in [time_col, event_col] + ([group_col] if group_col else []) if c in df.columns]
        if len(valid_cols) < 2:
            return {"text": "所需字段不存在于数据中", "tables": [], "charts": [], "stats": {}}

        sub = df[valid_cols].dropna()
        T = sub[time_col].values.astype(float)
        E = sub[event_col].values.astype(float)

        # 确保事件为 0/1
        if E.max() > 1:
            E = (E > 0).astype(int)

        n = len(sub)
        text_lines.append("=== 生存分析 ===")
        text_lines.append(f"时间字段: {time_col}  事件字段: {event_col}")
        text_lines.append(f"样本量: {n}  事件数: {int(E.sum())}  删失率: {(1 - E.sum()/n)*100:.1f}%")

        # ── Kaplan-Meier ──
        kmf = KaplanMeierFitter()
        fig, ax = plt.subplots(figsize=(8, 5))

        groups = {}
        if group_col and group_col in sub.columns:
            group_vals = sub[group_col].unique()
            for gv in sorted(group_vals):
                mask = sub[group_col] == gv
                if mask.sum() < 5:
                    continue
                kmf_g = KaplanMeierFitter()
                kmf_g.fit(T[mask], E[mask], label=str(gv))
                kmf_g.plot_survival_function(ax=ax, ci_show=True)
                groups[str(gv)] = {
                    "n": int(mask.sum()), "events": int(E[mask].sum()),
                    "median": f"{kmf_g.median_survival_time_:.1f}" if kmf_g.median_survival_time_ != float('inf') else "未达到"
                }

            # Log-Rank 检验（使用原始分组值，避免字符串/数值比较问题）
            if len(groups) >= 2:
                gv_sorted = sorted(group_vals, key=str)
                gv0, gv1 = gv_sorted[0], gv_sorted[1]
                mask0 = sub[group_col] == gv0
                mask1 = sub[group_col] == gv1
                lr_result = logrank_test(T[mask0], T[mask1], E[mask0], E[mask1])
                text_lines.append(f"\nLog-Rank 检验: chi2={lr_result.test_statistic:.4f}, p={lr_result.p_value:.4f}")
                all_stats["logrank_chi2"] = lr_result.test_statistic
                all_stats["logrank_p"] = lr_result.p_value
        else:
            kmf.fit(T, E)
            kmf.plot_survival_function(ax=ax, ci_show=True)
            med = kmf.median_survival_time_
            text_lines.append(f"\n中位生存时间: {med:.1f}" if med != float('inf') else "\n中位生存时间: 未达到（>50%存活）")
            all_stats["median_survival"] = med if med != float('inf') else None

        ax.set_title("Kaplan-Meier 生存曲线")
        ax.set_xlabel("时间")
        ax.set_ylabel("生存概率")
        ax.legend(loc="best")
        ax.grid(True, alpha=0.3)

        if hasattr(self, "_save_chart"):
            self._save_chart(fig, "Kaplan-Meier 生存曲线")
        charts_.append("Kaplan-Meier生存曲线")

        # 分组统计表
        if groups:
            rows = []
            for g, info in groups.items():
                rows.append([g, info["n"], info["events"], info["median"]])
            tables.append({"title": "分组生存统计", "headers": ["分组", "样本量", "事件数", "中位生存时间"], "rows": rows})

        # ── Cox PH (如果选择了) ──
        if sub_method == "cox":
            indep_vars = params.get("independentVars", [])
            if indep_vars:
                cox_vars = [v for v in indep_vars if v in df.columns and v != time_col and v != event_col]
                if cox_vars:
                    cox_df = df[[time_col, event_col] + cox_vars].dropna()
                    cph = CoxPHFitter()
                    try:
                        cph.fit(cox_df, duration_col=time_col, event_col=event_col)
                        text_lines.append("\n=== Cox 比例风险模型 ===")
                        text_lines.append(cph.summary.to_string())
                        cox_rows = [["变量", "coef", "exp(coef)", "se(coef)", "z", "p"]]
                        for var, row in cph.summary.iterrows():
                            cox_rows.append([var, f"{row['coef']:.4f}", f"{row['exp(coef)']:.4f}",
                                             f"{row['se(coef)']:.4f}", f"{row['z']:.4f}", f"{row['p']:.4f}"])
                            # 将每个协变量的 p 值和风险比 (HR) 存入 stats
                            var_key = str(var).replace(' ', '_').replace('(', '').replace(')', '')
                            all_stats[f"cox_p_{var_key}"] = row['p']
                            all_stats[f"cox_hr_{var_key}"] = row['exp(coef)']
                        tables.append({"title": "Cox PH 模型系数", "headers": cox_rows[0], "rows": cox_rows[1:]})
                        all_stats["cox_concordance"] = cph.concordance_index_
                    except Exception as e:
                        text_lines.append(f"\nCox 模型拟合失败: {e}")

        plt.close("all")
        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}
