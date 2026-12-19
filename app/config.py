from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    log_level: str = "INFO"

    # Save every API call to the request_logs table (see GET /request-logs)
    request_log_enabled: bool = True

    # Business rule: a vehicle is "aging" when it has been in stock MORE than this many days
    aging_threshold_days: int = 90

    # Database pool and safety limits
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_statement_timeout_ms: int = 5000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()