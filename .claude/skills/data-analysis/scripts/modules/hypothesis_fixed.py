"""数据分析 Skill — 假设检验模块

支持 7 种检验方法：
参数检验：单样本t/独立t/配对t/单因素ANOVA/多因素ANOVA
非参数检验：Mann-Whitney U/Kruskal-Wallis
自动推荐：Shapiro-Wilk正态性检验 → 匹配方法
"""

import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class HypothesisAnalyzer(BaseAnalyzer):
    """假设检验分析器。"""

    def analyze(self) -> dict:
        ds = self.config.get("dataSource", {})
        params = self.config.get("method", {}).get("params", {})
        fields = params.get("fields", [])
        if not fields:
            vf = params.get("valueField", ds.get("valueField", ""))
            if vf: fields = [vf]
        group_field = params.get("groupField", ds.get("groupField", ""))
        sub_method = params.get("subMethod", "auto")
        alpha = params.get("alpha", 0.05)
        known_value = params.get("knownValue")

        df = self.df
        text_lines = []
        tables = []
        charts = []
        all_stats = {}

        for value_field in fields:
            if value_field not in df.columns:
                continue

        # 提取分组数据
        groups_data = {}
        if group_field and group_field in df.columns:
            for name, group in df.groupby(group_field):
                groups_data[str(name)] = group[value_field].dropna().values

        # 自动推荐
        if sub_method == "auto":
            sub_method = self._auto_recommend(groups_data)

        text_lines.append(f"=== {self._method_label(sub_method)} ===\n")
        text_lines.append(f"显著性水平 α = {alpha}\n")

        # 正态性检验
        if groups_data:
            text_lines.append("正态性检验 (Shapiro-Wilk):")
            for name, data in groups_data.items():
                if len(data) >= 3:
                    w, p = stats.shapiro(data)
                    text_lines.append(f"  {name}: W={w:.4f}, p={p:.4f}{' *' if p < 0.05 else ''}")

        # 路由到具体检验方法
        result = self._dispatch(sub_method, groups_data, value_field, known_value, alpha)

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

    def _dispatch(self, method: str, groups: dict, value_field: str, known_value, alpha: float) -> dict:
        method_map = {
            "ttest_1sample": lambda: self._ttest_1sample(groups, known_value, alpha),
            "ttest_independent": lambda: self._ttest_independent(groups, alpha),
            "ttest_paired": lambda: self._ttest_paired(groups, alpha),
            "one_way_anova": lambda: self._one_way_anova(groups, alpha),
            "mannwhitney_u": lambda: self._mannwhitney_u(groups, alpha),
            "kruskal_wallis": lambda: self._kruskal_wallis(groups, alpha),
        }
        handler = method_map.get(method)
        if handler:
            return handler()
        return {"text": f"Unsupported method: {method}", "tables": [], "charts": [], "stats": {}}

    def _ttest_1sample(self, groups: dict, known_value, alpha: float) -> dict:
        data = list(groups.values())[0] if groups else []
        if known_value is None:
            known_value = np.mean(data) if len(data) > 0 else 0
        t_stat, p_val = stats.ttest_1samp(data, known_value)
        d = self._cohens_d_one_sample(data, known_value)
        sig = self._sig_mark(p_val, alpha)
        return {
            "text": "
".join(text_lines),
            "tables": tables,
            "charts": charts,
            "stats": {"sampleSize": len(df), **all_stats},
        }