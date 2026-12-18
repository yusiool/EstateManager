# config.py — 全局配置
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:
    # python-dotenv 未安装时仍支持直接通过系统环境变量配置
    pass
else:
    load_dotenv(Path(__file__).resolve().parent / ".env")

DB_SERVER = os.getenv("DB_SERVER", r"HZA\SQLEXPRESS")
DB_NAME = os.getenv("DB_NAME", "propertyManagement")
DB_USER = os.getenv("DB_USER", "sa")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_DRIVER = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")

if not DB_PASSWORD:
    raise RuntimeError(
        "未配置数据库密码：请复制 .env.example 为 .env 并设置 DB_PASSWORD，"
        "或在系统环境变量中设置 DB_PASSWORD。"
    )

# PyODBC 连接字符串
DB_CONN_STR = (
    f"DRIVER={{{DB_DRIVER}}};"
    f"SERVER={DB_SERVER};"
    f"DATABASE={DB_NAME};"
    f"UID={DB_USER};"
    f"PWD={DB_PASSWORD}"
)
