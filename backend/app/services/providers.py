"""AI provider abstraction with strict budget enforcement. Local-first; cloud opt-in."""
import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

import httpx

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.models import UsageLog
from app.db.session import async_session_factory

setup_logging()
import logging
logger = logging.getLogger("clippers.providers")

settings = get_settings()

CACHE_DIR = os.path.join(settings.DATA_DIR, "llm_cache")
os.makedirs(CACHE_DIR, exist_ok=True)


class ProviderError(Exception):
    pass


@dataclass
class ProviderBudget:
    provider: str
    enabled: bool = False
    daily_limit: int = 0
    monthly_limit: int = 0
    daily_budget_inr: float = 0.0
    monthly_budget_inr: float = 0.0
    kill_switch: bool = True
    daily_requests: int = 0
    monthly_requests: int = 0
    daily_spent_inr: float = 0.0
    monthly_spent_inr: float = 0.0


class ProviderManager:
    def __init__(self) -> None:
        self.last_call = {}
        self._providers: Dict[str, ProviderBudget] = {
            "deepseek": ProviderBudget(
                provider="deepseek",
                enabled=settings.DEEPSEEK_ENABLED and settings.CLOUD_AI_ENABLED,
                daily_limit=settings.DAILY_REQUEST_LIMIT,
                monthly_limit=settings.MONTHLY_REQUEST_LIMIT,
                daily_budget_inr=settings.DAILY_BUDGET_INR,
                monthly_budget_inr=settings.MONTHLY_BUDGET_INR,
            ),
            "nvidia": ProviderBudget(
                provider="nvidia",
                enabled=settings.NVIDIA_ENABLED and settings.CLOUD_AI_ENABLED,
                daily_limit=settings.DAILY_REQUEST_LIMIT,
                monthly_limit=settings.MONTHLY_REQUEST_LIMIT,
                daily_budget_inr=settings.DAILY_BUDGET_INR,
                monthly_budget_inr=settings.MONTHLY_BUDGET_INR,
            ),
            "gemini": ProviderBudget(
                provider="gemini",
                enabled=settings.GEMINI_ENABLED and settings.CLOUD_AI_ENABLED,
                daily_limit=settings.DAILY_REQUEST_LIMIT,
                monthly_limit=settings.MONTHLY_REQUEST_LIMIT,
                daily_budget_inr=settings.DAILY_BUDGET_INR,
                monthly_budget_inr=settings.MONTHLY_BUDGET_INR,
            ),
        }
        # reset counters at month/day boundaries lazily via usage logs

    def enabled_providers(self) -> Dict[str, bool]:
        return {p: b.enabled and not b.kill_switch for p, b in self._providers.items()}

    def global_enabled(self) -> bool:
        return settings.CLOUD_AI_ENABLED

    def _key(self, provider: str, model: str, task: str, payload: str) -> str:
        h = hashlib.sha256(f"{provider}:{model}:{task}:{payload}".encode()).hexdigest()
        return os.path.join(CACHE_DIR, f"{h}.json")

    def _cache_get(self, key: str) -> Optional[Any]:
        try:
            with open(key, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _cache_put(self, key: str, value: Any) -> None:
        try:
            with open(key, "w", encoding="utf-8") as f:
                json.dump(value, f)
        except Exception:
            pass

    async def _record_usage(
        self, provider: str, model: str, task: str, inp_tok: int, out_tok: int, cost_inr: float, allowed: bool
    ) -> None:
        import uuid
        async with async_session_factory() as session:
            session.add(
                UsageLog(
                    id=uuid.uuid4().hex,
                    provider=provider,
                    model=model,
                    task=task,
                    input_tokens=inp_tok,
                    output_tokens=out_tok,
                    estimated_cost_inr=cost_inr,
                    allowed=allowed,
                )
            )
            await session.commit()

    async def allowed(
        self, provider: str, estimated_input_tokens: int = 0
    ) -> Optional[str]:
        """Return None if allowed, or a denial reason string."""
        if not settings.CLOUD_AI_ENABLED:
            return "Cloud AI is disabled globally (opt-in). Set CLOUD_AI_ENABLED=true to allow provider requests."
        b = self._providers.get(provider)
        if not b:
            return f"Unknown provider: {provider}"
        if not b.enabled or b.kill_switch:
            return f"Provider {provider} is disabled or kill-switched."

        async with async_session_factory() as session:
            from sqlalchemy import select, func
            today = datetime.utcnow().date()
            month_start = today.replace(day=1)
            dr = await session.execute(
                select(func.count(UsageLog.id)).where(
                    UsageLog.provider == provider,
                    UsageLog.allowed == True,
                    func.date(UsageLog.request_at) == today,
                )
            )
            mr = await session.execute(
                select(func.count(UsageLog.id)).where(
                    UsageLog.provider == provider,
                    UsageLog.allowed == True,
                    UsageLog.request_at >= month_start,
                )
            )
            ds = await session.execute(
                select(func.coalesce(func.sum(UsageLog.estimated_cost_inr), 0.0)).where(
                    UsageLog.provider == provider,
                    UsageLog.allowed == True,
                    func.date(UsageLog.request_at) == today,
                )
            )
            ms = await session.execute(
                select(func.coalesce(func.sum(UsageLog.estimated_cost_inr), 0.0)).where(
                    UsageLog.provider == provider,
                    UsageLog.allowed == True,
                    UsageLog.request_at >= month_start,
                )
            )
        daily_req = dr.scalar() or 0
        monthly_req = mr.scalar() or 0
        daily_spent = float(ds.scalar() or 0.0)
        monthly_spent = float(ms.scalar() or 0.0)

        if settings.DAILY_REQUEST_LIMIT and daily_req >= settings.DAILY_REQUEST_LIMIT:
            return f"Daily request limit reached for {provider}."
        if settings.MONTHLY_REQUEST_LIMIT and monthly_req >= settings.MONTHLY_REQUEST_LIMIT:
            return f"Monthly request limit reached for {provider}."
        if settings.DAILY_BUDGET_INR and daily_spent >= settings.DAILY_BUDGET_INR:
            return f"Daily budget reached for {provider}."
        if settings.MONTHLY_BUDGET_INR and monthly_spent >= settings.MONTHLY_BUDGET_INR:
            return f"Monthly budget reached for {provider}."
        return None

    async def chat(
        self,
        provider: str,
        model: str,
        messages: list,
        task: str = "general",
        cache_ttl_seconds: int = 86400,
        max_output_tokens: int | None = None,
    ) -> Dict[str, Any]:
        """Send a chat request only if budgets allow. Returns {text, provider, model, cached}."""
        reason = await self.allowed(provider)
        if reason:
            raise ProviderError(reason)

        verified = {p.strip() for p in settings.FREE_TIER_MODELS.split(",") if p.strip()}
        if not model or f"{provider}/{model}" not in verified:
            raise ProviderError("No verified free-tier access configured for this model")
        if settings.DAILY_REQUEST_LIMIT <= 0:
            raise ProviderError("Set a positive daily request limit for optional cloud inference")
        max_tokens = min(max_output_tokens or settings.PER_REQUEST_MAX_TOKENS, settings.PER_REQUEST_MAX_TOKENS)
        if max_tokens <= 0:
            raise ProviderError("Set a positive token limit")
        payload_text = json.dumps([provider, model, task, messages], sort_keys=True)
        key = self._key(provider, model, task, payload_text)
        cached = self._cache_get(key)
        if cached:
            logger.info("llm.cache_hit", extra={"provider": provider, "task": task})
            cached["cached"] = True
            return cached

        now = time.monotonic()
        if now - self.last_call.get(provider, -60) < 5:
            raise ProviderError("Wait five seconds between uncached provider requests")
        self.last_call[provider] = now
        if provider == "deepseek":
            result = await self._deepseek_chat(model, messages, max_tokens)
        elif provider == "nvidia":
            result = await self._nvidia_chat(model, messages, max_tokens)
        elif provider == "gemini":
            result = await self._gemini_chat(model, messages, max_tokens)
        else:
            raise ProviderError(f"Unsupported provider: {provider}")

        result["cached"] = False
        result["task"] = task
        try:
            self._cache_put(key, result)
        except Exception:
            pass
        await self._record_usage(
            provider, model, task,
            result.get("input_tokens", 0), result.get("output_tokens", 0),
            result.get("estimated_cost_inr", 0.0), True,
        )
        return result

    async def _http_post(self, url: str, headers: dict, json_body: dict, timeout: float = 30.0) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=timeout) as client:
            res = await client.post(url, headers=headers, json=json_body)
        if res.status_code >= 400:
            raise ProviderError(f"Provider returned HTTP {res.status_code}")
        return res.json()

    async def _deepseek_chat(self, model: str, messages: list, max_tokens: int) -> Dict[str, Any]:
        key = settings.DEEPSEEK_API_KEY
        if not key:
            raise ProviderError("DeepSeek API key not configured")
        body = {
            "model": model or settings.DEEPSEEK_MODEL,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.4,
        }
        data = await self._http_post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            body,
        )
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return {
            "text": text,
            "provider": "deepseek",
            "model": body["model"],
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
            "estimated_cost_inr": 0.0,
        }

    async def _nvidia_chat(self, model: str, messages: list, max_tokens: int) -> Dict[str, Any]:
        key = settings.NVIDIA_API_KEY
        if not key:
            raise ProviderError("NVIDIA API key not configured")
        body = {
            "model": model or settings.NVIDIA_MODEL,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.4,
        }
        data = await self._http_post(
            f"{settings.NVIDIA_BASE_URL}/chat/completions",
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            body,
        )
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return {
            "text": text,
            "provider": "nvidia",
            "model": body["model"],
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
            "estimated_cost_inr": 0.0,
        }

    async def _gemini_chat(self, model: str, messages: list, max_tokens: int) -> Dict[str, Any]:
        key = settings.GEMINI_API_KEY
        if not key:
            raise ProviderError("Gemini API key not configured")
        contents = []
        for m in messages:
            role = "user" if m.get("role") != "model" else "model"
            contents.append({"role": role, "parts": [{"text": m.get("content", "")}]})
        body = {"contents": contents, "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.4}}
        data = await self._http_post(
            f"{settings.GEMINI_BASE_URL}/models/{model or settings.GEMINI_MODEL}:generateContent",
            {"Content-Type": "application/json", "x-goog-api-key": key},
            body,
        )
        text = ""
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            text = json.dumps(data)[:1000]
        return {
            "text": text,
            "provider": "gemini",
            "model": model or settings.GEMINI_MODEL,
            "input_tokens": 0,
            "output_tokens": 0,
            "estimated_cost_inr": 0.0,
        }
