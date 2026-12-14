from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./study_guide.db"
    jwt_secret: str = "development-only-change-me-before-deploying"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    langgraph_checkpoint_db: str = "./workflow_checkpoints.db"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini/gemini-3.6-flash"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
