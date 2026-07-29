from __future__ import annotations

import json
from datetime import datetime, timezone

import pymysql
from pymysql.cursors import DictCursor


class MySqlHistoryRepository:
    def __init__(self, config):
        self.config = config

    def _connect(self):
        options = {
            "host": self.config["MYSQL_HOST"],
            "port": self.config["MYSQL_PORT"],
            "user": self.config["MYSQL_USER"],
            "password": self.config["MYSQL_PASSWORD"],
            "database": self.config["MYSQL_DATABASE"],
            "charset": "utf8mb4",
            "cursorclass": DictCursor,
            "autocommit": False,
            "connect_timeout": self.config["MYSQL_CONNECT_TIMEOUT_SECONDS"],
            "read_timeout": 5,
            "write_timeout": 5,
        }
        if self.config.get("MYSQL_SSL_CA"):
            options["ssl"] = {"ca": self.config["MYSQL_SSL_CA"]}
        return pymysql.connect(**options)

    @staticmethod
    def _dump(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def upsert(self, client_id, record):
        created_at = _parse_time(record["createdAt"])
        updated_at = _parse_time(record["updatedAt"])
        sql = """
            INSERT INTO opspilot_projects
                (client_id, project_id, name, mapping_json, settings_json, analysis_json,
                 insight_json, report_json, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                name = VALUES(name), mapping_json = VALUES(mapping_json),
                settings_json = VALUES(settings_json), analysis_json = VALUES(analysis_json),
                insight_json = VALUES(insight_json), report_json = VALUES(report_json),
                updated_at = VALUES(updated_at)
        """
        prune_sql = """
            DELETE FROM opspilot_projects
            WHERE client_id = %s
              AND project_id NOT IN (
                  SELECT project_id FROM (
                      SELECT project_id
                      FROM opspilot_projects
                      WHERE client_id = %s
                      ORDER BY updated_at DESC, project_id DESC
                      LIMIT 20
                  ) AS newest_projects
              )
        """
        params = (
            client_id,
            record["projectId"],
            record["name"],
            self._dump(record["mapping"]),
            self._dump(record["settings"]),
            self._dump(record["analysis"]),
            self._dump(record["insight"]) if record.get("insight") is not None else None,
            self._dump(record["report"]) if record.get("report") is not None else None,
            created_at,
            updated_at,
        )
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                cursor.execute(prune_sql, (client_id, client_id))
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return record

    def list(self, client_id, limit=20):
        sql = """
            SELECT project_id, name, mapping_json, settings_json, analysis_json,
                   insight_json, report_json, created_at, updated_at
            FROM opspilot_projects
            WHERE client_id = %s
            ORDER BY updated_at DESC
            LIMIT %s
        """
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, (client_id, int(limit)))
                rows = cursor.fetchall()
        finally:
            connection.close()
        return [_row_to_record(row) for row in rows]

    def rename(self, client_id, project_id, name):
        sql = "UPDATE opspilot_projects SET name = %s, updated_at = %s WHERE client_id = %s AND project_id = %s"
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                affected = cursor.execute(sql, (name, datetime.now(timezone.utc).replace(tzinfo=None), client_id, project_id))
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return affected > 0

    def delete(self, client_id, project_id):
        sql = "DELETE FROM opspilot_projects WHERE client_id = %s AND project_id = %s"
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                affected = cursor.execute(sql, (client_id, project_id))
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return affected > 0


def _parse_time(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        return datetime.now(timezone.utc).replace(tzinfo=None)


def _load(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _row_to_record(row):
    return {
        "projectId": row["project_id"],
        "name": row["name"],
        "mapping": _load(row["mapping_json"]),
        "settings": _load(row["settings_json"]),
        "analysis": _load(row["analysis_json"]),
        "insight": _load(row["insight_json"]),
        "report": _load(row["report_json"]),
        "createdAt": row["created_at"].isoformat(),
        "updatedAt": row["updated_at"].isoformat(),
    }
