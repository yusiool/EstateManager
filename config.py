import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
DB_NAME = os.getenv("DB_NAME", "EstateManagerDemo")
DEMO = DB_NAME in {"EstateManagerDemo", "EstateManagerTests"}
SERVER = os.getenv("DB_SERVER", r".\SQLEXPRESS")
DRIVER = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")


def connection_string(name=DB_NAME):
    auth = "Trusted_Connection=yes"
    if os.getenv("DB_USER"):
        password = os.environ["DB_PASSWORD"].replace("}", "}}")
        auth = "UID=" + os.environ["DB_USER"] + ";PWD={" + password + "}"
    return f"DRIVER={{{DRIVER}}};SERVER={SERVER};DATABASE={name};{auth}"
