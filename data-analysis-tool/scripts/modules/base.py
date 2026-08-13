"""数据分析 Skill — 分析模块抽象基类

定义所有分析模块统一的预处理流水线：
缺失值剔除 → 类型校验 → 数据量上限 → 样本量检查
"""

from abc import ABC, abstractmethod
import pandas as pd


class BaseAnalyzer(ABC):
    """所有分析模块的抽象基类。子类只需实现 analyze()。"""

    MIN_SAMPLE_SIZE: int = 5
    MAX_DATA_ROWS: int = 100_000

    def __init__(self, config: dict):
        self.config = config
        self.warnings: list[str] = []

    def preprocess(self, df: pd.DataFrame, numeric_cols: list[str]) -> pd.DataFrame:
        """统一预处理流水线。

        Args:
            df: 原始数据
            numeric_cols: 需校验的数值字段列表

        Returns:
            清洗后的 DataFrame

        Raises:
            ValueError: 数据量超限或类型校验失败
        """
        # 1. 缺失值剔除
        na_mask = df[numeric_cols].isna().any(axis=1)
        if na_mask.sum() > 0:
            self.warnings.append(f"数据中存在 {na_mask.sum()} 条缺失值，已自动剔除")
            df = df[~na_mask].copy()

        # 2. 数值类型自动编码：将分类列转为数值（label encoding）
        self.encodings_ = {}
        for col in numeric_cols:
            if not pd.api.types.is_numeric_dtype(df[col]):
                # 去除空值后编码
                valid_mask = df[col].notna()
                unique_vals = df.loc[valid_mask, col].unique()
                # 创建映射：按出现频率排序编码
                if len(unique_vals) == 1:
                    df[col] = 0
                    self.encodings_[col] = {str(unique_vals[0]): 0}
                else:
                    code_map = {str(v): i for i, v in enumerate(unique_vals)}
                    df.loc[valid_mask, col] = df.loc[valid_mask, col].astype(str).map(code_map)
                    self.encodings_[col] = code_map
                self.warnings.append(
                    f"字段「{col}」已自动编码为数值（{len(unique_vals)}个类别：{', '.join(str(v)[:10] for v in unique_vals[:5])}）"
                )

        # 3. 数据量上限检查
        if len(df) > self.MAX_DATA_ROWS:
            raise ValueError(
                f"数据量超出上限（{self.MAX_DATA_ROWS}行），请缩小分析范围"
            )

        # 4. 样本量检查
        if len(df) < self.MIN_SAMPLE_SIZE:
            self.warnings.append(
                f"样本量过小（N={len(df)}<{self.MIN_SAMPLE_SIZE}），统计结果不可靠"
            )

        return df

    @abstractmethod
    def analyze(self) -> dict:
        """子类实现具体分析逻辑，返回结构化结果字典。

        Returns:
            {
                "text": str,       # 统计输出纯文本
                "tables": list,    # [{"title":str, "headers":[...], "rows":[[...]]}]
                "charts": list,    # [PNG 文件路径]
                "stats": dict      # 结构化统计值
            }
        """
        ...

    def get_result(self) -> dict:
        """统一输出格式，追加 warnings。"""
        result = self.analyze()
        result["warnings"] = self.warnings
        return result
