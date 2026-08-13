"""数据分析 Skill — 报告生成器

将分析结果组装为 Markdown 报告，嵌入 PNG 图表，写入文件系统。
"""

from pathlib import Path
import os
import matplotlib
matplotlib.use("Agg")  # 无 GUI 后端，跨平台兼容
import matplotlib.pyplot as plt


class Reporter:
    """Markdown 报告生成器。"""

    MAX_CHARTS = 10

    # 中文方法名映射
    METHOD_NAMES = {
        "descriptive": "描述统计",
        "hypothesis": "假设检验",
        "correlation": "关联分析",
        "regression": "回归分析",
        "timeseries": "时间序列分析",
        "clustering": "聚类与降维",
        "anomaly": "异常检测",
    }

    def __init__(self, config: dict):
        output = config.get("output", {})
        self.report_dir = Path(output.get("reportDir", "docs/analysis/"))
        self.chart_dir = self.report_dir / "images"
        self.max_charts = output.get("maxCharts", self.MAX_CHARTS)
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.chart_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, analysis_data: dict, method_type: str) -> str:
        """生成 Markdown 报告文件。

        Args:
            analysis_data: 分析结果（含 text/tables/charts/warnings）
            method_type: 分析方法类型

        Returns:
            报告文件路径
        """
        ds = self.config.get("dataSource", {})
        method_name = self.METHOD_NAMES.get(method_type, method_type)
        module_name = ds.get("module", "unknown")
        table_name = ds.get("table", "unknown")

        # 文件命名
        timestamp = self._timestamp()
        report_name = f"{timestamp}-{module_name}-{method_name}-报告.md"
        report_path = self.report_dir / report_name

        # 图表截断
        charts = analysis_data.get("charts", [])
        truncated = len(charts) > self.max_charts
        display_charts = charts[: self.max_charts]

        # 组装 Markdown
        lines = []
        lines.append(f"# {method_name}分析报告\n")
        lines.append("| 项目 | 内容 |")
        lines.append("|------|------|")
        lines.append(f"| **分析时间** | {self._timestamp()} |")
        lines.append(f"| **分析方法** | {method_name} |")
        lines.append(f"| **数据来源** | {module_name}.{table_name} |")
        lines.append(f"| **有效样本量** | N = {analysis_data.get('stats', {}).get('sampleSize', 'N/A')} |")
        lines.append("")

        # 一、分析结果
        lines.append("## 一、分析结果\n")
        lines.append("### 1.1 统计输出\n")
        lines.append("```")
        lines.append(analysis_data.get("text", "（无统计输出）"))
        lines.append("```\n")

        # 1.2 表格
        tables = analysis_data.get("tables", [])
        if tables:
            lines.append("### 1.2 统计表格\n")
            for tbl in tables:
                lines.append(f"**{tbl.get('title', '')}**\n")
                headers = tbl.get("headers", [])
                rows = tbl.get("rows", [])
                if headers:
                    lines.append("| " + " | ".join(str(h) for h in headers) + " |")
                    lines.append("|" + "|".join(["------"] * len(headers)) + "|")
                    for row in rows:
                        lines.append("| " + " | ".join(str(c) for c in row) + " |")
                lines.append("")

        # 1.3 图表
        if display_charts:
            lines.append("### 1.3 可视化图表\n")
            for i, chart_path in enumerate(display_charts):
                rel_path = os.path.relpath(chart_path, self.report_dir)
                lines.append(f"![图表{i+1}]({rel_path})\n")

        # 二、分析摘要
        lines.append("## 二、分析摘要\n")
        warnings = analysis_data.get("warnings", [])
        if warnings:
            for w in warnings:
                lines.append(f"- ⚠️ {w}")
        else:
            lines.append("分析过程无异常。")
        lines.append("")

        if truncated:
            lines.append(
                f"> **注意：** 图表数量超过上限（{self.max_charts}张），"
                f"仅展示前{self.max_charts}张，完整图表请联系管理员获取。\n"
            )

        lines.append(f"---\n*本报告由数据分析 Skill 自动生成 | {self._timestamp()}*")

        # 写入文件
        report_path.write_text("\n".join(lines), encoding="utf-8")
        return str(report_path)

    def save_chart(self, fig: plt.Figure, name: str) -> str:
        """保存 matplotlib 图表为 PNG。

        Args:
            fig: matplotlib Figure 对象
            name: 图表描述名（用于文件命名）

        Returns:
            PNG 文件绝对路径
        """
        safe_name = name.replace(" ", "_").replace("/", "_")
        chart_path = self.chart_dir / f"{self._timestamp()}-{safe_name}.png"
        fig.savefig(str(chart_path), dpi=150, bbox_inches="tight")
        plt.close(fig)
        return str(chart_path)

    def _timestamp(self) -> str:
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @property
    def config(self):
        return self._config

    @config.setter
    def config(self, value):
        self._config = value
