from flask import Blueprint, current_app, render_template


system_bp = Blueprint("system", __name__)


@system_bp.get("/")
def index():
    return render_template("index.html")


@system_bp.get("/api/health")
def health():
    ai_configured = bool(
        current_app.config["AI_BASE_URL"]
        and current_app.config["AI_API_KEY"]
        and current_app.config["AI_MODEL"]
    )
    mysql_configured = bool(
        current_app.config["MYSQL_HISTORY_ENABLED"]
        and current_app.config["MYSQL_HOST"]
        and current_app.config["MYSQL_DATABASE"]
        and current_app.config["MYSQL_USER"]
    )
    return {
        "status": "ok",
        "version": current_app.config["VERSION"],
        "aiConfigured": ai_configured,
        "historyBackend": (
            "mysql" if mysql_configured else "local"
        ),
    }
