"""数据分析 Skill — 随机森林模块
集成学习：特征重要性、OOB误差、混淆矩阵、分类报告
"""
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report
from sklearn.preprocessing import StandardScaler
from modules.base import BaseAnalyzer


class RandomForestAnalyzer(BaseAnalyzer):
    """随机森林分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        dep_var = params.get("dependentVar", "")
        indep_vars = params.get("independentVars", [])
        n_estimators = int(params.get("nEstimators", 100) or 100)

        df = self.df
        text_lines = []
        tables = []
        charts_ = []
        all_stats = {}

        if not dep_var or not indep_vars:
            return {"text": "请选择目标变量和至少一个特征字段", "tables": [], "charts": [], "stats": {}}

        valid_indep = [v for v in indep_vars if v in df.columns]
        if dep_var not in df.columns or not valid_indep:
            return {"text": "所选字段不存在于数据中", "tables": [], "charts": [], "stats": {}}

        sub = df[[dep_var] + valid_indep].dropna()
        if len(sub) < 20:
            return {"text": f"有效样本量过小 (N={len(sub)}，建议 ≥ 50)", "tables": [], "charts": [], "stats": {}}

        y = sub[dep_var].values
        X = sub[valid_indep].values

        # 自动编码分类目标 / 连续变量二值化
        if not pd.api.types.is_numeric_dtype(y):
            classes_arr = np.unique(y)
            y_encoded = np.array([list(classes_arr).index(v) for v in y])
        else:
            classes_arr = np.unique(y)
            if len(classes_arr) > 10:
                median = np.median(y)
                y_encoded = (y > median).astype(int)
                classes_arr = np.array([0, 1])
            else:
                y_encoded = y

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        n = len(y)
        n_est = min(n_estimators, 500)

        try:
            rf = RandomForestClassifier(
                n_estimators=n_est, max_depth=10, min_samples_leaf=max(2, n // 100),
                oob_score=True, random_state=42, n_jobs=-1
            )
            rf.fit(X_scaled, y_encoded)
            y_pred = rf.predict(X_scaled)
            acc = accuracy_score(y_encoded, y_pred)
            oob_acc = rf.oob_score_
        except Exception as e:
            return {"text": f"随机森林训练失败: {e}", "tables": [], "charts": [], "stats": {}}

        text_lines.append("=== 随机森林分析 ===")
        text_lines.append(f"目标变量: {dep_var}")
        text_lines.append(f"特征 ({len(valid_indep)}个): {', '.join(valid_indep[:5])}{'...' if len(valid_indep) > 5 else ''}")
        text_lines.append(f"样本量: {n}, 树数量: {n_est}")
        text_lines.append(f"训练准确率: {acc:.4f} ({acc * 100:.1f}%)")
        text_lines.append(f"袋外(OOB)准确率: {oob_acc:.4f} ({oob_acc * 100:.1f}%)")

        # 特征重要性
        importances = rf.feature_importances_
        idx = np.argsort(importances)[::-1]
        imp_rows = []
        top_n = min(20, len(valid_indep))
        for i in idx[:top_n]:
            imp_rows.append([valid_indep[i], f"{importances[i]:.4f}", f"{importances[i] * 100:.1f}%"])
        tables.append({"title": f"特征重要性排名 (Top {top_n})", "headers": ["特征", "重要性", "占比"], "rows": imp_rows})

        # 混淆矩阵
        cm = confusion_matrix(y_encoded, y_pred)
        class_labels = [str(c) for c in classes_arr] if len(classes_arr) <= 10 else [f"类{i}" for i in range(len(classes_arr))]
        cm_rows = []
        for ri, row in enumerate(cm):
            cm_rows.append([f"实际 {class_labels[ri]}"] + [str(v) for v in row])
        tables.append({"title": "混淆矩阵", "headers": [""] + [f"预测 {l}" for l in class_labels], "rows": cm_rows})

        # 分类报告
        report = classification_report(y_encoded, y_pred, target_names=class_labels, output_dict=True, zero_division=0)
        report_rows = []
        for label, metrics in report.items():
            if isinstance(metrics, dict):
                report_rows.append([label, f"{metrics['precision']:.3f}", f"{metrics['recall']:.3f}", f"{metrics['f1-score']:.3f}", str(int(metrics['support']))])
        tables.append({"title": "分类报告", "headers": ["类别", "精确率", "召回率", "F1", "支持数"], "rows": report_rows})

        all_stats["accuracy"] = float(acc)
        all_stats["oob_accuracy"] = float(oob_acc)
        all_stats["n_estimators"] = int(n_est)
        all_stats["sampleSize"] = int(n)

        # 特征重要性图
        try:
            fig, ax = plt.subplots(figsize=(8, max(4, min(15, len(valid_indep)) * 0.35)))
            top_k = min(15, len(valid_indep))
            top_idx = idx[:top_k]
            top_imp = importances[top_idx]
            colors = plt.cm.Greens(0.3 + 0.6 * top_imp / max(top_imp))
            ax.barh([valid_indep[i] for i in top_idx][::-1], top_imp[::-1], color=colors[::-1])
            ax.set_xlabel("特征重要性 (MDI)")
            ax.set_title(f"随机森林特征重要性 — {dep_var}")
            p = self._save_chart(fig, f"rf-importance-{dep_var}")
            charts_.append(p)
        except Exception:
            pass

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts_, "stats": all_stats}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        safe = name.replace(" ", "_").replace("/", "_")
        path = chart_dir / f"{safe}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
