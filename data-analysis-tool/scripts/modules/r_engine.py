"""R 语言脚本生成器
根据分析方法和参数生成完整的 .R 脚本，用户下载后在 RStudio 中运行。
"""
from datetime import datetime
from typing import Dict


class RScriptGenerator:
    """R 脚本生成器。调用 generate(method, params, filename) 返回完整 R 代码。"""

    @staticmethod
    def _r_col(name: str) -> str:
        """安全引用 R 列名：使用 df[['col']] 避免特殊字符问题。"""
        return 'df[["{}"]]'.format(name.replace('"', '').replace('\\', ''))

    LABELS: Dict[str, str] = {
        "r_descriptive":  "描述统计",
        "r_ttest":        "t 检验",
        "r_anova":        "方差分析",
        "r_regression":   "回归分析",
        "r_lmer":         "混合效应模型",
        "r_survival":     "生存分析",
        "r_correlation":  "相关分析",
    }

    PACKAGES: Dict[str, list] = {
        "r_descriptive":  ["psych", "ggplot2"],
        "r_ttest":        ["ggplot2"],
        "r_anova":        ["ggplot2", "car"],
        "r_regression":   ["ggplot2", "car"],
        "r_lmer":         ["lme4", "ggplot2"],
        "r_survival":     ["survival", "survminer", "ggplot2"],
        "r_correlation":  ["corrplot", "ggplot2"],
    }

    def generate(self, method: str, params: dict, filename: str = "data.csv") -> str:
        """入口：根据方法名和参数生成完整 R 脚本。"""
        label = self.LABELS.get(method, method)
        pkgs = self.PACKAGES.get(method, ["ggplot2"])
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 清洗参数中的字段名，移除 R 特殊字符
        safe_params = {}
        for k, v in params.items():
            if isinstance(v, str):
                safe_params[k] = v.replace('"', '').replace("'", '').replace('`', '').replace('\\', '')
            elif isinstance(v, list):
                safe_params[k] = [x.replace('"', '').replace("'", '').replace('`', '').replace('\\', '') if isinstance(x, str) else x for x in v]
            else:
                safe_params[k] = v

        parts = []
        parts.append("# ===== R 数据分析脚本 =====")
        parts.append("# 方法: {}  |  生成时间: {}".format(label, now_str))
        parts.append("# 数据文件: {}".format(filename))
        parts.append("")
        parts.append(self._make_header(pkgs, filename))
        parts.append("")
        parts.append("# ===== 数据概览 =====")
        parts.append("str(df)")
        parts.append("summary(df)")
        parts.append("")

        gen_method = getattr(self, "_gen_" + method.replace("r_", ""), None)
        if gen_method:
            parts.append(gen_method(safe_params))
        else:
            parts.append("# 未知方法: {}".format(method))

        parts.append("")
        parts.append("# ===== 脚本执行完毕 =====")
        parts.append('cat("\\n分析完成。图表已保存至当前工作目录。\\n")')
        return "\n".join(parts)

    # ── 脚本头部 ──

    def _make_header(self, pkgs: list, filename: str) -> str:
        lines = []
        lines.append("# 1. 加载包（如未安装，去掉注释运行一次）")
        pkg_str = '", "'.join(pkgs)
        lines.append('# install.packages(c("{}"))'.format(pkg_str))
        for pkg in pkgs:
            lines.append("library({})".format(pkg))
        lines.append("")
        lines.append("# 2. 读取数据（请修改为你的文件路径）")
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "csv"
        if ext in ("xlsx", "xls"):
            lines.append('df <- readxl::read_excel("{}")'.format(filename))
        else:
            lines.append('df <- read.csv("{}", fileEncoding = "UTF-8", stringsAsFactors = FALSE)'.format(filename))
        return "\n".join(lines)

    # ── 1. 描述统计 (psych::describe) ──

    def _gen_descriptive(self, p: dict) -> str:
        fields = p.get("fields", [])
        if not fields:
            vf = p.get("valueField", "value")
            if vf:
                fields = [vf]
        if not fields:
            fields = ["value"]
        gf = p.get("groupField", "")
        lines = ["# ===== R 描述统计 ====="]
        lines.append('cat("\\n========== 描述统计: {} 个字段 ==========\\n")'.format(len(fields)))
        for vf in fields:
            lines.append('cat("\\n--- {} ---\\n")'.format(vf))
            lines.append("desc_stats <- psych::describe(df${vf}, skew = TRUE, ranges = TRUE)".replace("${vf}", "${}".format(vf)))
            lines.append("print(desc_stats)")
            if gf:
                lines.append('cat("\\n--- 按 {} 分组: {} ---\\n")'.format(gf, vf))
                lines.append("by_result <- psych::describeBy(df${vf}, group = df${gf}, skew = TRUE, ranges = TRUE)".replace("${vf}", "${}".format(vf)).replace("${gf}", "${}".format(gf)))
                lines.append("print(by_result)")
            lines.extend([
                "",
                "ggplot(df, aes(x = {})) +".format(vf),
                '  geom_histogram(aes(y = ..density..), bins = 30, fill = "steelblue", alpha = 0.6) +',
                '  geom_density(color = "darkblue", linewidth = 1) +',
                '  labs(title = paste("分布: ", "{}"), x = "{}", y = "密度") +'.format(vf, vf),
                "  theme_minimal()",
                'ggsave("descriptive_{}_hist.png", width = 8, height = 6)'.format(vf),
            ])
            if gf:
                lines.extend([
                    "ggplot(df, aes(x = factor({}), y = {}, fill = factor({}))) +".format(gf, vf, gf),
                    '  geom_boxplot(alpha = 0.6) +',
                    '  labs(title = paste("分组箱线图: ", "{}"), x = "{}", y = "{}") +'.format(vf, gf, vf),
                    '  theme_minimal() + theme(legend.position = "none")',
                    'ggsave("descriptive_{}_boxplot.png", width = 8, height = 6)'.format(vf),
                ])
        if len(fields) > 1:
            lines.append('cat("\\n========== 多字段汇总 ==========\\n")')
            field_list = ", ".join(['"{}"'.format(f) for f in fields])
            lines.append("summary(df[, c({})])".format(field_list))
        return "\n".join(lines)


    # ── 2. t 检验 ──

    def _gen_ttest(self, p: dict) -> str:
        vf = p.get("valueField", "value")
        gf = p.get("groupField", "group")
        return """# ===== t 检验: {vf} ~ {gf} =====
cat("\\n========== t 检验 ==========\\n")
# 检查分组信息
cat("分组频数:\\n"); print(table(df${gf}))

# 独立样本 t 检验（Welch 校正）
t_result <- t.test({vf} ~ {gf}, data = df, var.equal = FALSE)
print(t_result)

# 效应量 (Cohen's d)
groups <- split(df${vf}, df${gf})
g_vals <- as.numeric(groups[[1]]); g_vals2 <- as.numeric(groups[[2]])
cohens_d <- (mean(g_vals2) - mean(g_vals)) / sqrt((var(g_vals) + var(g_vals2)) / 2)
cat("\\nCohen's d =", round(cohens_d, 4), "\\n")

ggplot(df, aes(x = factor({gf}), y = {vf}, fill = factor({gf}))) +
  geom_boxplot(alpha = 0.5, outlier.shape = NA) +
  geom_jitter(width = 0.15, alpha = 0.3, size = 1.5) +
  labs(title = paste("t检验: ", "{vf}"), x = "{gf}", y = "{vf}") +
  theme_minimal() + theme(legend.position = "none")
ggsave("ttest_boxplot.png", width = 8, height = 6)""".format(vf=vf, gf=gf)

    # ── 3. 方差分析 + 事后比较 ──

    def _gen_anova(self, p: dict) -> str:
        vf = p.get("valueField", "value")
        gf = p.get("groupField", "group")
        return """# ===== 单因素方差分析: {vf} ~ {gf} =====
cat("\\n========== ANOVA ==========\\n")
df${gf} <- factor(df${gf})
cat("分组频数:\\n"); print(table(df${gf}))

# 方差齐性检验
levene_result <- car::leveneTest({vf} ~ {gf}, data = df)
print(levene_result)

# 单因素 ANOVA
aov_result <- aov({vf} ~ {gf}, data = df)
print(summary(aov_result))

# 事后比较 (Tukey HSD)
tukey_result <- TukeyHSD(aov_result)
print(tukey_result)

# 效应量 (eta-squared)
aov_summary <- summary(aov_result)
ss_between <- aov_summary[[1]]$`Sum Sq`[1]
ss_total <- sum(aov_summary[[1]]$`Sum Sq`)
eta_sq <- ss_between / ss_total
cat("\\neta-squared =", round(eta_sq, 4), "\\n")

ggplot(df, aes(x = {gf}, y = {vf}, fill = {gf})) +
  geom_violin(alpha = 0.4, draw_quantiles = 0.5) +
  geom_jitter(width = 0.12, alpha = 0.25, size = 1.5) +
  labs(title = paste("ANOVA: ", "{vf}"), x = "{gf}", y = "{vf}") +
  theme_minimal() + theme(legend.position = "none")
ggsave("anova_violin.png", width = 8, height = 6)""".format(vf=vf, gf=gf)

    # ── 4. 回归分析 ──

    def _gen_regression(self, p: dict) -> str:
        dv = p.get("dependentVar", "y")
        ivs = p.get("independentVars", ["x"])
        formula = "{} ~ {}".format(dv, " + ".join(ivs))
        return """# ===== 回归分析: {formula} =====
cat("\\n========== 线性回归 ==========\\n")

# 拟合模型
lm_model <- lm({formula}, data = df)
print(summary(lm_model))

# 标准化系数
df_num <- df[sapply(df, is.numeric)]
df_scaled <- as.data.frame(scale(df_num))
lm_beta <- lm(scale(df[["{dv}"]]) ~ 0 + ., data = df_scaled)
cat("\\n标准化回归系数:\\n"); print(round(coef(lm_beta), 4))

# 方差膨胀因子 (VIF) -- 检测多重共线性
if (length(coef(lm_model)) > 2) {{
  cat("\\nVIF:\\n"); print(round(car::vif(lm_model), 2))
}}

# 残差诊断 4-in-1 图
png("regression_diagnostics.png", width = 1200, height = 900, res = 150)
par(mfrow = c(2, 2))
plot(lm_model)
dev.off()

ggplot(df, aes(x = fitted(lm_model), y = rstudent(lm_model))) +
  geom_point(alpha = 0.5) + geom_hline(yintercept = 0, linetype = "dashed", color = "red") +
  labs(title = "残差 vs 拟合值", x = "拟合值", y = "学生化残差") +
  theme_minimal()
ggsave("regression_residuals.png", width = 8, height = 6)""".format(formula=formula, dv=dv)

    # ── 5. 混合效应模型 (lme4::lmer) ──

    def _gen_lmer(self, p: dict) -> str:
        dv = p.get("dependentVar", "y")
        fe = p.get("independentVars", ["x1"])
        re = p.get("randomEffect", "id")
        formula_fe = " + ".join(fe)
        formula_full = "{} ~ {} + (1 | {})".format(dv, formula_fe, re)
        x_var = fe[0] if fe else "x1"
        return """# ===== 混合效应模型 (lme4) =====
cat("\\n========== 混合效应模型 ==========\\n")
# 模型公式: {formula_full}

df${re} <- factor(df${re})

# 拟合随机截距模型
lmer_model <- lme4::lmer({formula_full}, data = df)
print(summary(lmer_model))

# 随机效应方差成分
cat("\\n随机效应方差成分:\\n")
print(lme4::VarCorr(lmer_model))

# 固定效应 95% 置信区间
cat("\\n固定效应 95% 置信区间:\\n")
print(confint(lmer_model, parm = "beta_", method = "Wald"))

# R-squared (MuMIn)
if (requireNamespace("MuMIn", quietly = TRUE)) {{
  cat("\\nR-squared (Marginal / Conditional):\\n")
  print(MuMIn::r.squaredGLMM(lmer_model))
}} else {{
  cat("\\n提示: install.packages('MuMIn') 可获取 R-squared\\n")
}}

# 按随机效应分组展示回归线
ggplot(df, aes(x = {x_var}, y = {dv}, color = {re})) +
  geom_point(alpha = 0.4, size = 2) +
  geom_smooth(method = "lm", se = FALSE, linewidth = 0.8) +
  labs(title = "混合效应模型: 各组回归线", x = "{x_var}", y = "{dv}") +
  theme_minimal()
ggsave("lmer_spaghetti.png", width = 10, height = 6)""".format(
            formula_full=formula_full, re=re, dv=dv, x_var=x_var)

    # ── 6. 生存分析 (survival) ──

    def _gen_survival(self, p: dict) -> str:
        time_f = p.get("timeField", "time")
        event_f = p.get("eventField", "status")
        gf = p.get("groupField", "")
        lines = [
            "# ===== 生存分析 (survival) =====",
            'cat("\\n========== 生存分析 ==========\\n")',
            "",
            "# 创建 Surv 对象: {}=时间, {}=事件(1=发生, 0=删失)".format(time_f, event_f),
            "surv_obj <- Surv(time = df${}, event = df${})".format(time_f, event_f),
            "",
            "# Kaplan-Meier 估计",
            "km_fit <- survfit(surv_obj ~ 1, data = df)",
            "print(km_fit)",
        ]
        if gf:
            lines.extend([
                "km_by_group <- survfit(surv_obj ~ df${}, data = df)".format(gf),
                "print(km_by_group)",
                "",
                "# Log-rank 检验 (组间差异)",
                "survdiff_result <- survdiff(surv_obj ~ df${}, data = df)".format(gf),
                "print(survdiff_result)",
                "",
                "# Cox 比例风险模型",
                "cox_model <- coxph(surv_obj ~ df${}, data = df)".format(gf),
            ])
        else:
            lines.extend([
                "",
                "# Cox 比例风险模型",
                "cox_model <- coxph(surv_obj ~ 1, data = df)",
            ])
        lines.extend([
            "print(summary(cox_model))",
            "",
            "# 生存曲线",
            "survminer::ggsurvplot(",
        ])
        if gf:
            lines.append("  km_by_group,")
        else:
            lines.append("  km_fit,")
        lines.extend([
            "  data = df,",
            "  pval = TRUE,",
            "  conf.int = TRUE,",
            "  risk.table = TRUE,",
            '  palette = "jco",',
            "  ggtheme = theme_minimal()",
            ")",
            'ggsave("survival_curve.png", width = 10, height = 8)',
        ])
        return "\n".join(lines)

    # ── 7. 相关分析 (corrplot) ──

    def _gen_correlation(self, p: dict) -> str:
        fields = p.get("fields", ["x1", "x2"])
        field_str = ", ".join(['"{}"'.format(f) for f in fields])
        return """# ===== 相关分析 =====
cat("\\n========== 相关矩阵 ==========\\n")

# 选取分析变量
cor_vars <- df[, c({field_str})]
cor_vars <- cor_vars[sapply(cor_vars, is.numeric)]

# Pearson 相关系数矩阵 + 显著性
cor_matrix <- cor(cor_vars, use = "pairwise.complete.obs", method = "pearson")
cat("Pearson 相关系数矩阵:\\n")
print(round(cor_matrix, 4))

# Spearman 秩相关
cor_spearman <- cor(cor_vars, use = "pairwise.complete.obs", method = "spearman")
cat("\\nSpearman 秩相关系数矩阵:\\n")
print(round(cor_spearman, 4))

# 相关矩阵可视化
png("correlation_matrix.png", width = 900, height = 800, res = 150)
corrplot::corrplot(cor_matrix,
  method = "color",
  type = "upper",
  addCoef.col = "black",
  tl.col = "black",
  tl.cex = 0.8,
  number.cex = 0.7,
  title = "Pearson 相关矩阵",
  mar = c(0, 0, 2, 0)
)
dev.off()

# 散点图矩阵 (2-6 个变量)
if (ncol(cor_vars) >= 2 && ncol(cor_vars) <= 6) {{
  panel_fn <- function(x, y) {{
    points(x, y, pch = 19, cex = 0.5, col = rgb(0,0,0,0.3))
    abline(lm(y ~ x), col = "red", lwd = 1)
  }}
  png("correlation_pairs.png", width = 1000, height = 900, res = 150)
  pairs(cor_vars, upper.panel = panel_fn,
    lower.panel = function(x, y) {{
      text(mean(range(x)), mean(range(y)),
        round(cor(x, y, use="pairwise"), 2), cex = 1.5)
    }})
  dev.off()
}}""".format(field_str=field_str)
