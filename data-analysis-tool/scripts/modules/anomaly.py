"""数据分析 Skill — 异常检测模块

Z-score / IQR 规则 / Isolation Forest。
"""

import numpy as np
from scipy import stats
from sklearn.ensemble import IsolationForest
import matplotlib.pyplot as plt
from modules.base import BaseAnalyzer


class AnomalyAnalyzer(BaseAnalyzer):
    """异常检测分析器。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        sub_method = params.get("subMethod", "zscore")
        fields = params.get("fields", ds.get("fields", []))

        df = self.df
        text_lines = []
        tables = []
        charts = []
        all_stats = {"sampleSize": len(df)}

        if sub_method == "zscore":
            result = self._zscore(df, fields, params)
        elif sub_method == "iqr":
            result = self._iqr(df, fields, params)
        elif sub_method == "isolation_forest":
            result = self._isolation_forest(df, fields, params)
        else:
            result = {"text": f"Unknown: {sub_method}", "tables": [], "charts": [], "stats": {}}

        text_lines.append(result.get("text", ""))
        tables.extend(result.get("tables", []))
        charts.extend(result.get("charts", []))
        all_stats.update(result.get("stats", {}))

        return {"text": "\n".join(text_lines), "tables": tables, "charts": charts, "stats": all_stats}

    def _zscore(self, df, fields: list[str], params: dict) -> dict:
        threshold = params.get("threshold", 3.0)
        if threshold <= 0:
            return {"text": f"Z-score 阈值须为正数，当前值: {threshold}", "tables": [], "charts": [], "stats": {}}

        text = f"Z-score 异常检测 (threshold={threshold}):\n\n"
        all_anomalies = []
        stats_data = {}

        for field in fields:
            series = df[field].dropna()
            z = stats.zscore(series, nan_policy="omit")
            anomaly_idx = np.where(np.abs(z) > threshold)[0]
            count = len(anomaly_idx)
            pct = count / len(series) * 100
            text += f"  {field}: {count} 个异常 ({pct:.1f}%), N={len(series)}\n"
            all_anomalies.extend([(field, int(i), float(series.iloc[i]), float(z[i])) for i in anomaly_idx])
            stats_data[field] = {"anomaly_count": count, "anomaly_pct": round(pct, 2), "N": len(series)}

        rows = [[field, str(stats_data[field]["anomaly_count"]), f"{stats_data[field]['anomaly_pct']:.1f}%", str(stats_data[field]["N"])] for field in fields]

        # 异常得分分布图
        charts_out = []
        for field in fields:
            try:
                series = df[field].dropna()
                z = stats.zscore(series, nan_policy="omit")
                fig, axes = plt.subplots(1, 2, figsize=(14, 5))
                axes[0].hist(z, bins="auto", edgecolor="white", alpha=0.8, color="steelblue")
                axes[0].axvline(x=threshold, color="red", linestyle="--", label=f"+{threshold}σ")
                axes[0].axvline(x=-threshold, color="red", linestyle="--", label=f"-{threshold}σ")
                axes[0].set_xlabel("Z-score"); axes[0].set_ylabel("Frequency")
                axes[0].set_title(f"{field} Z-score Distribution"); axes[0].legend()
                axes[1].scatter(range(len(z)), z, alpha=0.6, s=8, color="steelblue")
                axes[1].axhline(y=threshold, color="red", linestyle="--")
                axes[1].axhline(y=-threshold, color="red", linestyle="--")
                anom_idx = np.where(np.abs(z) > threshold)[0]
                axes[1].scatter(anom_idx, z.iloc[anom_idx] if hasattr(z, 'iloc') else z[anom_idx],
                                color="red", s=30, edgecolors="black", label=f"Anomalies ({len(anom_idx)})")
                axes[1].set_xlabel("Index"); axes[1].set_ylabel("Z-score")
                axes[1].set_title(f"{field} Anomaly Scatter"); axes[1].legend()
                chart_path = self._save_chart(fig, f"anomaly-zscore-{field}")
                charts_out.append(chart_path)
            except Exception:
                pass
        return {"text": text, "tables": [{"title": f"Z-score 异常检测 (threshold={threshold})", "headers": ["字段", "异常数量", "异常占比", "样本量"], "rows": rows}], "charts": charts_out, "stats": {"by_field": stats_data}}

    def _iqr(self, df, fields: list[str], params: dict) -> dict:
        multiplier = params.get("iqrMultiplier", 1.5)
        if multiplier <= 0:
            return {"text": f"IQR 倍数须为正数，当前值: {multiplier}", "tables": [], "charts": [], "stats": {}}

        text = f"IQR 规则异常检测 (multiplier={multiplier}):\n\n"
        stats_data = {}

        for field in fields:
            series = df[field].dropna()
            q1, q3 = series.quantile([0.25, 0.75])
            iqr = q3 - q1
            lower = q1 - multiplier * iqr
            upper = q3 + multiplier * iqr
            low_count = (series < lower).sum()
            high_count = (series > upper).sum()
            total = low_count + high_count
            text += f"  {field}: Q1={q1:.2f}, Q3={q3:.2f}, IQR={iqr:.2f}\n"
            text += f"    Lower bound={lower:.2f}, Upper bound={upper:.2f}\n"
            text += f"    异常: {low_count} (下限) + {high_count} (上限) = {total} 个\n"
            stats_data[field] = {"q1": float(q1), "q3": float(q3), "iqr": float(iqr), "lower": float(lower), "upper": float(upper), "low_count": int(low_count), "high_count": int(high_count), "total": int(total)}

        # IQR 箱线图可视化
        charts_out = []
        for field in fields:
            try:
                series = df[field].dropna()
                fig, ax = plt.subplots(figsize=(8, 5))
                bp = ax.boxplot(series, vert=True, patch_artist=True, widths=0.5)
                bp['boxes'][0].set_facecolor('steelblue')
                bp['boxes'][0].set_alpha(0.6)
                ax.set_ylabel(field)
                ax.set_title(f"{field} IQR Box Plot (multiplier={multiplier})")
                ax.set_xticklabels([field])
                chart_path = self._save_chart(fig, f"anomaly-iqr-{field}")
                charts_out.append(chart_path)
            except Exception:
                pass
        return {"text": text, "tables": [{"title": f"IQR 规则 (multiplier={multiplier})", "headers": ["字段", "Q1", "Q3", "IQR", "下限", "上限", "异常(下)", "异常(上)", "总异常"], "rows": [[field, f"{s['q1']:.2f}", f"{s['q3']:.2f}", f"{s['iqr']:.2f}", f"{s['lower']:.2f}", f"{s['upper']:.2f}", str(s['low_count']), str(s['high_count']), str(s['total'])] for field, s in stats_data.items()]}], "charts": charts_out, "stats": {"by_field": stats_data}}

    def _isolation_forest(self, df, fields: list[str], params: dict) -> dict:
        contamination = params.get("contamination", 0.05)
        if not 0.01 <= contamination <= 0.20:
            return {"text": f"异常比例应在 0.01 至 0.20 之间，当前值: {contamination}", "tables": [], "charts": [], "stats": {}}

        X = df[fields].dropna().values
        clf = IsolationForest(contamination=contamination, random_state=42)
        labels = clf.fit_predict(X)
        scores = clf.decision_function(X)
        anomaly_count = (labels == -1).sum()
        pct = anomaly_count / len(labels) * 100

        text = f"Isolation Forest 异常检测 (contamination={contamination}):\n"
        text += f"  异常: {anomaly_count} 个 ({pct:.1f}%), 正常: {len(labels) - anomaly_count} 个\n"

        # 散点图（前两个维度）
        charts_out = []
        if X.shape[1] >= 2:
            fig, ax = plt.subplots(figsize=(10, 6))
            normal = labels == 1
            anomaly = labels == -1
            ax.scatter(X[normal, 0], X[normal, 1], c="blue", alpha=0.5, label="Normal", s=20)
            ax.scatter(X[anomaly, 0], X[anomaly, 1], c="red", alpha=0.8, label="Anomaly", s=40, edgecolors="black")
            ax.set_xlabel(fields[0]); ax.set_ylabel(fields[1]); ax.legend(); ax.set_title("Isolation Forest Anomaly Detection")
            chart_path = self._save_chart(fig, "isolation-forest")
            charts_out.append(chart_path)

        # 异常得分分布直方图
        try:
            fig2, ax2 = plt.subplots(figsize=(10, 5))
            ax2.hist(scores[labels == 1], bins=20, alpha=0.7, color="blue", label="Normal", edgecolor="white")
            ax2.hist(scores[labels == -1], bins=20, alpha=0.7, color="red", label="Anomaly", edgecolor="white")
            ax2.axvline(x=0, color="black", linestyle="--", linewidth=1)
            ax2.set_xlabel("Anomaly Score"); ax2.set_ylabel("Frequency")
            ax2.set_title("Isolation Forest Anomaly Score Distribution"); ax2.legend()
            chart_path2 = self._save_chart(fig2, "isolation-forest-scores")
            charts_out.append(chart_path2)
        except Exception:
            pass

        return {"text": text, "tables": [{"title": "Isolation Forest", "headers": ["统计量", "值"], "rows": [["异常数量", str(anomaly_count)], ["异常占比", f"{pct:.1f}%"], ["正常数量", str(len(labels)-anomaly_count)], ["预期比例", f"{contamination*100:.1f}%"]]}], "charts": charts_out, "stats": {"anomaly_count": int(anomaly_count), "anomaly_pct": round(pct, 2), "contamination": contamination}}

    def _save_chart(self, fig, name: str) -> str:
        from pathlib import Path
        chart_dir = Path("docs/analysis/images")
        chart_dir.mkdir(parents=True, exist_ok=True)
        path = chart_dir / f"{name.replace(' ', '_')}.png"
        fig.savefig(str(path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(path)
