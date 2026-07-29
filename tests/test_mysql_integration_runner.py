import pymysql

from tools import run_mysql_integration


def test_mysql_is_ready_closes_successful_probe(monkeypatch):
    class Connection:
        closed = False

        def close(self):
            self.closed = True

    connection = Connection()
    monkeypatch.setattr(run_mysql_integration.pymysql, "connect", lambda **_kwargs: connection)

    assert run_mysql_integration.mysql_is_ready() is True
    assert connection.closed is True


def test_mysql_is_ready_returns_false_on_connection_error(monkeypatch):
    def fail(**_kwargs):
        raise pymysql.MySQLError("not ready")

    monkeypatch.setattr(run_mysql_integration.pymysql, "connect", fail)

    assert run_mysql_integration.mysql_is_ready() is False
