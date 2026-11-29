"""Settings routes: AI provider configuration (no keys returned) and usage."""
from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.db.session import async_session_factory
from app.schemas.settings import ProviderConfig, UsageSummary
from app.services.providers import ProviderManager

router = APIRouter()
settings = get_settings()
provider_manager = ProviderManager()


@router.get("/settings/providers", response_model=Dict[str, Any])
async def providers_status():
    return {
        "global_enabled": settings.CLOUD_AI_ENABLED,
        "default_budget_inr": 0.0,
        "providers": provider_manager.enabled_providers(),
        "configured": {
            "deepseek": bool(settings.DEEPSEEK_API_KEY),
            "nvidia": bool(settings.NVIDIA_API_KEY),
            "gemini": bool(settings.GEMINI_API_KEY),
        },
        "limits": {
            "daily_requests": settings.DAILY_REQUEST_LIMIT,
            "monthly_requests": settings.MONTHLY_REQUEST_LIMIT,
            "daily_budget_inr": settings.DAILY_BUDGET_INR,
            "monthly_budget_inr": settings.MONTHLY_BUDGET_INR,
            "max_output_tokens": settings.PER_REQUEST_MAX_TOKENS,
        },
    }


@router.get("/settings/usage", response_model=list[UsageSummary])
async def usage():
    async with async_session_factory() as session:
        from sqlalchemy import select, func
        from app.db.models import UsageLog
        res = await session.execute(
            select(
                UsageLog.provider,
                func.count(UsageLog.id).label("total_requests"),
                func.coalesce(func.sum(UsageLog.input_tokens), 0).label("input_tokens"),
                func.coalesce(func.sum(UsageLog.output_tokens), 0).label("output_tokens"),
                func.coalesce(func.sum(UsageLog.estimated_cost_inr), 0.0).label("estimated_cost_inr"),
            ).group_by(UsageLog.provider)
        )
        rows = res.all()
    return [
        UsageSummary(
            provider=r.provider,
            total_requests=r.total_requests,
            total_input_tokens=int(r.input_tokens or 0),
            total_output_tokens=int(r.output_tokens or 0),
            estimated_cost_inr=float(r.estimated_cost_inr or 0.0),
        )
        for r in rows
    ]
