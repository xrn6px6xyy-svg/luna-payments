from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://payments:payments@postgres:5432/payments"
    amqp_url: str = "amqp://guest:guest@rabbitmq:5672/"
    api_key: str = "dev-secret-key"
    debug: bool = False

    process_min_seconds: float = 2.0
    process_max_seconds: float = 5.0
    success_rate: float = 0.9

    max_delivery_attempts: int = 3
    retry_base_seconds: float = 1.0

    webhook_timeout_seconds: float = 5.0

    outbox_poll_interval_seconds: float = 1.0
    outbox_batch_size: int = 20


settings = Settings()
