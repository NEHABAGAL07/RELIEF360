from dataclasses import dataclass
import inspect
from typing import Any, Callable, Dict, List, Optional, Type
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import SessionLocal

SessionFactory = Callable[[], Session]


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    status_label: str
    args_model: Type[BaseModel]
    handler: Callable[[Dict[str, Any], Optional[SessionFactory]], Any]
    is_async: bool
    cache_ttl: Optional[float] = None
    is_ui_intent: bool = False

    def to_function_declaration(self) -> types.FunctionDeclaration:
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema=self.args_model.model_json_schema(),
        )


_TOOL_REGISTRY: Dict[str, RegisteredTool] = {}
_CACHED_GEMINI_TOOLS_LEN: int = -1
_CACHED_GEMINI_TOOLS: Optional[List[types.Tool]] = None


def register_tool(
    *,
    name: str,
    description: str,
    status_label: str,
    args_model: Type[BaseModel],
    cache_ttl: Optional[float] = None,
    is_ui_intent: bool = False,
):
    """Decorator to register an isolated, read-only Copilot tool with Pydantic v2 validation."""

    def _decorator(fn: Callable[..., Any]):
        is_async = inspect.iscoroutinefunction(fn)
        _TOOL_REGISTRY[name] = RegisteredTool(
            name=name,
            description=description,
            status_label=status_label,
            args_model=args_model,
            handler=fn,
            is_async=is_async,
            cache_ttl=cache_ttl,
            is_ui_intent=is_ui_intent,
        )
        return fn

    return _decorator


def list_registered_tools() -> List[Dict[str, str]]:
    return [
        {"name": t.name, "description": t.description, "status_label": t.status_label}
        for t in _TOOL_REGISTRY.values()
    ]


def get_gemini_tools() -> List[types.Tool]:
    global _CACHED_GEMINI_TOOLS_LEN, _CACHED_GEMINI_TOOLS
    current_len = len(_TOOL_REGISTRY)
    if _CACHED_GEMINI_TOOLS is None or _CACHED_GEMINI_TOOLS_LEN != current_len:
        declarations = [t.to_function_declaration() for t in _TOOL_REGISTRY.values()]
        _CACHED_GEMINI_TOOLS = [types.Tool(function_declarations=declarations)]
        _CACHED_GEMINI_TOOLS_LEN = current_len
    return _CACHED_GEMINI_TOOLS


