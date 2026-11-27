from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List

class TelemetryEvent(BaseModel):
    client_id: str = Field(..., description="Unique client identifier")
    host: str = Field(default="localhost", description="Originating node/hostname")
    timestamp: Optional[float] = None
    level: Optional[str] = "INFO"
    message: Optional[str] = ""
    source_ip: Optional[str] = None
    target_user: Optional[str] = None
    status_code: Optional[int] = None
    endpoint: Optional[str] = None
    duration_ms: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)

class TelemetryBatch(BaseModel):
    batch_id: Optional[str] = None
    client_id: str
    events: List[TelemetryEvent]
