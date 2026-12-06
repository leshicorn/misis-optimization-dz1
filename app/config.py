from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+asyncpg://portal:portal@db:5432/aleksei_romanenkov_dz1")
    seed_dsn: str = (
        "postgresql://portal:portal@db:5432/aleksei_romanenkov_dz1")
    db_schema: str = "aleksei_romanenkov"
    secret_key: str = "change-me-in-production"
    port_api: int = 30000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
