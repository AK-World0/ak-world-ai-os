from __future__ import annotations

from pydantic import BaseModel


class WorkspaceContext(BaseModel):
    id: str
    tenant_number: str
    slug: str
    name: str
    status: str
    role: str
    permissions: list[str]
