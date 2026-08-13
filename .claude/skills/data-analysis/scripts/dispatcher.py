"""数据分析 Skill — 主调度器

入口：python dispatcher.py --config <JSON文件路径>

流程：
1. Python 版本检查 >= 3.9
2. 解析 JSON 配置文件
3. 根据 method.type 路由到对应分析模块
4. data_access 取数 → preprocess → analyze → report
5. stdout 输出 JSON 结果
"""

import sys
import json
import argparse
import time
from pathlib import Path

# 版本检查
if sys.version_info < (3, 9):
    result = {
        "success": False,
        "errorCode": 2001,
        "errorMessage": f"Python 版本过低（当前 {sys.version_info.major}.{sys.version_info.minor}，需要 >= 3.9）",
        "errorSuggestion": "请升级 Python 到 3.9 或以上版本",
    }
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(1)

# 添加模块路径
sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd
from data_access import DataAccess
from reporter import Reporter
from modules.descriptives import DescriptiveAnalyzer
from modules.hypothesis import HypothesisAnalyzer
from modules.correlation import CorrelationAnalyzer
from modules.regression import RegressionAnalyzer
from modules.timeseries import TimeseriesAnalyzer
from modules.clustering import ClusteringAnalyzer
from modules.anomaly import AnomalyAnalyzer

# 方法类型 → 分析模块路由表
ANALYZER_MAP = {
    "descriptive": DescriptiveAnalyzer,
    "hypothesis": HypothesisAnalyzer,
    "correlation": CorrelationAnalyzer,
    "regression": RegressionAnalyzer,
    "timeseries": TimeseriesAnalyzer,
    "clustering": ClusteringAnalyzer,
    "anomaly": AnomalyAnalyzer,
}

# 数据库连接 URL（从环境变量读取）
DB_URL = "mysql+pymysql://root:@localhost:3306/admin"


def load_config(config_path: str) -> dict:
    """读取 JSON 配置文件。"""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        return _error_result(3002, f"JSON 配置文件格式错误: {e}", "请检查 JSON 文件语法")
    except FileNotFoundError:
        return _error_result(3002, f"配置文件不存在: {config_path}", "请确认文件路径正确")


def _error_result(code: int, message: str, suggestion: str) -> dict:
    return {
        "analysisId": "",
        "success": False,
        "method": None,
        "timestamp": pd.Timestamp.now().isoformat(),
        "errorCode": code,
        "errorMessage": message,
        "errorSuggestion": suggestion,
        "data": None,
        "reportPath": None,
        "warnings": [],
        "executionTimeMs": 0,
    }


def main():
    parser = argparse.ArgumentParser(description="数据分析 Skill — Python 引擎")
    parser.add_argument("--config", required=True, help="JSON 配置文件路径")
    parser.add_argument("--db-url", default=DB_URL, help="数据库连接 URL")
    args = parser.parse_args()

    # 1. 加载配置
    config = load_config(args.config)
    if isinstance(config, dict) and not config.get("success", True):
        print(json.dumps(config, ensure_ascii=False))
        sys.exit(1)

    analysis_id = config.get("analysisId", "")
    start_time = time.time()

    try:
        # 2. 路由到分析模块
        method_type = config["method"]["type"]
        analyzer_cls = ANALYZER_MAP.get(method_type)
        if analyzer_cls is None:
            result = _error_result(3001, f"未知的分析方法类型: {method_type}", f"支持的类型: {list(ANALYZER_MAP.keys())}")
            print(json.dumps(result, ensure_ascii=False))
            sys.exit(1)

        # 3. 数据访问层取数
        access = DataAccess(args.db_url)
        df = access.fetch(config)

        if len(df) == 0:
            result = _error_result(1001, "所选数据源无数据，无法分析", "请调整筛选条件或选择其他数据源")
            print(json.dumps(result, ensure_ascii=False))
            sys.exit(1)

        # 4. 实例化分析模块 → 预处理 → 分析
        analyzer = analyzer_cls(config)
        numeric_cols = _extract_numeric_cols(config, method_type)
        df = analyzer.preprocess(df, numeric_cols)
        analysis_data = analyzer.get_result()

        # 5. 生成报告
        reporter = Reporter(config)
        report_path = reporter.generate(analysis_data, method_type)

        # 6. 组装结果
        elapsed_ms = int((time.time() - start_time) * 1000)
        result = {
            "analysisId": analysis_id,
            "success": True,
            "method": method_type,
            "timestamp": pd.Timestamp.now().isoformat(),
            "errorCode": 0,
            "errorMessage": None,
            "errorSuggestion": None,
            "data": {
                "text": analysis_data.get("text", ""),
                "tables": analysis_data.get("tables", []),
                "charts": analysis_data.get("charts", []),
                "stats": analysis_data.get("stats", {}),
            },
            "reportPath": report_path,
            "warnings": analysis_data.get("warnings", []),
            "executionTimeMs": elapsed_ms,
        }
        print(json.dumps(result, ensure_ascii=False, default=str))

    except ValueError as e:
        msg = str(e)
        code = _map_value_error(msg)
        result = _error_result(code, msg, "请检查分析参数是否正确")
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(1)
    except Exception as e:
        result = _error_result(2003, f"分析执行异常: {e}", "请检查数据格式和分析参数")
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(1)


def _extract_numeric_cols(config: dict, method_type: str) -> list[str]:
    """从配置中提取需要校验的数值字段列表。"""
    ds = config.get("dataSource", {})
    params = config.get("method", {}).get("params", {})

    if method_type == "descriptive":
        return [params.get("valueField", ds.get("valueField", ""))]
    elif method_type == "hypothesis":
        return [params.get("valueField", ds.get("valueField", ""))]
    elif method_type == "correlation":
        return params.get("fields", ds.get("fields", []))
    elif method_type == "regression":
        return [params["dependentVar"]] + params.get("independentVars", [])
    elif method_type == "timeseries":
        return [params.get("valueField", ds.get("valueField", ""))]
    elif method_type == "clustering":
        return params.get("fields", ds.get("fields", []))
    elif method_type == "anomaly":
        return params.get("fields", ds.get("fields", []))
    return ds.get("fields", [])


def _map_value_error(msg: str) -> int:
    """根据 ValueError 消息映射到 errorCode。"""
    if "数据量超出上限" in msg:
        return 1003
    if "不是数值类型" in msg:
        return 1006
    if "常量值" in msg:
        return 1007
    if "不存在" in msg:
        return 1008
    return 1005


if __name__ == "__main__":
    main()
