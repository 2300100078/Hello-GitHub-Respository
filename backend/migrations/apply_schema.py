"""Apply database/schema.sql to a MySQL server.

SQLite development databases are created by SQLAlchemy in run.py.
This script is the MySQL migration entry point.
"""

import sys
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from config import Config  # noqa: E402


def main():
    uri = Config.SQLALCHEMY_DATABASE_URI
    if not uri.startswith("mysql"):
        raise SystemExit(
            "DATABASE_URL is not a MySQL URL. Set mysql+pymysql://user:password@host:3306/voice_fraud "
            "before applying schema.sql. SQLite databases are created automatically on startup."
        )
    # mysql+pymysql://user:pass@host:3306/dbname?charset=utf8mb4
    without_scheme = uri.split("://", 1)[1]
    auth, rest = without_scheme.split("@", 1)
    user, password = auth.split(":", 1)
    host_port, database = rest.split("/", 1)
    database = database.split("?", 1)[0]
    if ":" in host_port:
        host, port = host_port.split(":", 1)
    else:
        host, port = host_port, "3306"
    script = (ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
    connection = pymysql.connect(host=host, port=int(port), user=user, password=password, autocommit=True, charset="utf8mb4")
    try:
        with connection.cursor() as cursor:
            for statement in [part.strip() for part in script.split(";") if part.strip()]:
                cursor.execute(statement)
    finally:
        connection.close()
    print(f"Applied schema to MySQL database '{database}' on {host}:{port}.")


if __name__ == "__main__":
    main()
