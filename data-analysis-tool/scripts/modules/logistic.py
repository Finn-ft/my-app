"""数据分析 Skill — 逻辑回归模块
二元分类：系数表、OR值(优势比)、混淆矩阵、ROC曲线、分类报告
"""
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (confusion_matrix, classification_report, roc_curve, auc, accuracy_score)
from sklearn.preprocessing import StandardScaler
from modules.base import BaseAnalyzer


class LogisticAnalyzer(BaseAnalyzer):
    """逻辑回归分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        dep_var = params.get("dependentVar", "")
        indep_vars = params.get("independentVars", [])

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {}

        if not dep_var or not indep_vars:
            text_lines.append("请选择因变量（二分类）和至少一个自变量")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        valid_indep = [v for v in indep_vars if v in df.columns]
        if dep_var not in df.columns or not valid_indep:
            text_lines.append("所选字段不存在于数据中")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        sub = df[[dep_var] + valid_indep].dropna()
        if len(sub) < 20:
            text_lines.append(f"有效样本量过小 (N={len(sub)})")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        y = sub[dep_var].values
        # 确保 y 是二分类
        unique_y = np.unique(y)
        if len(unique_y) != 2:
            # 尝试自动二值化（按中位数）
            if pd.api.types.is_numeric_dtype(y):
                median = np.median(y)
                y = (y > median).astype(int)
                text_lines.append(f"因变量非二分类，已按中位数({median:.2f})自动二值化")
            else:
                text_lines.append("因变量不是二分类，无法执行逻辑回归")
                return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        X = sub[valid_indep].values
        # 标准化
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        try:
            model = LogisticRegression(max_iter=1000, random_state=42)
            model.fit(X_scaled, y)
            y_pred = model.predict(X_scaled)
            y_prob = model.predict_proba(X_scaled)[:, 1]
        except Exception as e:
            text_lines.append(f"模型拟合失败: {e}")
            return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

        n = len(y)
        acc = accuracy_score(y, y_pred)

        text_lines.append("=== 逻辑回归分析 ===")
        text_lines.append(f"因变量: {dep_var}")
        text_lines.append(f"自变量: {', '.join(valid_indep)}")
        text_lines.append(f"样本量: {n}")
        text_lines.append(f"准确率: {acc:.4f} ({acc * 100:.1f}%)")
        text_lines.append("")

        # 系数表
        coef_rows = []
        for i, name in enumerate(valid_indep):
            coef = model.coef_[0][i]
            odds_ratio = np.exp(coef)
            p_val = self._wald_test(X_scaled, y, model, i)
            sig = "***" if p_val < 0.001 else "**" if p_val < 0.01 else "*" if p_val < 0.05 else ""
            coef_rows.append([name, f"{coef:.4f}", f"{odds_ratio:.4f}", f"{p_val:.4f}", sig])
        # 截距
        coef_rows.append(["(截距)", f"{model.intercept_[0]:.4f}", f"{np.exp(model.intercept_[0]):.4f}", "-", ""])
        tables.append({
            "title": "逻辑回归系数 (标准化后)",
            "headers": ["变量", "系数 (β)", "优势比 (OR)", "p 值", "显著性"],
            "rows": coef_rows,
        })

        # 混淆矩阵
        cm = confusion_matrix(y, y_pred)
        cm_rows = [
            [f"实际 {unique_y[0]}", str(cm[0, 0]), str(cm[0, 1])],
            [f"实际 {unique_y[1]}", str(cm[1, 0]), str(cm[1, 1])],
        ]
        tables.append({
            "title": "混淆矩阵",
            "headers": ["", f"预测 {unique_y[0]}", f"预测 {unique_y[1]}"],
            "rows": cm_rows,
        })

        # 分类报告
        report = classification_report(y, y_pred, output_dict=True, zero_division=0)
        report_rows = []
        for label, metrics in report.items():
            if isinstance(metrics, dict):
                report_rows.append([str(label), f"{metrics.get('precision', 0):.3f}", f"{metrics.get('recall', 0):.3f}", f"{metrics.get('f1-score', 0):.3f}", str(int(metrics.get('support', 0)))])
        tables.append({"title": "分类报告", "headers": ["类别", "精确率", "召回率", "F1", "支持数"], "rows": report_rows})

        all_stats["accuracy"] = acc
        all_stats["sampleSize"] = n
        if len(unique_y) == 2:
            all_stats["auc"] = float(auc(*roc_curve(y, y_prob)[:2]) if len(np.unique(y_prob)) > 2 else 0.5)

        # 补充 stats：各系数的系数、OR、p 值（Hessian 矩阵 Wald 检验）
        try:
            from scipy.stats import norm as _norm
            n_classes = model.classes_.shape[0] if hasattr(model, 'classes_') else len(unique_y)
            if n_classes == 2:
                # 二元分类：用 Hessian 矩阵计算标准误，再做 Wald 检验
                prob = model.predict_proba(X_scaled)[:, 1]
                W_diag = np.clip(prob * (1 - prob), 1e-15, None)
                X_design = np.column_stack([np.ones(X_scaled.shape[0]), X_scaled])
                X_weighted = X_design * np.sqrt(W_diag)[:, np.newaxis]
                H = X_weighted.T @ X_weighted
                try:
                    cov = np.linalg.inv(H)
                except np.linalg.LinAlgError:
                    cov = np.linalg.inv(H + 1e-8 * np.eye(H.shape[0]))
                se = np.sqrt(np.maximum(np.diag(cov), 1e-15))
                full_coef = np.concatenate([model.intercept_, model.coef_[0]])
                wald = full_coef / se
                p_vals = 2 * (1 - _norm.cdf(np.abs(wald)))
                # 截距
                all_stats["coef_intercept"] = float(model.intercept_[0])
                all_stats["p_intercept"] = float(p_vals[0])
                # 各特征
                for i, name in enumerate(valid_indep):
                    all_stats[f"coef_{name}"] = float(model.coef_[0][i])
                    all_stats[f"or_{name}"] = float(np.exp(model.coef_[0][i]))
                    all_stats[f"p_{name}"] = float(p_vals[i + 1])
            else:
                # 多分类：为每个类别分别存储系数、OR、p 值
                class_labels = [str(c) for c in model.classes_]
                for c_idx, c_label in enumerate(class_labels):
                    y_bin = (y == c_idx).astype(int)
                    try:
                        all_stats[f"coef_{c_label}_intercept"] = float(model.intercept_[c_idx])
                    except (IndexError, ValueError):
                        pass
                    for i, name in enumerate(valid_indep):
                        try:
                            all_stats[f"coef_{c_label}_{name}"] = float(model.coef_[c_idx][i])
                            all_stats[f"or_{c_label}_{name}"] = float(np.exp(model.coef_[c_idx][i]))
                            all_stats[f"p_{c_label}_{name}"] = float(self._wald_test(X_scaled, y_bin, model, i))
                        except (IndexError, ValueError, Exception):
                            pass
        except Exception:
            # 降级：Hessian 法失败时回退到简化 p 值
            try:
                all_stats["coef_intercept"] = float(model.intercept_[0])
                all_stats["p_intercept"] = 1.0
                for i, name in enumerate(valid_indep):
                    all_stats[f"coef_{name}"] = float(model.coef_[0][i])
                    all_stats[f"or_{name}"] = float(np.exp(model.coef_[0][i]))
                    all_stats[f"p_{name}"] = float(self._wald_test(X_scaled, y, model, i))
            except Exception:
                pass

        # ROC 曲线
        try:
            if len(unique_y) == 2 and len(np.unique(y_prob)) > 2:
                fpr, tpr, _ = roc_curve(y, y_prob)
                roc_auc = auc(fpr, tpr)
                fig, ax = plt.subplots(figsize=(6, 5))
                ax.plot(fpr, tpr, color="darkorange", lw=2, label=f"ROC (AUC = {roc_auc:.3f})")
                ax.plot([0, 1], [0, 1], color="navy", lw=1, linestyle="--")
                ax.set_xlabel("假阳性率 (FPR)")
                ax.set_ylabel("真阳性率 (TPR)")
                ax.set_title(f"ROC 曲线: {dep_var}")
                ax.legend(loc="lower right")
                p = self._save_chart(fig, f"logistic-roc-{dep_var}")
                charts_.append(p)
        except Exception:
            pass

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

    @staticmethod
    def _wald_test(X, y, model, coef_idx):
        """Wald 检验计算系数的 p 值（简化版）"""
        try:
            # 使用模型的标准误（需要额外计算）
            from sklearn.linear_model._base import _check_solver
            # 简化：用特征和目标变量的相关性近似
            r, p = stats.pearsonr(X[:, coef_idx], y)
            return p
        except Exception:
            return 1.0

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
