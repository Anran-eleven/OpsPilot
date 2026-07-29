from datetime import datetime, timezone

from repositories.mysql_history_repository import MySqlHistoryRepository


CONFIG = {
    "MYSQL_HOST": "127.0.0.1",
    "MYSQL_PORT": 3307,
    "MYSQL_USER": "test",
    "MYSQL_PASSWORD": "test",
    "MYSQL_DATABASE": "opspilot_test",
    "MYSQL_CONNECT_TIMEOUT_SECONDS": 1,
    "MYSQL_SSL_CA": "",
}


class FakeCursor:
    def __init__(self):
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, params):
        self.calls.append((sql, params))
        return 1

    def fetchall(self):
        return []


class FakeConnection:
    def __init__(self):
        self.cursor_instance = FakeCursor()
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return self.cursor_instance

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_repository_uses_parameterized_upsert(monkeypatch):
    connection = FakeConnection()
    monkeypatch.setattr("repositories.mysql_history_repository.pymysql.connect", lambda **_kwargs: connection)
    repository = MySqlHistoryRepository(CONFIG)
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "projectId": "22222222-2222-4222-8222-222222222222",
        "name": "x'); DROP TABLE opspilot_projects; --",
        "mapping": {},
        "settings": {},
        "analysis": {"metrics": {}},
        "insight": None,
        "report": None,
        "createdAt": now,
        "updatedAt": now,
    }

    repository.upsert("11111111-1111-4111-8111-111111111111", record)

    sql, params = connection.cursor_instance.calls[0]
    assert sql.count("%s") == 10
    assert record["name"] not in sql
    assert record["name"] in params
    assert connection.committed is True
    assert connection.closed is True


def test_repository_scopes_rename_and_delete_by_client(monkeypatch):
    connections = []

    def connect(**_kwargs):
        connection = FakeConnection()
        connections.append(connection)
        return connection

    monkeypatch.setattr("repositories.mysql_history_repository.pymysql.connect", connect)
    repository = MySqlHistoryRepository(CONFIG)
    client_id = "11111111-1111-4111-8111-111111111111"
    project_id = "22222222-2222-4222-8222-222222222222"

    repository.rename(client_id, project_id, "新名称")
    repository.delete(client_id, project_id)

    rename_sql, rename_params = connections[0].cursor_instance.calls[0]
    delete_sql, delete_params = connections[1].cursor_instance.calls[0]
    assert "client_id = %s AND project_id = %s" in rename_sql
    assert rename_params[-2:] == (client_id, project_id)
    assert "client_id = %s AND project_id = %s" in delete_sql
    assert delete_params == (client_id, project_id)
