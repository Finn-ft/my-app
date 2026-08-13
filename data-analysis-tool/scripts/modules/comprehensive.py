"""数据分析 Skill — 综合报告模块

一键运行：描述统计 + 相关性 + 正态性检验 + 缺失分析 + 可视化。
"""
import numpy as np
import pandas as pd
from modules.base import BaseAnalyzer


class ComprehensiveAnalyzer(BaseAnalyzer):
    """综合报告分析器 — 自动运行多项分析并汇总。"""

    def analyze(self) -> dict:
        params = self.config.get("method", {}).get("params", {})
        ds = self.config.get("dataSource", {})
        fields = params.get("fields", ds.get("fields", []))
        df = self.df

        # 自动选择数值字段
        num_cols = df.select_dtypes(include=["number"]).columns.tolist()
        if not fields:
            fields = num_cols[:15] if num_cols else list(df.columns[:15])
        num_fields = [f for f in fields if f in num_cols]

        text_parts = []
        tables = []
        stats = {"sampleSize": len(df), "totalFields": len(df.columns),
                 "numericFields": len(num_cols), "categoricalFields": len(df.columns) - len(num_cols)}

        # ── 1. 数据概览 ──
        text_parts.append(f"=== 数据概览 ===\n样本量: {len(df)} 行 × {len(df.columns)} 列\n"
                          f"数值字段: {len(num_cols)} 个\n分类字段: {len(df.columns) - len(num_cols)} 个\n")

        # 字段类型分布
        type_counts = df.dtypes.value_counts()
        type_rows = [[str(k), int(v)] for k, v in type_counts.items()]
        tables.append({"title": "字段类型分布", "headers": ["类型", "数量"], "rows": type_rows})

        # ── 2. 缺失值分析 ──
        missing_info = []
        total_missing = 0
        for col in df.columns[:20]:
            n = int(df[col].isna().sum())
            pct = n / max(len(df), 1) * 100
            total_missing += n
            if n > 0:
                missing_info.append([str(col), n, f"{pct:.1f}%"])
        stats["totalMissing"] = total_missing
        stats["completeness"] = round((1 - total_missing / max(len(df) * len(df.columns), 1)) * 100, 1)

        if missing_info:
            missing_info.sort(key=lambda x: int(x[1]), reverse=True)
            tables.append({"title": f"缺失字段 ({len(missing_info)} 个)",
                           "headers": ["字段", "缺失数", "缺失率"], "rows": missing_info[:15]})
        text_parts.append(f"=== 数据质量 ===\n完整度: {stats['completeness']}%\n"
                          f"缺失单元格: {total_missing} 个\n")

        # ── 3. 描述统计 ──
        if num_fields:
            desc = df[num_fields[:10]].describe()
            desc_rows = []
            for f in num_fields[:10]:
                row = [f, f"{df[f].mean():.2f}", f"{df[f].std():.2f}",
                       f"{df[f].min():.2f}", f"{df[f].quantile(0.25):.2f}",
                       f"{df[f].quantile(0.5):.2f}", f"{df[f].quantile(0.75):.2f}",
                       f"{df[f].max():.2f}", str(int(df[f].isna().sum()))]
                desc_rows.append(row)
            tables.append({"title": "数值字段描述统计",
                           "headers": ["字段", "均值", "标准差", "最小值", "Q1", "中位数", "Q3", "最大值", "缺失"],
                           "rows": desc_rows})
            text_parts.append(f"=== 描述统计 ===\n已覆盖 {len(num_fields[:10])} 个数值字段\n")

        # ── 4. 相关性矩阵 ──
        if len(num_fields) >= 2:
            try:
                corr_df = df[num_fields[:10]].corr()
                # 提取显著相关对 (|r| > 0.5)
                strong_pairs = []
                for i in range(len(corr_df.columns)):
                    for j in range(i + 1, len(corr_df.columns)):
                        r = corr_df.iloc[i, j]
                        if abs(r) >= 0.5:
                            strong_pairs.append([corr_df.columns[i], corr_df.columns[j], f"{r:.3f}"])
                if strong_pairs:
                    strong_pairs.sort(key=lambda x: abs(float(x[2])), reverse=True)
                    tables.append({"title": f"强相关对 (|r|≥0.5, {len(strong_pairs)} 对)",
                                   "headers": ["字段A", "字段B", "相关系数"], "rows": strong_pairs})
                    text_parts.append(f"=== 相关性 ===\n发现 {len(strong_pairs)} 对强相关 (|r|≥0.5)\n")
                else:
                    text_parts.append("=== 相关性 ===\n未发现强相关对 (|r|≥0.5)\n")
                stats["correlation_pairs"] = len(strong_pairs)
            except Exception:
                pass

        # ── 5. 正态性检验 ──
        if num_fields:
            try:
                from scipy.stats import shapiro
                normal_results = []
                for f in num_fields[:8]:
                    data = df[f].dropna().values[:2000]  # Shapiro 限制 5000 样本
                    if len(data) >= 3:
                        stat, p = shapiro(data)
                        result = "正态" if p >= 0.05 else "非正态"
                        normal_results.append([f, f"{stat:.4f}", f"{p:.4f}", f"{'*' if p < 0.05 else ''} {result}"])
                if normal_results:
                    tables.append({"title": "Shapiro-Wilk 正态性检验",
                                   "headers": ["字段", "W统计量", "p值", "结论(*p<0.05非正态)"],
                                   "rows": normal_results})
                    normal_count = sum(1 for r in normal_results if "正态" in r[3] and "*" not in r[3])
                    text_parts.append(f"=== 正态性检验 ===\n{normal_count}/{len(normal_results)} 个字段符合正态分布\n")
                    stats["normal_fields"] = normal_count
            except Exception:
                pass

        # ── 汇总 ──
        summary = ["📊 综合报告",
                   f"样本量: {stats['sampleSize']} 行 × {stats['totalFields']} 列",
                   f"数据完整度: {stats.get('completeness', '?')}%",
                   f"强相关对: {stats.get('correlation_pairs', 0)} 对"]
        if "normal_fields" in stats:
            summary.append(f"正态字段: {stats['normal_fields']} 个")

        return {
            "text": "\n".join(summary) + "\n\n" + "\n".join(text_parts),
            "tables": tables,
            "charts": [],
            "stats": stats,
        }
