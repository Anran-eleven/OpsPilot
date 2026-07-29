import os


def _as_bool(value):
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


class Config:
    VERSION = "1.0.0"
    SECRET_KEY = os.getenv("SECRET_KEY", "opspilot-local-development")
    MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "5"))
    MAX_ROWS = int(os.getenv("MAX_ROWS", "50000"))
    MAX_CONTENT_LENGTH = MAX_FILE_SIZE_MB * 1024 * 1024 + 64 * 1024
    AI_BASE_URL = os.getenv("AI_BASE_URL", "").strip()
    AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
    AI_MODEL = os.getenv("AI_MODEL", "").strip()
    AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "20"))
    AI_MAX_RETRIES = int(os.getenv("AI_MAX_RETRIES", "1"))
    AI_RATE_LIMIT_PER_MINUTE = int(os.getenv("AI_RATE_LIMIT_PER_MINUTE", "10"))
    MYSQL_HISTORY_ENABLED = _as_bool(os.getenv("MYSQL_HISTORY_ENABLED", "false"))
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1").strip()
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "opspilot").strip()
    MYSQL_USER = os.getenv("MYSQL_USER", "").strip()
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_SSL_CA = os.getenv("MYSQL_SSL_CA", "").strip()
    MYSQL_CONNECT_TIMEOUT_SECONDS = int(os.getenv("MYSQL_CONNECT_TIMEOUT_SECONDS", "3"))
