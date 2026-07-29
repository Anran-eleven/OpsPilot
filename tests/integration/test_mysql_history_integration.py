import os
from datetime import datetime, timedelta, timezone

import pytest
import pymysql

from repositories.mysql_history_repository import MySqlHistoryRepository


pytestmark = pytest.mark.skipif(
    os.getenv("OPSPILOT_RUN_MYSQL_TESTS") != "1",
    reason="isolated MySQL integration instance is not running",
)


CLIENT_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
CLIENT_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
PROJECT_ID = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"


def _config():
    return {
        "MYSQL_HOST": "127.0.0.1",
        "MYSQL_PORT": 3307,
        "MYSQL_USER": "root",
        "MYSQL_PASSWORD": "",
        "MYSQL_DATABASE": "opspilot_test",
        "MYSQL_CONNECT_TIMEOUT_SECONDS": 2,
        "MYSQL_SSL_CA": "",
    }


def _record(name, project_id=PROJECT_ID, timestamp=None):
    now = (timestamp or datetime.now(timezone.utc)).isoformat()
    return {
        "projectId": project_id,
        "name": name,
        "mapping": {"date": "date", "orderId": "order_id", "amount": "amount"},
        "settings": {},
        "analysis": {"metrics": {"totalSales": {"value": 100.0}}},
        "insight": None,
        "report": None,
        "createdAt": now,
        "updatedAt": now,
    }


def test_mysql_crud_and_anonymous_client_isolation():
    repository = MySqlHistoryRepository(_config())
    repository.upsert(CLIENT_A, _record("客户端 A"))
    repository.upsert(CLIENT_B, _record("客户端 B"))

    records_a = repository.list(CLIENT_A)
    records_b = repository.list(CLIENT_B)
    assert [record["name"] for record in records_a] == ["客户端 A"]
    assert [record["name"] for record in records_b] == ["客户端 B"]

    assert repository.rename(CLIENT_A, PROJECT_ID, "A 已重命名") is True
    assert repository.list(CLIENT_A)[0]["name"] == "A 已重命名"
    assert repository.list(CLIENT_B)[0]["name"] == "客户端 B"

    assert repository.delete(CLIENT_A, PROJECT_ID) is True
    assert repository.list(CLIENT_A) == []
    assert len(repository.list(CLIENT_B)) == 1

    connection = pymysql.connect(host="127.0.0.1", port=3307, user="root", database="opspilot_test")
    try:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM opspilot_projects WHERE client_id = %s", (CLIENT_B,))
        connection.commit()
    finally:
        connection.close()


def test_mysql_keeps_only_20_records_per_anonymous_client():
    client_id = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
    repository = MySqlHistoryRepository(_config())
    connection = pymysql.connect(host="127.0.0.1", port=3307, user="root", database="opspilot_test")
    try:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM opspilot_projects WHERE client_id = %s", (client_id,))
        connection.commit()

        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        for index in range(21):
            project_id = f"00000000-0000-4000-8000-{index + 1:012d}"
            repository.upsert(client_id, _record(f"记录 {index + 1}", project_id, start + timedelta(seconds=index)))

        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM opspilot_projects WHERE client_id = %s", (client_id,))
            stored_count = cursor.fetchone()[0]
        assert stored_count == 20
        assert [record["name"] for record in repository.list(client_id)][0] == "记录 21"
    finally:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM opspilot_projects WHERE client_id = %s", (client_id,))
        connection.commit()
        connection.close()