def _forbid_write(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("Write operations are prohibited inside read-only Copilot tools.")


class _ReadOnlySessionCtx:
    """Thread-isolated, strictly read-only SQLAlchemy session wrapper per tool invocation."""

    def __init__(self, session_factory: Optional[SessionFactory] = None):
        self._factory = session_factory or SessionLocal
        self._db: Optional[Session] = None
        self._orig_commit: Any = None
        self._orig_autoflush: bool = True

    def __enter__(self) -> Session:
        self._db = self._factory()
        self._orig_commit = self._db.commit
        self._orig_autoflush = bool(self._db.autoflush)
        self._db.autoflush = False
        self._db.commit = _forbid_write  # type: ignore[method-assign]
        return self._db

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._db is not None:
            self._db.commit = self._orig_commit
            self._db.autoflush = self._orig_autoflush
            try:
                self._db.rollback()
            except Exception:
                pass
            self._db.close()


class GetIncidentsArgs(BaseModel):
    hazard: Optional[str] = Field(default=None, description="Optional hazard filter: flood, cyclone, earthquake, landslide, fire")
    state: Optional[str] = Field(default=None, description="Optional state name filter")
    district: Optional[str] = Field(default=None, description="Optional district name filter")
    status: Optional[str] = Field(default=None, description="Optional incident status filter")
    include_demo: bool = Field(default=True, description="Include demo incidents alongside live records")
    limit: int = Field(default=15, ge=1, le=50, description="Max incidents to return")


class NationalSituationArgs(BaseModel):
    include_demo: bool = Field(default=True, description="Include flagged demo records")
    incident_id: Optional[str] = Field(default=None, description="Optional incident ID to scope KPIs")


class DistrictIntelligenceArgs(BaseModel):
    include_demo: bool = Field(default=True, description="Include flagged demo records")
    incident_id: Optional[str] = Field(default=None, description="Optional incident ID")
    state: Optional[str] = Field(default=None, description="Optional state name filter")
    district: Optional[str] = Field(default=None, description="Optional district name filter")


class IncidentScopedArgs(BaseModel):
    incident_id: str = Field(..., min_length=2, description="Target disaster incident ID")


class AffectedInfraArgs(BaseModel):
    incident_id: str = Field(..., min_length=2, description="Target disaster incident ID")
    asset_type: Optional[str] = Field(default=None, description="Filter by type: hospital, bridge, school, building, shelter")
    exposure_status: Optional[str] = Field(default=None, description="Filter e.g. potentially_exposed")
    limit: int = Field(default=40, ge=1, le=100, description="Max asset rows")


class CalculateRoutesArgs(BaseModel):
    incident_id: str = Field(..., min_length=2, description="Target disaster incident ID")
    origin_settlement_id: Optional[str] = Field(default=None, description="Origin settlement ID")
    dest_settlement_id: Optional[str] = Field(default=None, description="Destination settlement ID")


class ResourceAvailabilityArgs(BaseModel):
    incident_id: Optional[str] = Field(default=None, description="Optional incident ID")
    include_demo: bool = Field(default=True, description="Include flagged demo records")


class FieldReportsArgs(BaseModel):
    incident_id: str = Field(..., min_length=2, description="Target disaster incident ID")
    limit: int = Field(default=12, ge=1, le=30, description="Max field reports / alerts")


class ArchiveSearchArgs(BaseModel):
    query: Optional[str] = Field(default=None, description="Keyword query across historical incidents and NDMA SOPs")
    hazard: Optional[str] = Field(default=None, description="Optional hazard filter")
    state: Optional[str] = Field(default=None, description="Optional state filter")
    limit: int = Field(default=10, ge=1, le=25, description="Max historical incidents")


class SitrepArgs(BaseModel):
    incident_id: Optional[str] = Field(default=None, description="Optional incident ID; omit for national overview")
    include_demo: bool = Field(default=True, description="Include flagged demo records")


class MapContextArgs(BaseModel):
    incident_id: Optional[str] = Field(default=None, description="Optional incident ID")
    include_demo: bool = Field(default=True, description="Include flagged demo records")
    state: Optional[str] = Field(default=None, description="Optional state filter")
    hazard: Optional[str] = Field(default=None, description="Optional hazard filter")


class LiveWeatherArgs(BaseModel):
    location_or_coords: str = Field(
        ...,
        min_length=1,
        max_length=160,
        description="City/district/state/country name (e.g. 'Mumbai', 'Morigaon, Assam') OR 'lat,lon' coordinates (e.g. '26.1445,91.7362').",
    )


class LiveEarthquakesArgs(BaseModel):
    region: str = Field(
        default="India",
        min_length=1,
        max_length=120,
        description="Region/country/state name (e.g. 'India', 'Assam', 'Himalayas', 'Japan', 'Global') or 'lat,lon'.",
    )
    hours: int = Field(default=168, ge=1, le=720, description="Lookback window in hours (default 168 = 7 days)")
    min_magnitude: float = Field(default=2.5, ge=0.0, le=9.0, description="Minimum magnitude threshold")
    limit: int = Field(default=15, ge=1, le=50, description="Max seismic events to return")


class LiveWebSearchArgs(BaseModel):
    query: str = Field(..., min_length=2, max_length=400, description="Search query for recent disaster news or updates.")
    max_results: int = Field(default=5, ge=1, le=5, description="Maximum number of web news results to return.")
