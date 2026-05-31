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

    # JWT
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60


settings = Settings()
