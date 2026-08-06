"""Application configuration, loaded from environment variables / .env."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    db_path: str = "sarjy.db"
    # Last N messages replayed into context. Groq's context window has
    # plenty of headroom (128k tokens for llama-3.3-70b), so this is set
    # generously - a lower value silently truncates early facts out of a
    # long conversation, which is a real bug (found via manual testing:
    # a 20-message window dropped a stated "favorite color" by turn 12).
    history_limit: int = 200
    google_service_account_file: str = ""
    google_calendar_id: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
