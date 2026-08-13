"""数据库直连模块
从 DATABASE_URL 连接 MySQL/SQLite，支持列出表结构和加载表数据。
"""
import os, re, logging
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


def _find_database_url():
    """查找 DATABASE_URL：环境变量 > 项目 .env 文件。"""
    url = os.environ.get("DATABASE_URL", "")
    if url:
        return url

    # 尝试读取 server/.env
    env_files = [
        Path(__file__).parent.parent.parent / "server" / ".env",
        Path(__file__).parent.parent / ".env",
    ]
    for env_file in env_files:
        if env_file.exists():
            try:
                with open(env_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("DATABASE_URL="):
                            return line.split("=", 1)[1].strip('"').strip("'")
            except IOError:
                pass
    return ""


def get_db_connection():
    """根据 DATABASE_URL 返回数据库连接和类型。支持 mysql 和 sqlite。"""
    url = _find_database_url()
    if not url:
        return None, "未配置 DATABASE_URL，请设置环境变量或在 server/.env 中配置"

    if url.startswith("mysql://") or url.startswith("mysql2://"):
        try:
            import pymysql
        except ImportError:
            return None, "需要安装 pymysql: pip install pymysql"

        parsed = urlparse(url)
        try:
            conn = pymysql.connect(
                host=parsed.hostname or "127.0.0.1",
                port=parsed.port or 3306,
                user=parsed.username or "root",
                password=parsed.password or "",
                database=(parsed.path or "/").lstrip("/"),
                charset="utf8mb4",
                connect_timeout=5,
            )
            return conn, "mysql"
        except Exception as e:
            return None, f"MySQL 连接失败: {str(e)[:200]}"

    if url.startswith("sqlite://"):
        import sqlite3
        db_path = url.replace("sqlite:///", "").replace("sqlite://", "")
        if not os.path.isabs(db_path):
            db_path = str(Path(__file__).parent.parent / db_path)
        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            return conn, "sqlite"
        except Exception as e:
            return None, f"SQLite 连接失败: {str(e)[:200]}"

    return None, f"不支持的数据库协议，当前支持: mysql://, mysql2://, sqlite://"


def list_tables(conn, db_type):
    """返回数据库中的所有用户表名。"""
    if db_type == "mysql":
        with conn.cursor() as cur:
            cur.execute("SHOW TABLES")
            return [row[0] for row in cur.fetchall()]
    elif db_type == "sqlite":
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        return [row[0] for row in cur.fetchall()]
    return []


def _validate_table_name(table_name):
    """校验表名，只允许合法标识符，防止 SQL 注入。"""
    if not table_name or not isinstance(table_name, str):
        raise ValueError("表名无效")
    # 只允许字母、数字、下划线、中文，最多 128 字符
    if not re.match(r'^[\w一-鿿]{1,128}$', table_name, re.UNICODE):
        raise ValueError(f"表名包含非法字符: {table_name}")
    return table_name


def get_table_schema(conn, db_type, table_name):
    """返回表的列信息：[{name, type, nullable}]。"""
    _validate_table_name(table_name)
    if db_type == "mysql":
        with conn.cursor() as cur:
            cur.execute("DESCRIBE `%s`" % table_name)
            cols = []
            for row in cur.fetchall():
                cols.append({
                    "name": row[0],
                    "type": row[1],
                    "nullable": row[2] == "YES",
                })
            return cols
    elif db_type == "sqlite":
        cur = conn.cursor()
        cur.execute("PRAGMA table_info('%s')" % table_name)
        cols = []
        for row in cur.fetchall():
            cols.append({
                "name": row[1],
                "type": row[2],
                "nullable": not row[3],  # notnull flag
            })
        return cols
    return []


def load_table_data(conn, db_type, table_name, limit=100000):
    """从表中读取数据，返回 (columns, rows)。rows 为字典列表。"""
    _validate_table_name(table_name)
    if db_type == "mysql":
        import pymysql.cursors
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT * FROM `%s` LIMIT %d" % (table_name, limit))
            rows = cur.fetchall()
            columns = [d[0] for d in cur.description] if cur.description else []
            return columns, rows
    elif db_type == "sqlite":
        cur = conn.cursor()
        cur.execute("SELECT * FROM '%s' LIMIT %d" % (table_name, limit))
        columns = [d[0] for d in cur.description] if cur.description else []
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]
        return columns, rows
    return [], []
