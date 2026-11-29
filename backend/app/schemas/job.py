from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel


class JobOut(BaseModel):
    id: str
    project_id: Optional[str]
    type: str
    status: str
    progress: int
    total: int
    message: Optional[str]
    error: Optional[str]
    result: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
