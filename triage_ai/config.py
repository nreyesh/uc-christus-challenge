from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración central del componente cargada desde variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Proveedor IA local (Ollama)
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="qwen3.5:4b")

    # Control de resiliencia y criterio de derivación a revisión humana
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    confidence_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
