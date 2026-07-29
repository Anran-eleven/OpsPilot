import pytest


@pytest.fixture()
def app():
    from app import create_app

    application = create_app({"TESTING": True, "MYSQL_HISTORY_ENABLED": False})
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()
