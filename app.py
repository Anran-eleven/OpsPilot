import pymysql
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

load_dotenv()

from config import Config
from routes.ai import ai_bp
from routes.analysis import analysis_bp
from routes.history import history_bp
from routes.system import system_bp
from services.errors import OpsPilotError


def create_app(test_config=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    app.register_blueprint(system_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(history_bp)

    @app.errorhandler(OpsPilotError)
    def handle_opspilot_error(error):
        return (
            jsonify(
                {
                    "success": False,
                    "error": {
                        "code": error.code,
                        "message": error.message,
                        "details": error.details,
                    },
                }
            ),
            error.status_code,
        )

    @app.errorhandler(RequestEntityTooLarge)
    def handle_request_too_large(_error):
        return (
            jsonify(
                {
                    "success": False,
                    "error": {
                        "code": "FILE_TOO_LARGE",
                        "message": f"文件不能超过 {app.config['MAX_FILE_SIZE_MB']}MB",
                        "details": {},
                    },
                }
            ),
            413,
        )

    @app.errorhandler(pymysql.MySQLError)
    def handle_mysql_error(_error):
        return (
            jsonify(
                {
                    "success": False,
                    "error": {
                        "code": "HISTORY_BACKEND_UNAVAILABLE",
                        "message": "MySQL 历史同步暂不可用，本地分析不受影响",
                        "details": {},
                    },
                }
            ),
            503,
        )

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        if request.path.startswith("/api/"):
            code = "NOT_FOUND" if error.code == 404 else "HTTP_ERROR"
            message = "请求的 API 不存在" if error.code == 404 else "请求无法处理"
            return jsonify({"success": False, "error": {"code": code, "message": message, "details": {}}}), error.code
        return error

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if request.path.startswith("/api/"):
            app.logger.error("Unhandled API error on %s: %s", request.path, type(error).__name__)
            return (
                jsonify(
                    {
                        "success": False,
                        "error": {
                            "code": "INTERNAL_ERROR",
                            "message": "服务处理失败，请稍后重试",
                            "details": {},
                        },
                    }
                ),
                500,
            )
        return "服务处理失败", 500

    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; "
            "base-uri 'self'; frame-ancestors 'none'"
        )
        return response
    return app


app = create_app()
