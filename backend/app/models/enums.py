from enum import Enum


class IncidentMode(str, Enum):
    ACTIVE = "active"
    HISTORICAL = "historical"
    DEMO = "demo"


class DataRole(str, Enum):
    OFFICIAL_REPORTED = "official_reported"
    SATELLITE_OBSERVED = "satellite_observed"
    MODEL_ESTIMATE = "model_estimate"
    VALIDATION_REFERENCE = "validation_reference"
    FIELD_CONFIRMED = "field_confirmed"
    DEMO = "demo"


class VerificationStatus(str, Enum):
    OFFICIAL_VERIFIED = "official_verified"
    FIELD_CONFIRMED = "field_confirmed"
    UNVERIFIED = "unverified"
    DISPUTED = "disputed"
    DEMO = "demo"


class AnalysisStatus(str, Enum):
    NOT_STARTED = "not_started"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class OperationalStatus(str, Enum):
    OPEN = "open"
    PARTIALLY_BLOCKED = "partially_blocked"
    BLOCKED = "blocked"
    DESTROYED = "destroyed"
    UNKNOWN = "unknown"
