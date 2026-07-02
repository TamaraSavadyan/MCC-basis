from app.main import create_app


def test_create_app() -> None:
    """create_app возвращает FastAPI-приложение с ожидаемыми metadata."""
    app = create_app()
    assert app.title == "Payment Processing Service"
    assert app.version == "1.0.0"
