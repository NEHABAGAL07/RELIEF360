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
    RESOLVED = "resolved"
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


class SeverityLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    HIGH = "high"
    CRITICAL = "critical"


class OrganizationType(str, Enum):
    NDMA = "ndma"
    SDMA = "sdma"
    NDRF = "ndrf"
    SDRF = "sdrf"
    NGO = "ngo"
    LOCAL_GOV = "local_gov"
    RESEARCH = "research"
    OTHER = "other"


class AccountRole(str, Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    FIELD_TEAM = "field_team"
    VIEWER = "viewer"


class RegionLevel(str, Enum):
    COUNTRY = "country"
    STATE = "state"
    DISTRICT = "district"
    SUBDISTRICT = "subdistrict"
    REGION = "region"


class StationType(str, Enum):
    RIVER_GAUGE = "river_gauge"
    WEATHER_STATION = "weather_station"
    RAIN_GAUGE = "rain_gauge"
    AWS = "aws"


class TelemetryAlertStatus(str, Enum):
    NORMAL = "normal"
    ABOVE_WARNING = "above_warning"
    ABOVE_DANGER = "above_danger"
    EXTREME = "extreme"


class AllocationStatus(str, Enum):
    RESERVED = "reserved"
    DISPATCHED = "dispatched"
    DELIVERED = "delivered"
    RETURNED = "returned"
    CANCELLED = "cancelled"


class EvacuationStatus(str, Enum):
    REQUESTED = "requested"
    TRIAGED = "triaged"
    ASSIGNED = "assigned"
    EVACUATED = "evacuated"
    CANCELLED = "cancelled"


class DeliveryChannel(str, Enum):
    IN_APP = "in_app"
    WEBSOCKET = "websocket"
    EMAIL = "email"
    SMS = "sms"
    WEBHOOK = "webhook"


class DeliveryStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
