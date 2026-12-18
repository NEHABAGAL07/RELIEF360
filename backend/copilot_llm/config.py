from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_COPILOT_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _COPILOT_DIR.parent
_ROOT_DIR = _BACKEND_DIR.parent


class CopilotLLMSettings(BaseSettings):
    """Isolated settings for the Google AI Studio (Gemini) Copilot engine."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_DIR / ".env"), str(_BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")
    gemini_timeout_seconds: float = Field(default=35.0, ge=5.0, le=120.0)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)
    copilot_cache_ttl_seconds: float = Field(default=45.0, ge=0.0, le=600.0)
    copilot_tool_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    copilot_max_tool_rounds: int = Field(default=5, ge=1, le=8)
    copilot_temperature: float = Field(default=0.15, ge=0.0, le=1.0)
    copilot_memory_turns: int = Field(default=12, ge=2, le=40)
    copilot_max_attachments: int = Field(default=5, ge=1, le=10)
    copilot_max_image_mb: int = Field(default=20, ge=1, le=20)
    copilot_inline_pdf_mb: int = Field(default=10, ge=1, le=18)
    copilot_max_pdf_mb: int = Field(default=50, ge=1, le=50)
    copilot_max_video_mb: int = Field(default=100, ge=1, le=200)
    copilot_file_poll_interval_seconds: float = Field(default=1.0, ge=0.01, le=10.0)
    copilot_file_poll_timeout_seconds: float = Field(default=90.0, ge=0.1, le=300.0)
    copilot_web_grounding_enabled: bool = Field(default=True)
    copilot_live_api_timeout_seconds: float = Field(default=8.0, ge=2.0, le=30.0)
    open_meteo_base_url: str = Field(default="https://api.open-meteo.com/v1/forecast")
    open_meteo_geocoding_url: str = Field(default="https://geocoding-api.open-meteo.com/v1/search")
    usgs_earthquake_api_url: str = Field(default="https://earthquake.usgs.gov/fdsnws/event/1/query")


def get_copilot_settings() -> CopilotLLMSettings:
    return CopilotLLMSettings()


def is_gemini_configured(settings: CopilotLLMSettings | None = None) -> bool:
    cfg = settings or get_copilot_settings()
    key = (cfg.gemini_api_key or "").strip()
    if not key:
        return False
    placeholder_tokens = ("your_gemini", "your-gemini", "paste", "placeholder", "changeme")
    return not any(tok in key.lower() for tok in placeholder_tokens)
