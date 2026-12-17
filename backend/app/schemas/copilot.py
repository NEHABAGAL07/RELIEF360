from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CopilotToolCallRecord(BaseModel):
    tool_name: str
    status: str  # ok | unavailable | error
    summary: str
    source: str
    freshness_timestamp: Optional[str] = None
    is_demo: bool = False
    unavailable_reason: Optional[str] = None


class WorkspaceAction(BaseModel):
    action_type: str  # navigate | select_incident | focus_map | highlight_settlement | toggle_layer | open_report
    workspace: str  # command | mapping | impact | rescue | reports | watch | copilot
    label: str
    params: Dict[str, Any] = Field(default_factory=dict)


class ActionProposalOut(BaseModel):
    id: str
    conversation_id: Optional[str] = None
    incident_id: str
    risk_tier: str  # read_only | low_risk | critical
    action_type: str
    title: str
    target_location: Optional[str] = None
    resources_involved: List[str] = Field(default_factory=list)
    expected_impact: str
    warnings: List[str] = Field(default_factory=list)
    payload_json: Dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = True
    status: str
    execution_result_json: Optional[Dict[str, Any]] = None
    decided_by: Optional[str] = None
    decided_at: Optional[datetime] = None
    created_at: datetime


class CopilotQueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    incident_id: Optional[str] = None
    conversation_id: Optional[str] = None


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)
    incident_id: Optional[str] = None


class ActionDecisionRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


class ToolInvokeRequest(BaseModel):
    incident_id: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)


class FieldReportAnalyzeRequest(BaseModel):
    incident_id: str
    raw_text: str = Field(..., min_length=5, max_length=4000)
    reporter_name: Optional[str] = Field(default=None, max_length=128)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    attachments: Optional[List[Dict[str, Any]]] = None
    submit: bool = False


class KnowledgeCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    category: str = Field(default="sop", max_length=64)
    source_organization: str = Field(..., min_length=2, max_length=255)
    source_url: Optional[str] = None
    content: str = Field(..., min_length=10, max_length=50000)
