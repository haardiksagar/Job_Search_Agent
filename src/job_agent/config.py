"""Configuration settings for the Remotive Job Search Agent."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RemotiveConfig:
    """Settings for the Remotive public jobs API."""

    base_url: str = "https://remotive.com/api/remote-jobs"
    categories_url: str = "https://remotive.com/api/remote-jobs/categories"
    timeout_seconds: int = 15
    default_limit: int = 20
    max_retries: int = 2
    retry_backoff_seconds: float = 1.5
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"


DEFAULT_CONFIG = RemotiveConfig() #object creation
