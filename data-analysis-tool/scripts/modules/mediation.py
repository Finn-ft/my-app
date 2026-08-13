"""数据分析 — 中介效应分析模块

Sobel test + Bootstrap 置信区间，判断 X → M → Y 间接效应是否显著。
参考: Baron & Kenny (1986), Sobel (1982), Preacher & Hayes (2004)
"""
import numpy as np
from scipy import stats as sp_stats
from modules.base import BaseAnalyzer


class MediationAnalyzer(BaseAnalyzer):
    """中介效应分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        x_var = params.get("xVar", params.get("independentVar", ""))
        m_var = params.get("mVar", params.get("mediatorVar", ""))
        y_var = params.get("yVar", params.get("dependentVar", ""))
        n_bootstrap = int(params.get("nBootstrap", 1000))
        alpha = float(params.get("alpha", 0.05))

        df = self.df
        if not all([x_var, m_var, y_var]):
            return {"text": "需要指定 X（自变量）、M（中介变量）、Y（因变量）", "stats": {}}
        for v in [x_var, m_var, y_var]:
            if v not in df.columns:
                return {"text": f"字段 '{v}' 不存在", "stats": {}}

        data = df[[x_var, m_var, y_var]].dropna()
        n = len(data)
        if n < 30:
            return {"text": f"样本量不足 ({n} < 30)，中介分析不可靠", "stats": {"sampleSize": n}}

        X = data[x_var].values
        M = data[m_var].values
        Y = data[y_var].values

        try:
            import statsmodels.api as sm
        except ImportError:
            return {"text": "需要安装 statsmodels", "stats": {}}

        # 回归1: Y = c*X + e1  (总效应)
        X1 = sm.add_constant(X)
        reg1 = sm.OLS(Y, X1).fit()
        c = reg1.params[1]
        se_c = reg1.bse[1]

        # 回归2: M = a*X + e2
        reg2 = sm.OLS(M, X1).fit()
        a = reg2.params[1]
        se_a = reg2.bse[1]

        # 回归3: Y = c'*X + b*M + e3
        XM = sm.add_constant(np.column_stack([X, M]))
        reg3 = sm.OLS(Y, XM).fit()
        c_prime = reg3.params[1]
        b = reg3.params[2]
        se_b = reg3.bse[2]

        # 间接效应
        indirect = a * b
        total_effect = c
        direct_effect = c_prime

        # Sobel test
        se_indirect = np.sqrt(a**2 * se_b**2 + b**2 * se_a**2)
        sobel_z = indirect / se_indirect if se_indirect > 0 else 0
        sobel_p = 2 * (1 - sp_stats.norm.cdf(abs(sobel_z)))

        # Bootstrap 置信区间
        boot_indirects = []
        rng = np.random.RandomState(42)
        for _ in range(n_bootstrap):
            idx = rng.choice(n, n, replace=True)
            Xb, Mb, Yb = X[idx], M[idx], Y[idx]
            try:
                r2b = sm.OLS(Mb, sm.add_constant(Xb)).fit()
                ab = r2b.params[1]
                r3b = sm.OLS(Yb, sm.add_constant(np.column_stack([Xb, Mb]))).fit()
                bb = r3b.params[2]
                boot_indirects.append(ab * bb)
            except Exception:
                continue

        boot_indirects = np.array(boot_indirects)
        ci_lower = np.percentile(boot_indirects, alpha / 2 * 100)
        ci_upper = np.percentile(boot_indirects, (1 - alpha / 2) * 100)
        is_sig = ci_lower * ci_upper > 0  # CI 不跨零 → 显著

        # 效应比例
        mediation_pct = (indirect / total_effect * 100) if abs(total_effect) > 1e-10 else 0

        text = (
            f"Baron & Kenny 中介效应分析:\n"
            f"  模型: {x_var} → {m_var} → {y_var}\n"
            f"  样本量: n = {n}\n\n"
            f"  步骤1: {x_var} → {y_var}   c = {c:.4f}  p = {reg1.pvalues[1]:.4f}\n"
            f"  步骤2: {x_var} → {m_var}   a = {a:.4f}  p = {reg2.pvalues[1]:.4f}\n"
            f"  步骤3: {x_var}+{m_var} → {y_var}\n"
            f"          {x_var} → {y_var}  c' = {c_prime:.4f}  p = {reg3.pvalues[1]:.4f}\n"
            f"          {m_var} → {y_var}  b = {b:.4f}  p = {reg3.pvalues[2]:.4f}\n\n"
            f"  间接效应 (a×b): {indirect:.4f}\n"
            f"  直接效应 (c'): {direct_effect:.4f}\n"
            f"  总效应 (c): {total_effect:.4f}\n"
            f"  中介比例: {mediation_pct:.1f}%\n\n"
            f"  Sobel 检验: z = {sobel_z:.4f}  p = {sobel_p:.4f}\n"
            f"  Bootstrap {int((1-alpha)*100)}% CI: [{ci_lower:.4f}, {ci_upper:.4f}]\n"
            f"  间接效应{'显著' if is_sig else '不显著'} (CI {'不' if not is_sig else ''}跨零)\n"
        )

        tables = [
            {"title": "中介效应路径系数",
             "headers": ["路径", "系数", "标准误", "t值", "p值"],
             "rows": [
                 [f"{x_var} → {m_var} (a)", f"{a:.4f}", f"{reg2.bse[1]:.4f}", f"{reg2.tvalues[1]:.3f}", f"{reg2.pvalues[1]:.4f}"],
                 [f"{m_var} → {y_var} (b)", f"{b:.4f}", f"{se_b:.4f}", f"{reg3.tvalues[2]:.3f}", f"{reg3.pvalues[2]:.4f}"],
                 [f"{x_var} → {y_var} (c')", f"{c_prime:.4f}", f"{reg3.bse[1]:.4f}", f"{reg3.tvalues[1]:.3f}", f"{reg3.pvalues[1]:.4f}"],
                 [f"{x_var} → {y_var} (c)", f"{total_effect:.4f}", f"{se_c:.4f}", f"{reg1.tvalues[1]:.3f}", f"{reg1.pvalues[1]:.4f}"],
             ]},
            {"title": "效应分解",
             "headers": ["效应类型", "值", "说明"],
             "rows": [
                 ["间接效应 (a×b)", f"{indirect:.4f}", "X通过M影响Y"],
                 ["直接效应 (c')", f"{direct_effect:.4f}", "X直接影响Y"],
                 ["总效应 (c)", f"{total_effect:.4f}", "X对Y的总影响"],
                 ["中介比例", f"{mediation_pct:.1f}%", f"{'完全中介' if abs(c_prime)<1e-10 else '部分中介' if is_sig else '中介不显著'}"],
             ]},
        ]

        stats = {
            "sampleSize": n,
            "a_coef": round(float(a), 4),
            "a_p": round(float(reg2.pvalues[1]), 6),
            "b_coef": round(float(b), 4),
            "b_p": round(float(reg3.pvalues[2]), 6),
            "c_coef": round(float(total_effect), 4),
            "c_prime_coef": round(float(c_prime), 4),
            "indirect_effect": round(float(indirect), 4),
            "sobel_z": round(float(sobel_z), 4),
            "sobel_p": round(float(sobel_p), 6),
            "boot_ci_lower": round(float(ci_lower), 4),
            "boot_ci_upper": round(float(ci_upper), 4),
            "mediation_pct": round(float(mediation_pct), 1),
            "is_significant": 1 if is_sig else 0,
        }

        return {"text": text, "tables": tables, "stats": stats}
