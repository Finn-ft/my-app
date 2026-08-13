"""数据分析 Skill — 决策树模块
分类决策树：特征重要性、树形文本、分类规则可视化
"""
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text, plot_tree
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report
from sklearn.preprocessing import StandardScaler
from modules.base import BaseAnalyzer


class DecisionTreeAnalyzer(BaseAnalyzer):
    """决策树分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        dep_var = params.get("dependentVar", "")
        indep_vars = params.get("independentVars", [])
        max_depth = int(params.get("maxDepth", 5) or 5)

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
        if len(sub) < 10:
            return {"text": f"有效样本量过小 (N={len(sub)})", "tables": [], "charts": [], "stats": {}}

        y = sub[dep_var].values
        X = sub[valid_indep].values

        # 自动编码分类目标 / 连续变量二值化
        if not pd.api.types.is_numeric_dtype(y):
            classes = np.unique(y)
            y_encoded = np.array([list(classes).index(v) for v in y])
        else:
            classes = np.unique(y)
            if len(classes) > 10:
                # 连续变量按中位数二值化
                median = np.median(y)
                y_encoded = (y > median).astype(int)
                classes = np.array([0, 1])
            else:
                y_encoded = y

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        try:
            tree = DecisionTreeClassifier(max_depth=max_depth, min_samples_leaf=max(2, len(sub) // 50), random_state=42)
            tree.fit(X_scaled, y_encoded)
            y_pred = tree.predict(X_scaled)
            acc = accuracy_score(y_encoded, y_pred)
        except Exception as e:
            return {"text": f"决策树训练失败: {e}", "tables": [], "charts": [], "stats": {}}

        n = len(y)
        text_lines.append("=== 决策树分析 ===")
        text_lines.append(f"目标变量: {dep_var}")
        text_lines.append(f"特征: {', '.join(valid_indep)}")
        text_lines.append(f"样本量: {n}, 最大深度: {max_depth}")
        text_lines.append(f"训练准确率: {acc:.4f} ({acc * 100:.1f}%)")
        text_lines.append(f"节点数: {tree.tree_.node_count}, 叶子数: {tree.get_n_leaves()}")

        # 特征重要性
        importances = tree.feature_importances_
        idx = np.argsort(importances)[::-1]
        imp_rows = []
        for i in idx:
            imp_rows.append([valid_indep[i], f"{importances[i]:.4f}", f"{importances[i] * 100:.1f}%"])
        tables.append({"title": "特征重要性排序", "headers": ["特征", "重要性", "占比"], "rows": imp_rows})

        # 混淆矩阵
        cm = confusion_matrix(y_encoded, y_pred)
        class_labels = [str(c) for c in classes] if len(classes) <= 10 else [f"类{i}" for i in range(len(classes))]
        cm_rows = []
        for ri, row in enumerate(cm):
            cm_rows.append([f"实际 {class_labels[ri]}"] + [str(v) for v in row])
        tables.append({"title": "混淆矩阵", "headers": [""] + [f"预测 {l}" for l in class_labels], "rows": cm_rows})

        all_stats["accuracy"] = float(acc)
        all_stats["n_nodes"] = int(tree.tree_.node_count)
        all_stats["n_leaves"] = int(tree.get_n_leaves())
        all_stats["sampleSize"] = int(n)

        # 树形图
        try:
            fig, ax = plt.subplots(figsize=(14, max(6, max_depth * 1.2)))
            plot_tree(tree, feature_names=valid_indep, class_names=class_labels, filled=True,
                      rounded=True, fontsize=8, ax=ax, max_depth=min(max_depth, 4))
            ax.set_title(f"决策树: {dep_var}")
            p = self._save_chart(fig, f"decision-tree-{dep_var}")
            charts_.append(p)
        except Exception:
            pass

        # 特征重要性条形图
        try:
            fig, ax = plt.subplots(figsize=(8, max(4, len(valid_indep) * 0.4)))
            colors = plt.cm.Blues(0.3 + 0.6 * importances[idx] / max(importances[idx]))
            ax.barh([valid_indep[i] for i in idx][::-1], importances[idx][::-1], color=colors[::-1])
            ax.set_xlabel("特征重要性")
            ax.set_title("特征重要性")
            p = self._save_chart(fig, f"dt-importance-{dep_var}")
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
