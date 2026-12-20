from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, HttpUrl, field_validator


class ProjectCreate(BaseModel):
    name: str
    source_url: Optional[str] = None


class ProjectOut(BaseModel):
    manifest: Optional[dict] = None
    id: str
    name: str
    source_url: Optional[str]
    source_path: Optional[str]
    source_duration: Optional[float]
    source_width: Optional[int]
    source_height: Optional[int]
    source_fps: Optional[float]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = None
    manifest: Optional[Dict[str, Any]] = None
