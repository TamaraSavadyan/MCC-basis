from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация приложения из environment variables и .env."""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_key: str = "dev-secret-api-key"

    database_url: str = "postgresql+asyncpg://payments:payments@localhost:5432/payments"

    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"

    outbox_poll_interval_seconds: float = 1.0
    webhook_max_retries: int = 3
    webhook_retry_base_delay_seconds: float = 1.0

    payments_exchange: str = "payments"
    payments_queue: str = "payments.new"
    payments_dlq: str = "payments.dlq"
    payments_dlx: str = "payments.dlx"


settings = Settings()
