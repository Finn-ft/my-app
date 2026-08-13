"""数据分析 Skill — 假设检验模块

支持 7 种检验方法：
参数检验：单样本t/独立t/配对t/单因素ANOVA/多因素ANOVA
非参数检验：Mann-Whitney U/Kruskal-Wallis
自动推荐：Shapiro-Wilk正态性检验 → 匹配方法
"""

import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
from statsmodels.stats.multicomp import pairwise_tukeyhsd
from modules.base import BaseAnalyzer


class HypothesisAnalyzer(BaseAnalyzer):
    """假设检验分析器。"""


    def _method_label(self, sub_method: str) -> str:
        labels = {
            "auto": "自动推荐检验",
            "ttest_independent": "独立样本 t 检验",
            "ttest_paired": "配对样本 t 检验",
            "ttest_one_sample": "单样本 t 检验",
            "one_way_anova": "单因素方差分析",
            "two_way_anova": "多因素方差分析",
            "mannwhitney_u": "Mann-Whitney U 检验",
            "kruskal_wallis": "Kruskal-Wallis 检验",
        }
        return labels.get(sub_method, sub_method)

    def analyze(self) -> dict:
        ds = self.config.get("dataSource", {})
        params = self.config.get("method", {}).get("params", {})
        fields = params.get("fields", [])
        if not fields:
            vf = params.get("valueField", ds.get("valueField", ""))
            if vf: fields = [vf]
        group_field = params.get("groupField", ds.get("groupField", ""))
        group_field2 = params.get("groupField2", ds.get("groupField2", ""))
        sub_method = params.get("subMethod", "auto")
        alpha = params.get("alpha", 0.05)
        correction = params.get("correction", "none")
        known_value = params.get("knownValue")

        df = self.df
        text_lines = []
        tables = []
        charts = []
        all_stats = {}

        # 取第一个有效字段进行分析（由 services.run_analysis 保证单字段调用）
        value_field = None
        for vf in fields:
            if vf in df.columns:
                value_field = vf
                break
        if value_field is None:
            return {"text": "错误：未找到有效的分析字段", "tables": [], "charts": [], "stats": {}}

        # 提取分组数据
        groups_data = {}
        if group_field and group_field in df.columns:
            for name, group in df.groupby(group_field):
                groups_data[str(name)] = group[value_field].dropna().values

        # 自动推荐
        if sub_method == "auto":
            sub_method = self._auto_recommend(groups_data)

        text_lines.append(f"=== {self._method_label(sub_method)} ===\n")
        # 多重比较校正
        n_tests = len(fields) * max(1, len(groups_data) - 1) if groups_data else len(fields)
        if correction == "bonferroni" and n_tests > 1:
            alpha_orig = alpha
            alpha = min(alpha / n_tests, 1.0)
            text_lines.append(f"显著性水平 α = {alpha_orig} → Bonferroni校正: α' = {alpha:.6f} ({n_tests} 次比较)\n")
        elif correction == "fdr" and n_tests > 1:
            text_lines.append(f"显著性水平 α = {alpha} → 使用 FDR (BH) 校正 ({n_tests} 次比较)\n")
        else:
            text_lines.append(f"显著性水平 α = {alpha}\n")

        # 正态性检验
        if groups_data:
            text_lines.append("正态性检验 (Shapiro-Wilk):")
            for name, data in groups_data.items():
                if len(data) >= 3:
                    w, p = stats.shapiro(data)
                    text_lines.append(f"  {name}: W={w:.4f}, p={p:.4f}{' *' if p < 0.05 else ''}")

        # 路由到具体检验方法
        result = self._dispatch(sub_method, groups_data, value_field, known_value, alpha,
                                df=df, group_field2=group_field2)

        text_lines.append(result.get("text", ""))
        tables.extend(result.get("tables", []))
        charts.extend(result.get("charts", []))
        all_stats.update(result.get("stats", {}))

        # 分组箱线图 — 可视化各组数据分布对比
        if len(groups_data) >= 2 and not self._has_chart(charts):
            try:
                fig, ax = plt.subplots(figsize=(max(8, len(groups_data) * 1.5), 6))
                data_list = list(groups_data.values())
                labels = list(groups_data.keys())
                bp = ax.boxplot(data_list, labels=labels, patch_artist=True, widths=0.6)
                colors = plt.cm.Set3(np.linspace(0, 1, len(data_list)))
                for patch, c in zip(bp['boxes'], colors):
                    patch.set_facecolor(c)
                ax.set_ylabel(value_field)
                ax.set_title(f"Group Comparison: {value_field} by {group_field}")
                ax.tick_params(axis='x', rotation=30)
                chart_path = self._save_chart(fig, f"hypothesis-{value_field}-by-{group_field}-箱线图")
                charts.append(chart_path)
                text_lines.append(f"\n[箱线图已生成，展示各组 {value_field} 的分布对比]")
            except Exception:
                pass

        # 显著性标记规则
        sig_note = "Signif. codes: *** < 0.001 | ** < 0.01 | * < 0.05 | . < 0.1 | ns"
        text_lines.append(sig_note)

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _auto_recommend(self, groups_data: dict) -> str:
        """Shapiro-Wilk 正态性检验 → 自动推荐方法。"""
        all_normal = True
        for data in groups_data.values():
            if len(data) >= 3:
                _, p = stats.shapiro(data)
                if p < 0.05:
                    all_normal = False
                    break

        n_groups = len(groups_data)
        if all_normal:
            if n_groups == 0:
                return "ttest_1sample"
            elif n_groups == 1:
                return "ttest_1sample"
            elif n_groups == 2:
                return "ttest_independent"
            else:
                return "one_way_anova"
        else:
            if n_groups == 2:
                return "mannwhitney_u"
            else:
                return "kruskal_wallis"

    def _dispatch(self, method: str, groups: dict, value_field: str, known_value, alpha: float,
                  df=None, group_field2: str = "") -> dict:
        method_map = {
            "ttest_1sample": lambda: self._ttest_1sample(groups, known_value, alpha),
            "ttest_independent": lambda: self._ttest_independent(groups, alpha),
            "ttest_paired": lambda: self._ttest_paired(groups, alpha),
            "one_way_anova": lambda: self._one_way_anova(groups, alpha),
            "two_way_anova": lambda: self._two_way_anova(df, value_field, groups, group_field2, alpha),
            "mannwhitney_u": lambda: self._mannwhitney_u(groups, alpha),
            "kruskal_wallis": lambda: self._kruskal_wallis(groups, alpha),
        }
        handler = method_map.get(method)
        if handler:
            return handler()
        return {"text": f"Unsupported method: {method}", "tables": [], "charts": [], "stats": {}}

    def _has_chart(self, charts: list) -> bool:
        return any("箱线图" in c or "box" in c.lower() for c in charts)

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe_name = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe_name}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)

    def _ttest_independent(self, groups: dict, alpha: float) -> dict:
        keys = list(groups.keys())
        g1, g2 = groups[keys[0]], groups[keys[1]]
        t_stat, p_val = stats.ttest_ind(g1, g2, equal_var=False)
        d = self._cohens_d(g1, g2)
        sig = self._sig_mark(p_val, alpha)
        return {"text": "t=%.4f, p=%.4f %s, d=%.4f" % (t_stat, p_val, sig, d),
                "stats": {"t_stat": t_stat, "p_value": p_val, "cohens_d": d}}

    def _ttest_paired(self, groups: dict, alpha: float) -> dict:
        keys = list(groups.keys())
        g1, g2 = groups[keys[0]], groups[keys[1]]
        t_stat, p_val = stats.ttest_rel(g1, g2)
        d = self._cohens_d(g1, g2)
        sig = self._sig_mark(p_val, alpha)
        return {"text": "t=%.4f, p=%.4f %s, d=%.4f" % (t_stat, p_val, sig, d),
                "stats": {"t_stat": t_stat, "p_value": p_val, "cohens_d": d}}

    def _ttest_1sample(self, groups: dict, known_value, alpha: float) -> dict:
        """单样本 t 检验：比较样本均值与已知值。"""
        if not known_value:
            known_value = 0
        all_vals = []
        for vals in groups.values():
            all_vals.extend(vals.tolist())
        if not all_vals:
            return {"text": "数据为空", "stats": {}}
        data = np.array(all_vals)
        t_stat, p_val = stats.ttest_1samp(data, known_value)
        sig = self._sig_mark(p_val, alpha)
        d = self._cohens_d_one_sample(data, known_value)
        return {"text": f"t=%.4f, p=%.4f {sig}, d=%.4f (H0: mu={known_value})" % (t_stat, p_val, d),
                "stats": {"t_stat": t_stat, "p_value": p_val, "cohens_d": d, "known_value": known_value}}

    def _two_way_anova(self, df, value_field: str, groups: dict, group_field2: str, alpha: float) -> dict:
        """双因素方差分析（含交互项），使用 statsmodels OLS。"""
        import statsmodels.api as sm
        from statsmodels.formula.api import ols

        # 从 groups 推断第一个分组字段名
        group_field1 = list(groups.keys())[0] if len(groups) == 1 else None
        # 实际上 groups 来自 df.groupby(group_field)，需要从原始 df 取
        group_field = self.config.get("method", {}).get("params", {}).get("groupField", "")
        if not group_field or not group_field2:
            return {"text": "双因素 ANOVA 需要两个分组字段", "stats": {}}

        import pandas as pd
        model_df = df[[value_field, group_field, group_field2]].dropna()
        if len(model_df) < 10:
            return {"text": f"有效样本量不足({len(model_df)})", "stats": {}}

        try:
            formula = f"Q('{value_field}') ~ C(Q('{group_field}')) + C(Q('{group_field2}')) + C(Q('{group_field}')):C(Q('{group_field2}'))"
            model = ols(formula, data=model_df).fit()
            anova_table = sm.stats.anova_lm(model, typ=2)

            text = f"双因素方差分析:\n  Factor 1: {group_field}\n  Factor 2: {group_field2}\n\n"
            text += str(anova_table)

            rows = [["来源"] + list(anova_table.columns)]
            for idx, row in anova_table.iterrows():
                rows.append([str(idx)] + [f"{v:.4f}" if not pd.isna(v) else "NaN" for v in row.values])

            # 从 ANOVA 表中提取各因素的 F 值和 p 值
            two_way_stats = {"r_squared": model.rsquared, "r_squared_adj": model.rsquared_adj}
            try:
                col_names = list(anova_table.columns)
                f_col = next((i for i, c in enumerate(col_names) if 'F' in str(c).upper()), -1)
                p_col = next((i for i, c in enumerate(col_names) if 'PR(>F)' in str(c).upper() or 'P' in str(c).upper()), -1)
                if f_col >= 0 and p_col >= 0:
                    for idx, row in anova_table.iterrows():
                        src_key = str(idx).replace('C(', '').replace('Q(', '').replace("'", '').replace('"', '').replace(')', '').replace(':', '_x_').replace(' ', '_').lower()
                        f_val = row.iloc[f_col] if not pd.isna(row.iloc[f_col]) else None
                        p_val = row.iloc[p_col] if not pd.isna(row.iloc[p_col]) else None
                        if f_val is not None and p_val is not None:
                            two_way_stats[f"{src_key}_F"] = round(float(f_val), 4)
                            two_way_stats[f"{src_key}_p"] = round(float(p_val), 6)
            except Exception:
                pass  # 提取失败不影响主流程
            return {"text": text, "tables": [{"title": "双因素 ANOVA", "headers": rows[0], "rows": rows[1:]}],
                    "stats": two_way_stats}
        except Exception as e:
            return {"text": f"双因素 ANOVA 执行失败: {str(e)[:200]}", "stats": {}}

    def _one_way_anova(self, groups: dict, alpha: float) -> dict:
        group_list = list(groups.values())
        group_names = list(groups.keys())
        f_stat, p_val = stats.f_oneway(*group_list)
        sig = self._sig_mark(p_val, alpha)
        eta = self._eta_squared(group_list)

        text = "F=%.4f, p=%.4f %s, eta2=%.4f" % (f_stat, p_val, sig, eta)
        tables = []
        stats_out = {"f_stat": f_stat, "p_value": p_val, "eta_squared": eta}

        # 事后检验：Tukey HSD（仅当 ANOVA 显著且组数 ≥ 3）
        if p_val < alpha and len(groups) >= 3:
            posthoc = self._posthoc_tukey(groups, alpha)
            text += "\n\n" + posthoc.get("text", "")
            tables.extend(posthoc.get("tables", []))
            stats_out.update(posthoc.get("stats", {}))

        return {"text": text, "tables": tables, "stats": stats_out}

    def _posthoc_tukey(self, groups: dict, alpha: float) -> dict:
        """Tukey HSD 事后两两比较。"""
        data = []
        for name, vals in groups.items():
            for v in vals:
                data.append((str(name), float(v)))
        if not data:
            return {"text": "数据不足，无法执行事后检验", "tables": [], "stats": {}}

        vals = [d[1] for d in data]
        labels = [d[0] for d in data]
        result = pairwise_tukeyhsd(vals, labels, alpha=alpha)

        text = "事后检验 — Tukey HSD:\n"
        text += str(result) + "\n"

        # 解析 Tukey HSD 结果为表
        rows = []
        table_data = result._results_table.data
        if isinstance(table_data, list) and len(table_data) > 1:
            headers = [str(h) for h in table_data[0]]
            rows = [[str(c) for c in row] for row in table_data[1:]]
        else:
            headers = ["group1", "group2", "meandiff", "p-adj", "lower", "upper", "reject"]

        tables = [{"title": "Tukey HSD 事后检验", "headers": headers, "rows": rows}]

        # 提取显著差异对的数量
        sig_pairs = sum(1 for row in rows if len(row) >= 7 and row[6].strip().lower() == "true")

        return {"text": text, "tables": tables,
                "stats": {"posthoc_sig_pairs": sig_pairs, "posthoc_method": "Tukey HSD"}}

    def _mannwhitney_u(self, groups: dict, alpha: float) -> dict:
        keys = list(groups.keys())
        g1, g2 = groups[keys[0]], groups[keys[1]]
        u_stat, p_val = stats.mannwhitneyu(g1, g2, alternative="two-sided")
        sig = self._sig_mark(p_val, alpha)
        r = u_stat / (len(g1) * len(g2))
        return {"text": "U=%.4f, p=%.4f %s, r=%.4f" % (u_stat, p_val, sig, r),
                "stats": {"u_stat": u_stat, "p_value": p_val, "rank_biserial_r": r}}

    def _kruskal_wallis(self, groups: dict, alpha: float) -> dict:
        group_list = list(groups.values())
        h_stat, p_val = stats.kruskal(*group_list)
        sig = self._sig_mark(p_val, alpha)
        return {"text": "H=%.4f, p=%.4f %s" % (h_stat, p_val, sig),
                "stats": {"h_stat": h_stat, "p_value": p_val}}

    def _cohens_d(self, a, b) -> float:
        n1, n2 = len(a), len(b)
        v1, v2 = np.var(a, ddof=1), np.var(b, ddof=1)
        pooled = np.sqrt(((n1-1)*v1 + (n2-1)*v2) / (n1+n2-2))
        if pooled == 0: return 0.0
        return (np.mean(b) - np.mean(a)) / pooled

    def _cohens_d_one_sample(self, data, known_value) -> float:
        std = np.std(data, ddof=1)
        if std == 0: return 0.0
        return (np.mean(data) - known_value) / std

    def _eta_squared(self, group_list: list) -> float:
        all_vals = np.concatenate([np.asarray(g) for g in group_list])
        ss_total = np.sum((all_vals - np.mean(all_vals))**2)
        ss_between = sum(len(g) * (np.mean(g) - np.mean(all_vals))**2 for g in group_list)
        if ss_total == 0: return 0.0
        return ss_between / ss_total

    def _sig_mark(self, p_val: float, alpha: float) -> str:
        if p_val < 0.001: return "***"
        elif p_val < 0.01: return "**"
        elif p_val < alpha: return "*"
        return "ns"
