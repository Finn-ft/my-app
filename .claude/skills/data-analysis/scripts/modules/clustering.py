"""数据分析 Skill — 聚类与降维模块

K-means 聚类 / 层次聚类（树状图）/ PCA 降维。
"""

import numpy as np
from scipy import stats
from scipy.cluster.hierarchy import linkage, dendrogram, fcluster
from sklearn.cluster import KMeans, DBSCAN
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class ClusteringAnalyzer(BaseAnalyzer):
    """聚类与降维分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        sub_method = params.get("subMethod", "kmeans")
        fields = params.get("fields", ds.get("fields", []))

        df = self.df
        # NaN 对齐：用 valid_mask 保证结果数组长度 = DataFrame 长度
        valid_mask = df[fields].notna().all(axis=1)
        X = df.loc[valid_mask, fields].values
        text_lines = []
        tables = []
        charts = []
        all_stats = {"sampleSize": len(X)}

        if sub_method == "kmeans":
            result = self._kmeans(X, params, valid_mask, len(df))
        elif sub_method == "hierarchical":
            result = self._hierarchical(X, params)
        elif sub_method == "pca":
            result = self._pca(X, params, valid_mask, len(df))
        elif sub_method == "dbscan":
            result = self._dbscan(X, params, valid_mask, len(df))
        else:
            result = {"text": f"Unknown: {sub_method}", "tables": [], "charts": [], "stats": {}}

        text_lines.append(result.get("text", ""))
        tables.extend(result.get("tables", []))
        charts.extend(result.get("charts", []))
        all_stats.update(result.get("stats", {}))

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _kmeans(self, X: np.ndarray, params: dict, valid_mask: np.ndarray = None, n_total: int = 0) -> dict:
        k = params.get("k", 3)
        if not isinstance(k, int) or k < 1 or k > len(X):
            return {"text": f"K值应为正整数且不超过样本量（当前样本量: {len(X)}），当前K值: {k}", "tables": [], "charts": [], "stats": {}}

        kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = kmeans.fit_predict(X)
        centroids = kmeans.cluster_centers_

        text = f"K-means 聚类 (K={k}):\n"
        counts = np.bincount(labels)
        for i in range(k):
            text += f"  簇 {i}: {counts[i]} 个样本, 质心 = {centroids[i]}\n"
        text += f"Inertia: {kmeans.inertia_:.4f}\n"

        # 散点图（前两个维度）
        fig, ax = plt.subplots(figsize=(10, 6))
        scatter = ax.scatter(X[:, 0], X[:, 1], c=labels, cmap="viridis", alpha=0.7)
        ax.scatter(centroids[:, 0], centroids[:, 1], c="red", marker="x", s=200, linewidths=3)
        ax.set_xlabel(self.config.get("dataSource", {}).get("fields", ["x1","x2"])[0])
        ax.set_ylabel(self.config.get("dataSource", {}).get("fields", ["x1","x2"])[1] if len(self.config.get("dataSource", {}).get("fields", [])) > 1 else "x2")
        ax.set_title(f"K-means Clustering (K={k})")
        plt.colorbar(scatter, label="Cluster")
        chart_path = self._save_chart(fig, f"kmeans-k{k}")
        rows = [[f"簇 {i}", str(counts[i]), str(centroids[i])] for i in range(k)]

        # 派生列：簇标签（完整长度，NaN 填充无效行）
        derived_columns = {}
        if valid_mask is not None and n_total > 0:
            full_labels = np.full(n_total, np.nan)
            full_labels[valid_mask.values] = labels
            derived_columns["cluster_label"] = {
                "data": full_labels.tolist(),
                "origin": f"clustering:kmeans:k{k}",
                "type": "cluster_label"
            }

        return {"text": text, "tables": [{"title": f"K-means 聚类 (K={k})", "headers": ["簇", "样本量", "质心"], "rows": rows}], "charts": [chart_path], "stats": {"k": k, "inertia": float(kmeans.inertia_), "labels": labels.tolist(), "_derived_columns": derived_columns}}

    def _hierarchical(self, X: np.ndarray, params: dict) -> dict:
        method = params.get("linkage", "ward")
        method_map = {"ward": "ward", "average": "average", "complete": "complete", "single": "single"}
        linkage_method = method_map.get(method, "ward")

        Z = linkage(X, method=linkage_method)
        fig, ax = plt.subplots(figsize=(14, 6))
        dendrogram(Z, ax=ax)
        ax.set_title(f"Hierarchical Clustering Dendrogram ({method})")
        ax.set_xlabel("Sample Index")
        ax.set_ylabel("Distance")
        chart_path = self._save_chart(fig, f"dendrogram-{method}")

        text = f"层次聚类 (linkage={method}):\n"
        text += f"共 {len(X)} 个样本参与聚类\n"
        text += "树状图展示了样本的层次聚类结构，纵轴为合并距离"

        return {"text": text, "tables": [], "charts": [chart_path], "stats": {"method": method, "n_samples": len(X)}}

    def _pca(self, X: np.ndarray, params: dict, valid_mask: np.ndarray = None, n_total: int = 0) -> dict:
        n_components = params.get("nComponents") or params.get("k")
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)
        pca = PCA(n_components=n_components)
        pca.fit(X_scaled)
        scores = pca.transform(X_scaled)

        text = "PCA 主成分分析:\n已自动进行标准化处理（均值为0，标准差为1）\n\n"
        text += f"{'PC':<6} {'Eigenvalue':<12} {'Variance %':<12} {'Cumulative %':<12}\n"
        cumsum = 0
        for i, (ev, vr) in enumerate(zip(pca.explained_variance_, pca.explained_variance_ratio_)):
            cumsum += vr
            text += f"PC{i+1:<5} {ev:<12.4f} {vr*100:<12.2f} {cumsum*100:<12.2f}\n"

        # 载荷矩阵
        fields = self.config.get("dataSource", {}).get("fields", [f"Var{i+1}" for i in range(X.shape[1])])
        text += "\n载荷矩阵 (Loadings):\n"
        text += f"{'Variable':<12} " + " ".join(f"PC{i+1:<10}" for i in range(pca.n_components_)) + "\n"
        for i, field in enumerate(fields[:X.shape[1]]):
            text += f"{field:<12} " + " ".join(f"{pca.components_[j, i]:<10.4f}" for j in range(pca.n_components_)) + "\n"

        # 散点图（前两个主成分）
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.scatter(scores[:, 0], scores[:, 1], alpha=0.7)
        ax.set_xlabel(f"PC1 ({pca.explained_variance_ratio_[0]*100:.1f}%)")
        ax.set_ylabel(f"PC2 ({pca.explained_variance_ratio_[1]*100:.1f}%)" if pca.n_components_ >= 2 else "PC2")
        ax.set_title("PCA Score Plot")
        chart_path = self._save_chart(fig, "pca-scores")
        charts = [chart_path]

        # 碎石图 (Scree Plot) — 展示各主成分方差解释率及累计
        fig2, ax2 = plt.subplots(figsize=(10, 6))
        comps = range(1, pca.n_components_ + 1)
        bars = ax2.bar(comps, pca.explained_variance_ratio_ * 100, alpha=0.8, color="steelblue", label="Individual")
        line = ax2.plot(comps, np.cumsum(pca.explained_variance_ratio_) * 100, "r-o",
                        linewidth=2, markersize=8, label="Cumulative")
        for i, (v, cv) in enumerate(zip(pca.explained_variance_ratio_, np.cumsum(pca.explained_variance_ratio_))):
            ax2.text(i + 1, v * 100 + 1.5, f"{v*100:.1f}%", ha="center", fontsize=9)
        ax2.set_xlabel("Principal Component")
        ax2.set_ylabel("Variance Explained (%)")
        ax2.set_title("PCA Scree Plot (碎石图)")
        ax2.set_xticks(comps)
        ax2.legend(loc="center right")
        chart_path2 = self._save_chart(fig2, "pca-scree-碎石图")
        charts.append(chart_path2)

        rows = [[f"PC{i+1}", f"{pca.explained_variance_[i]:.4f}", f"{pca.explained_variance_ratio_[i]*100:.2f}%", f"{np.cumsum(pca.explained_variance_ratio_)[i]*100:.2f}%"] for i in range(pca.n_components_)]

        # 派生列：PC 得分（完整长度，NaN 填充无效行）
        derived_columns = {}
        if valid_mask is not None and n_total > 0:
            for i in range(pca.n_components_):
                full_scores = np.full(n_total, np.nan)
                full_scores[valid_mask.values] = scores[:, i]
                derived_columns[f"PC{i+1}"] = {
                    "data": full_scores.tolist(),
                    "origin": f"clustering:pca:n{pca.n_components_}",
                    "type": "pc_score"
                }

        return {"text": text, "tables": [{"title": "PCA 主成分", "headers": ["主成分", "特征值", "方差解释率", "累计方差解释率"], "rows": rows}], "charts": charts, "stats": {"n_components": pca.n_components_, "explained_variance_ratio": pca.explained_variance_ratio_.tolist(), "_derived_columns": derived_columns}}

    def _dbscan(self, X: np.ndarray, params: dict, valid_mask: np.ndarray = None, n_total: int = 0) -> dict:
        """DBSCAN 密度聚类。"""
        eps = float(params.get("eps", 0.5) or 0.5)
        min_samples = int(params.get("minSamples", 5) or 5)
        if valid_mask is None:
            valid_mask = np.ones(len(X), dtype=bool)

        X_scaled = StandardScaler().fit_transform(X)
        db = DBSCAN(eps=eps, min_samples=min_samples)
        labels = db.fit_predict(X_scaled)

        n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
        n_noise = int(sum(labels == -1))

        text = []
        text.append("=== DBSCAN 密度聚类 ===")
        text.append(f"参数: eps={eps}, min_samples={min_samples}")
        text.append(f"发现簇数: {n_clusters}")
        text.append(f"噪声点数: {n_noise} ({(n_noise / len(labels) * 100):.1f}%)")
        text.append(f"总样本: {len(labels)}")
        if n_clusters == 0:
            text.append("警告: 未发现任何簇，请调大 eps 或减小 min_samples")

        # 各簇大小
        cluster_sizes = {}
        for lbl in np.unique(labels):
            if lbl == -1:
                cluster_sizes["噪声"] = n_noise
            else:
                cluster_sizes[f"簇{lbl + 1}"] = int(sum(labels == lbl))
        rows = [[k, str(v)] for k, v in cluster_sizes.items()]
        tables = [{"title": "DBSCAN 聚类结果", "headers": ["簇", "样本数"], "rows": rows}]

        # 散点图 (前两个维度)
        charts = []
        try:
            fig, ax = plt.subplots(figsize=(8, 6))
            unique_labels = np.unique(labels)
            colors = plt.cm.tab10(np.linspace(0, 1, len(unique_labels)))
            for lbl, color in zip(unique_labels, colors):
                mask = labels == lbl
                name = "噪声" if lbl == -1 else f"簇{lbl + 1}"
                marker = "x" if lbl == -1 else "o"
                ax.scatter(X_scaled[mask, 0], X_scaled[mask, 1], c=[color], label=name, marker=marker, alpha=0.7, s=30)
            ax.set_title(f"DBSCAN 聚类 (eps={eps})")
            ax.legend(fontsize=8, loc="best")
            p = self._save_chart(fig, "dbscan-clusters")
            charts.append(p)
        except Exception:
            pass

        # 派生列
        full_labels = np.full(n_total, np.nan)
        full_labels[valid_mask] = labels
        derived = {"_derived_columns": {f"dbscan_cluster": {
            "data": full_labels.tolist(), "origin": f"DBSCAN (eps={eps})", "type": "cluster_label"
        }}}

        return {"text": "\n".join(text), "tables": tables, "charts": charts, "stats": {"n_clusters": n_clusters, "n_noise": n_noise, "eps": eps, "min_samples": min_samples, "_derived_columns": derived["_derived_columns"]}}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        path = chart_dir / f"{name.replace(' ', '_')}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
