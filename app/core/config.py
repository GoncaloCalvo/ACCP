from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Application
    APP_SECRET_KEY: str
    APP_ENVIRONMENT: str = "development"
    APP_LOG_LEVEL: str = "INFO"

    # PostgreSQL
    DATABASE_URL: str

    # Redis
    REDIS_URL: str

    # ChromaDB
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8001
    CHROMA_MODE: str = "http"

    # File storage
    UPLOAD_BASE_DIR: str = "./uploads"

    # Google Gemini — single key covers LLM + embeddings
    GOOGLE_API_KEY: str
    # LLM model for continuity analysis. Default per MDD; override via env when
    # the default model's free-tier quota is unavailable for your key
    # (e.g. set GEMINI_LLM_MODEL=gemini-1.5-flash).
    GEMINI_LLM_MODEL: str = "gemini-2.0-flash"

    # JWT
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # CORS — comma-separated str, not list[str]: pydantic-settings parses
    # list-typed env vars as JSON.
    CORS_ORIGINS: str = (
        "http://localhost:3000,http://localhost:5173,http://localhost:8000"
    )

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
