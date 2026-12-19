from pathlib import Path
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_COPILOT_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _COPILOT_DIR.parent
_ROOT_DIR = _BACKEND_DIR.parent


class CopilotLLMSettings(BaseSettings):
    """Isolated settings for the Sarthi Hybrid Copilot engine (NVIDIA Nemotron & Google AI Studio)."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_DIR / ".env"), str(_BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_timeout_seconds: float = Field(default=35.0, ge=5.0, le=120.0)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)

    nvidia_api_key: str = Field(default="")
    nvidia_base_url: str = Field(default="https://integrate.api.nvidia.com/v1")
    nvidia_model: str = Field(default="nvidia/nemotron-3-ultra-550b-a55b")
    llm_primary_provider: str = Field(default="gemini")
    nvidia_timeout_seconds: float = Field(default=45.0, ge=5.0, le=120.0)
    tavily_api_key: str = Field(default="")
    tavily_api_url: str = Field(default="https://api.tavily.com/search")
    tavily_timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    tavily_cache_ttl_seconds: float = Field(default=120.0, ge=0.0, le=600.0)
    copilot_cache_ttl_seconds: float = Field(default=45.0, ge=0.0, le=600.0)
    copilot_tool_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    copilot_max_tool_rounds: int = Field(default=5, ge=1, le=8)
    copilot_temperature: float = Field(default=0.15, ge=0.0, le=1.0)
    copilot_memory_turns: int = Field(default=12, ge=2, le=40)
    copilot_max_attachments: int = Field(default=5, ge=1, le=10)
    copilot_inline_image_mb: int = Field(default=10, ge=1, le=20)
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


def _is_usable_key(raw: str, placeholders: tuple[str, ...]) -> bool:
    key = (raw or "").strip()
    if not key:
        return False
    lowered = key.lower()
    return not any(tok in lowered for tok in placeholders)


def is_gemini_configured(settings: CopilotLLMSettings | None = None) -> bool:
    cfg = settings or get_copilot_settings()
    return _is_usable_key(
        cfg.gemini_api_key,
        ("your_gemini", "your-gemini", "paste", "placeholder", "changeme"),
    )


def is_nvidia_configured(settings: CopilotLLMSettings | None = None) -> bool:
    cfg = settings or get_copilot_settings()
    return _is_usable_key(
        cfg.nvidia_api_key,
        ("your_nvidia", "your-nvidia", "paste", "placeholder", "changeme"),
    )


def is_tavily_configured(settings: CopilotLLMSettings | None = None) -> bool:
    cfg = settings or get_copilot_settings()
    return _is_usable_key(
        cfg.tavily_api_key,
        ("your_tavily", "your-tavily", "your_key", "paste", "placeholder", "changeme"),
    )


def resolve_primary_provider(settings: CopilotLLMSettings | None = None) -> Literal["nvidia", "gemini"]:
    cfg = settings or get_copilot_settings()
    explicit = (cfg.llm_primary_provider or "").strip().lower()
    if explicit == "nvidia":
        if is_nvidia_configured(cfg) or not is_gemini_configured(cfg):
            return "nvidia"
        return "gemini"
    if explicit == "gemini":
        if is_gemini_configured(cfg) or not is_nvidia_configured(cfg):
            return "gemini"
        return "nvidia"
    return "gemini" if is_gemini_configured(cfg) else "nvidia"
