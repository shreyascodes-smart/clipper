from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class ClipBase(BaseModel):
    start_time: float = Field(..., ge=0)
    end_time: float = Field(..., gt=0)
    width: int = Field(1080, gt=0)
    height: int = Field(1920, gt=0)
    fps: int = Field(30, gt=0)


class ClipCreate(ClipBase):
    project_id: str
    candidate_id: Optional[str] = None


class ClipUpdate(BaseModel):
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[int] = None
    settings: Optional[Dict[str, Any]] = None


class ClipOut(ClipBase):
    id: str
    project_id: str
    candidate_id: Optional[str]
    duration: float
    output_path: Optional[str]
    status: str
    error: Optional[str]
    settings: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ClipRenderRequest(BaseModel):
    clip_id: str
    render_settings: Optional[Dict[str, Any]] = None
