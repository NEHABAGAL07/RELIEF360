from datetime import datetime, timezone
from typing import Any, Dict, Optional


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def tool_envelope(
    tool_name: str,
    status: str,
    summary: str,
    source: str,
    data: Any,
    freshness_timestamp: Optional[str] = None,
    is_demo: bool = False,
    unavailable_reason: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "tool_name": tool_name,
        "status": status,
        "summary": summary,
        "source": source,
        "freshness_timestamp": freshness_timestamp or now_iso(),
        "is_demo": is_demo,
        "unavailable_reason": unavailable_reason,
        "data": data,
    }
