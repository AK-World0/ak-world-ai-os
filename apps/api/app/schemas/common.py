from datetime import datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str


class MessageResponse(BaseModel):
    message: str


class HealthDependency(BaseModel):
    name: str
    status: str
    latency_ms: float
    detail: str | None = None


class ReadinessResponse(BaseModel):
    status: str
    service: str
    environment: str
    checked_at: datetime
    dependencies: dict[str, HealthDependency]
