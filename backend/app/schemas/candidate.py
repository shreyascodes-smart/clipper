from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CandidateBase(BaseModel):
    start_time: float = Field(..., ge=0)
    end_time: float = Field(..., gt=0)
    score: float = Field(..., ge=0, le=100)
    title: Optional[str] = None
    hook: Optional[str] = None
    explanation: Optional[str] = None
    transcript_excerpt: Optional[str] = None
    topic: Optional[str] = None
    tone: Optional[str] = None
    rejected: bool = False
    selected: bool = False
    factor_scores: Optional[Dict[str, float]] = None


class CandidateCreate(CandidateBase):
    project_id: str


class CandidateOut(CandidateBase):
    alternate_hooks: List[str] = Field(default_factory=list)
    id: str
    project_id: str
    duration: float
    rank: int
    thumbnail_path: Optional[str]
    overlap_group: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class CandidateUpdate(BaseModel):
    title: Optional[str] = None
    hook: Optional[str] = None
    explanation: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    rejected: Optional[bool] = None
    selected: Optional[bool] = None


class SegmentRequest(BaseModel):
    project_id: str
    target_min_duration: float = 15.0
    target_max_duration: float = 60.0
    min_score: float = 60.0
    max_candidates: int = 10
