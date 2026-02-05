from pathlib import Path
from typing import Annotated, Any, Literal, Optional

from pydantic import AnyUrl, BeforeValidator, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",") if i.strip()]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    # API
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "Bee Service"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"

    # CORS
    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_cors)
    ] = []
    FRONTEND_HOST: str = "http://localhost:5173"

    @computed_field
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] + [
            self.FRONTEND_HOST
        ]

    # Database
    DATA_DIR: Path = Path(__file__).parent.parent.parent / "data"
    DATABASE_NAME: str = "bee.db"

    @computed_field
    @property
    def DATABASE_URL(self) -> str:
        db_path = self.DATA_DIR / self.DATABASE_NAME
        return f"sqlite+aiosqlite:///{db_path}"

    @computed_field
    @property
    def RECORDINGS_DIR(self) -> Path:
        return self.DATA_DIR / "recordings"

    # BLE Device
    BEE_DEVICE_NAME: str = "Bee"
    # Android/Linux use MAC format, macOS uses UUID format
    BEE_DEVICE_ADDRESS_MAC: str = "C4:3E:05:F6:F8:91"
    BEE_DEVICE_ADDRESS_MACOS: str = "FC3C1693-3BCC-5558-1311-BF2C84B8BA11"
    BEE_MANUFACTURER_ID: int = 0xBEEE
    BEE_DEVICE_ID: str = "DBAE5EC0627A261B"
    BLE_SCAN_TIMEOUT: float = 10.0
    BLE_COMMAND_TIMEOUT: float = 5.0

    @computed_field
    @property
    def BEE_DEVICE_ADDRESS(self) -> str:
        """Return appropriate address format for current platform."""
        import platform
        if platform.system() == "Darwin":
            return self.BEE_DEVICE_ADDRESS_MACOS
        return self.BEE_DEVICE_ADDRESS_MAC

    # Transcription
    WHISPER_MODEL: str = "base"  # tiny, base, small, medium, large
    WHISPER_DEVICE: str = "cpu"  # cpu, cuda, auto
    WHISPER_COMPUTE_TYPE: str = "int8"  # float16, int8

    # LLM Providers (optional, can be configured via API)
    # Ollama (local)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OLLAMA_ENABLED: bool = True

    # Remote LLM (phone)
    REMOTE_LLM_URL: Optional[str] = None  # e.g., "http://192.168.1.100:8080"
    REMOTE_LLM_DEVICE_NAME: str = "phone"

    # OpenAI (optional)
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Anthropic (optional)
    ANTHROPIC_API_KEY: Optional[str] = None
    ANTHROPIC_MODEL: str = "claude-3-haiku-20240307"

    # Default active provider
    DEFAULT_LLM_PROVIDER: str = "ollama"


settings = Settings()

# Ensure directories exist
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
