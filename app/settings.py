from pydantic_settings import BaseSettings, SettingsConfigDict


class CrawlerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    max_concurrent_requests: int = 10
    request_delay_ms: int = 200
    request_timeout_s: int = 30
    max_retries: int = 3
    max_depth: int = 10
    max_urls: int = 10000
    user_agent: str = "SEOSpiderPro/1.0 (+https://github.com/seu-repo)"
    database_url: str = "sqlite:///data/seo_spider.db"
