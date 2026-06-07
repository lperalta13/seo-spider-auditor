from pydantic_settings import BaseSettings, SettingsConfigDict


class SEORules(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    title_min_length: int = 30
    title_max_length: int = 60
    description_min_length: int = 70
    description_max_length: int = 160
