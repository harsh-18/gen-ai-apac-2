import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    # Core GCP Settings
    GCP_PROJECT_ID: str = Field(default="apac-eval-project", validation_alias="GCP_PROJECT_ID")
    GCP_PRIMARY_REGION: str = Field(default="asia-south1", validation_alias="GCP_PRIMARY_REGION")
    GCP_DR_REGION: str = Field(default="asia-southeast1", validation_alias="GCP_DR_REGION")

    # API Server Configuration
    PORT: int = Field(default=8080, validation_alias="PORT")
    LOG_LEVEL: str = Field(default="info", validation_alias="LOG_LEVEL")
    ENV: str = Field(default="development", validation_alias="ENV")

    # Feature Flag Mocks
    USE_MOCK_SERVICES: bool = Field(default=True, validation_alias="USE_MOCK_SERVICES")

    # GenAI Models
    PRIMARY_LLM_MODEL: str = Field(default="gemini-1.5-flash", validation_alias="PRIMARY_LLM_MODEL")
    FALLBACK_LLM_MODEL: str = Field(default="gemini-1.5-pro", validation_alias="FALLBACK_LLM_MODEL")
    EMBEDDING_MODEL: str = Field(default="text-embedding-004", validation_alias="EMBEDDING_MODEL")

    # Ingestion & Chunking
    CHUNK_SIZE: int = Field(default=1000, validation_alias="CHUNK_SIZE")
    CHUNK_OVERLAP: int = Field(default=200, validation_alias="CHUNK_OVERLAP")

    # Redis Cache Settings
    REDIS_HOST: str = Field(default="localhost", validation_alias="REDIS_HOST")
    REDIS_PORT: int = Field(default=6379, validation_alias="REDIS_PORT")
    REDIS_PASSWORD: str = Field(default="", validation_alias="REDIS_PASSWORD")
    REDIS_TTL_EXACT: int = Field(default=3600, validation_alias="REDIS_TTL_EXACT")
    REDIS_TTL_SEMANTIC: int = Field(default=86400, validation_alias="REDIS_TTL_SEMANTIC")
    SEMANTIC_CACHE_THRESHOLD: float = Field(default=0.94, validation_alias="SEMANTIC_CACHE_THRESHOLD")

    # Firestore Settings
    FIRESTORE_COLLECTION_SESSION: str = Field(default="chat_sessions", validation_alias="FIRESTORE_COLLECTION_SESSION")
    FIRESTORE_SESSION_TTL_DAYS: int = Field(default=7, validation_alias="FIRESTORE_SESSION_TTL_DAYS")

    # Vector Search / Reranking
    VERTEX_INDEX_ENDPOINT_ID: str = Field(default="mock-vector-search-endpoint", validation_alias="VERTEX_INDEX_ENDPOINT_ID")
    VERTEX_DEPLOYED_INDEX_ID: str = Field(default="mock-deployed-index", validation_alias="VERTEX_DEPLOYED_INDEX_ID")
    VERTEX_RERANK_ENDPOINT: str = Field(default="mock-reranking-endpoint", validation_alias="VERTEX_RERANK_ENDPOINT")

    # Security
    API_GATEWAY_KEY: str = Field(default="apac-eval-secure-key-123", validation_alias="API_GATEWAY_KEY")
    JWT_SECRET: str = Field(default="super-secret-jwt-key", validation_alias="JWT_SECRET")
    PROMPT_INJECTION_SHIELD: bool = Field(default=True, validation_alias="PROMPT_INJECTION_SHIELD")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
