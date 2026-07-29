from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pymysql


ROOT = Path(__file__).resolve().parents[1]
MYSQL_ROOT = ROOT / ".mysql-server" / "mysql-8.4.10-winx64"
DATA_DIR = ROOT / "mysql_data"
MYSQL_CONFIG = ROOT / ".mysql-local.ini"
MYSQLD = MYSQL_ROOT / "bin" / "mysqld.exe"
MYSQLADMIN = MYSQL_ROOT / "bin" / "mysqladmin.exe"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"


def mysql_is_ready():
    try:
        connection = pymysql.connect(host="127.0.0.1", port=3307, user="root", connect_timeout=1)
    except pymysql.MySQLError:
        return False
    connection.close()
    return True


def wait_for_mysql(server):
    for _ in range(80):
        if mysql_is_ready():
            return
        time.sleep(0.25)
    raise RuntimeError(f"isolated MySQL did not become ready on port 3307 (launcher={server.poll()})")


def prepare_schema():
    connection = pymysql.connect(host="127.0.0.1", port=3307, user="root", autocommit=True)
    try:
        with connection.cursor() as cursor:
            cursor.execute("CREATE DATABASE IF NOT EXISTS opspilot_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    finally:
        connection.close()
    schema = (ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
    connection = pymysql.connect(host="127.0.0.1", port=3307, user="root", database="opspilot_test", autocommit=True)
    try:
        with connection.cursor() as cursor:
            cursor.execute(schema)
    finally:
        connection.close()


def main():
    server = None
    try:
        if not mysql_is_ready():
            if not DATA_DIR.exists() or not MYSQLD.exists() or not MYSQL_CONFIG.exists():
                raise RuntimeError("isolated MySQL runtime is not initialized in the workspace")
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            server = subprocess.Popen(
                [str(MYSQLD), f"--defaults-file={MYSQL_CONFIG}"],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
            wait_for_mysql(server)
        prepare_schema()
        env = os.environ.copy()
        env["OPSPILOT_RUN_MYSQL_TESTS"] = "1"
        completed = subprocess.run(
            [str(PYTHON), "-m", "pytest", "tests/integration/test_mysql_history_integration.py", "-q"],
            cwd=ROOT,
            env=env,
            check=False,
        )
        return completed.returncode
    finally:
        if server is not None:
            subprocess.run(
                [str(MYSQLADMIN), "--protocol=TCP", "--host=127.0.0.1", "--port=3307", "--user=root", "shutdown"],
                cwd=ROOT,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


if __name__ == "__main__":
    sys.exit(main())
