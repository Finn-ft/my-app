"""数据分析 — 统计功效分析模块

Post-hoc 功效分析: 基于效应量、样本量、显著性水平，计算检验功效 (1-β)。
支持: t检验、ANOVA、卡方检验、相关分析
"""
import numpy as np
from scipy import stats as sp_stats
from modules.base import BaseAnalyzer


class PowerAnalyzer(BaseAnalyzer):
    """统计功效分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        test_type = params.get("subMethod", "ttest")
        alpha = float(params.get("alpha", 0.05))
        n = int(params.get("sampleSize", 0))
        effect_size = float(params.get("effectSize", 0))

        # 如果没有手动指定样本量，尝试从数据推断
        if n <= 0 and self.df is not None:
            n = len(self.df)

        if n <= 0:
            return {"text": "需要指定样本量或上传数据", "stats": {}}

        text_lines = [f"统计功效分析 (post-hoc):\n  样本量: n = {n}\n  α = {alpha}\n"]

        all_stats = {"sampleSize": n, "alpha": alpha}

        if test_type == "ttest":
            cohens_d = effect_size if effect_size else float(params.get("cohensD", 0.5))
            if not effect_size and not params.get("cohensD"):
                # 尝试从数据计算
                fields = params.get("fields", [])
                if fields and self.df is not None and len(fields) >= 1:
                    col = self.df[fields[0]].dropna()
                    if len(col) > 1:
                        cohens_d = abs(np.mean(col) / np.std(col, ddof=1)) if np.std(col, ddof=1) > 0 else 0.5

            from statsmodels.stats.power import TTestPower
            power_analyzer = TTestPower()
            power = power_analyzer.solve_power(effect_size=cohens_d, nobs=n, alpha=alpha,
                                                alternative='two-sided')
            n_needed = power_analyzer.solve_power(effect_size=cohens_d, power=0.8, alpha=alpha,
                                                   alternative='two-sided')
            text_lines.append(f"  检验类型: t 检验 (双侧)")
            text_lines.append(f"  效应量: Cohen's d = {cohens_d:.3f}")
            text_lines.append(f"  统计功效: {power:.3f} ({power*100:.1f}%)")
            text_lines.append(f"  达到 80% 功效所需样本量: {int(np.ceil(n_needed))}")
            all_stats.update({"test_type": "t检验", "cohens_d": round(cohens_d, 3),
                              "power": round(float(power), 4), "n_for_80pct": int(np.ceil(n_needed))})

        elif test_type == "anova":
            f_effect = effect_size if effect_size else float(params.get("fEffect", 0.25))
            n_groups = int(params.get("nGroups", 3))
            from statsmodels.stats.power import FTestAnovaPower
            power_analyzer = FTestAnovaPower()
            power = power_analyzer.solve_power(effect_size=f_effect, nobs=n, alpha=alpha,
                                                k_groups=n_groups)
            text_lines.append(f"  检验类型: 单因素 ANOVA")
            text_lines.append(f"  组数: {n_groups}")
            text_lines.append(f"  效应量: Cohen's f = {f_effect:.3f}")
            text_lines.append(f"  统计功效: {power:.3f} ({power*100:.1f}%)")
            all_stats.update({"test_type": "ANOVA", "cohens_f": round(f_effect, 3),
                              "power": round(float(power), 4), "n_groups": n_groups})

        elif test_type == "chisquare":
            w_effect = effect_size if effect_size else float(params.get("wEffect", 0.3))
            df_val = int(params.get("df", 1))
            from statsmodels.stats.power import GofChisquarePower
            power_analyzer = GofChisquarePower()
            power = power_analyzer.solve_power(effect_size=w_effect, nobs=n, alpha=alpha,
                                                n_bins=df_val + 1)
            text_lines.append(f"  检验类型: 卡方检验")
            text_lines.append(f"  自由度: {df_val}")
            text_lines.append(f"  效应量: Cohen's w = {w_effect:.3f}")
            text_lines.append(f"  统计功效: {power:.3f} ({power*100:.1f}%)")
            all_stats.update({"test_type": "卡方检验", "cohens_w": round(w_effect, 3),
                              "power": round(float(power), 4), "df": df_val})

        elif test_type == "correlation":
            r_effect = effect_size if effect_size else float(params.get("rEffect", 0.3))
            # Fisher z 变换
            import math
            z = 0.5 * math.log((1 + abs(r_effect)) / (1 - abs(r_effect)))
            z_crit = sp_stats.norm.ppf(1 - alpha / 2)
            power = sp_stats.norm.cdf(z * math.sqrt(n - 3) - z_crit)
            n_needed = ((z_crit + sp_stats.norm.ppf(0.8)) / z) ** 2 + 3
            text_lines.append(f"  检验类型: Pearson 相关")
            text_lines.append(f"  效应量: r = {r_effect:.3f}")
            text_lines.append(f"  统计功效: {power:.3f} ({power*100:.1f}%)")
            text_lines.append(f"  达到 80% 功效所需样本量: {int(np.ceil(n_needed))}")
            all_stats.update({"test_type": "相关分析", "r": round(r_effect, 3),
                              "power": round(float(power), 4), "n_for_80pct": int(np.ceil(n_needed))})

        else:
            return {"text": f"不支持的检验类型: {test_type}", "stats": {}}

        # 功效评级
        if power >= 0.8:
            power_grade = "充分 (≥ 80%)"
        elif power >= 0.5:
            power_grade = "不足 (50%-80%)"
        else:
            power_grade = "严重不足 (< 50%)"

        text_lines.append(f"\n  功效评级: {power_grade}")
        all_stats["power_grade"] = power_grade

        tables = [
            {"title": "功效分析结果",
             "headers": ["指标", "值"],
             "rows": [[k, str(v)] for k, v in all_stats.items() if k not in ("sampleSize", "alpha")]}
        ]

        return {"text": "\n".join(text_lines), "tables": tables, "stats": all_stats}
