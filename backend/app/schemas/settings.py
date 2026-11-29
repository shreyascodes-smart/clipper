from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class ProviderConfig(BaseModel):
    provider: str
    enabled: bool = False
    api_key_configured: bool = False
    model: Optional[str] = None
    daily_budget_inr: float = Field(0.0, ge=0)
    monthly_budget_inr: float = Field(0.0, ge=0)
    daily_requests: int = 0
    monthly_requests: int = 0
    daily_limit: int = 0
    monthly_limit: int = 0
    kill_switch: bool = True


class UsageSummary(BaseModel):
    provider: str
    total_requests: int
    total_input_tokens: int
    total_output_tokens: int
    estimated_cost_inr: float
