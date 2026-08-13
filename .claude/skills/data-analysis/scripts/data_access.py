"""数据分析 Skill — 数据访问层

只读数据访问适配层。负责：
1. Prisma Schema 内省获取表结构
2. 构造仅含 SELECT 的 SQL 查询
3. 敏感字段自动掩码
4. SQL 只读校验 + LIMIT 注入
"""

from pathlib import Path
import re
import pandas as pd
from sqlalchemy import create_engine, text


class DataAccess:
    """只读数据访问适配层。"""

    SENSITIVE_KEYWORDS = ["password", "secret", "key", "token", "socketId"]
    MAX_ROWS = 100_000

    def __init__(self, db_url: str):
        self.db_url = db_url
        self.engine = create_engine(db_url)

    def fetch(self, config: dict) -> pd.DataFrame:
        """从 config 提取 dataSource，构造 SELECT SQL → 执行 → 返回 DataFrame。

        Args:
            config: 分析请求 JSON，含 dataSource 字段

        Returns:
            查询结果 DataFrame

        Raises:
            ValueError: SQL 含禁用关键词或数据量超限
        """
        ds = config.get("dataSource", {})
        table = ds["table"]
        fields = ds.get("fields", [])
        where = ds.get("where", "")
        date_range = ds.get("dateRange", {})
        limit = ds.get("limit", self.MAX_ROWS)

        # 1. 内省 Prisma Schema 获取表字段
        all_columns = self._introspect_table(table)

        # 2. 敏感字段过滤
        safe_fields = self._filter_sensitive(fields, all_columns)

        # 3. 构造 SELECT SQL
        sql = self._build_select(table, safe_fields, where, date_range, limit)

        # 4. 只读校验
        self._validate_readonly(sql)

        # 5. 执行查询
        return self._execute_query(sql)

    def _introspect_table(self, table_name: str) -> list[str]:
        """从数据库 INFORMATION_SCHEMA 获取表的所有字段名。

        Args:
            table_name: 物理表名

        Returns:
            字段名列表
        """
        sql = text(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_NAME = :tname ORDER BY ORDINAL_POSITION"
        )
        with self.engine.connect() as conn:
            result = conn.execute(sql, {"tname": table_name})
            return [row[0] for row in result]

    def _filter_sensitive(
        self, fields: list[str], all_columns: list[str]
    ) -> list[str]:
        """敏感字段过滤。

        - fields 为空时：从 all_columns 中排除敏感字段
        - fields 非空时：检查每个字段名，命中敏感关键字则替换为掩码

        Args:
            fields: 请求中指定的字段列表
            all_columns: 表中所有字段

        Returns:
            安全字段列表（可能含 "'****' AS col" 格式的掩码列）
        """
        selected = fields if fields else all_columns
        safe = []
        for col in selected:
            if any(kw in col.lower() for kw in self.SENSITIVE_KEYWORDS):
                safe.append(f"'********' AS {col}")
            else:
                safe.append(col)
        return safe

    def _build_select(
        self,
        table: str,
        fields: list[str],
        where: str,
        date_range: dict,
        limit: int,
    ) -> str:
        """构造 SELECT 查询语句。

        Args:
            table: 表名
            fields: 安全字段列表
            where: SQL WHERE 条件子句
            date_range: {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}
            limit: 行数上限

        Returns:
            完整 SQL 语句
        """
        columns = ", ".join(fields)
        sql = f"SELECT {columns} FROM {table}"
        conditions = []
        if where:
            conditions.append(where)
        if date_range.get("start"):
            conditions.append(f"transDate >= '{date_range['start']}'")
        if date_range.get("end"):
            conditions.append(f"transDate <= '{date_range['end']}'")
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += f" LIMIT {min(limit, self.MAX_ROWS)}"
        return sql

    def _validate_readonly(self, sql: str) -> None:
        """正则扫描：含 INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE 则拒绝。

        Args:
            sql: 待执行的 SQL 语句

        Raises:
            ValueError: SQL 含禁用写操作关键词
        """
        forbidden = r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE)\b"
        if re.search(forbidden, sql, re.IGNORECASE):
            raise ValueError("数据库操作仅限于只读查询（SELECT）")

    def _execute_query(self, sql: str) -> pd.DataFrame:
        """执行 SQL 查询并返回 DataFrame。

        Args:
            sql: SELECT 语句

        Returns:
            查询结果
        """
        return pd.read_sql(text(sql), self.engine)
