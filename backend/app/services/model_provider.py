"""Server-side model access layer.

Plan section 26: no model credentials, master prompts or orchestration logic
are ever shipped to a client. Every model call happens here, on the server.

Supported providers (selected with MDT_MODEL_PROVIDER):
  * openai            - OpenAI Chat Completions API
  * openai_compatible - any OpenAI-schema gateway (Azure, vLLM, institutional proxy,
                        or an LMArena gateway if/when official access is granted)
  * anthropic         - Anthropic Messages API
  * lmarena           - LMArena gateway adapter; DISABLED by default and never part
                        of the clinical decision path without explicit enablement
                        (see docs/lmarena-integration.md)

No credential present => ModelProviderNotConfigured. The system refuses to run
rather than silently degrading clinical output.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.errors import ModelProviderNotConfigured, UpstreamModelError

logger = __import__("logging").getLogger(__name__)

# Rough list prices (USD per 1M tokens) for cost telemetry only; unknown => 0.
_PRICE_PER_MTOK: dict[str, tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "claude-sonnet-4": (3.00, 15.00),
    "claude-opus-4": (15.00, 75.00),
    "claude-haiku-3.5": (0.80, 4.00),
}


@dataclass
class ModelResponse:
    text: str
    model: str
    model_version: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    cost_usd: float
    raw: dict[str, Any] = field(default_factory=dict)


class ModelProvider(Protocol):
    name: str

    async def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = True,
        model: str | None = None,
    ) -> ModelResponse: ...


_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def extract_json(text: str) -> dict[str, Any]:
    """Best-effort JSON extraction; raises ValueError when nothing parses."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates = []
    if fence:
        candidates.append(fence.group(1))
    candidates.append(text)
    match = _JSON_BLOCK.search(text)
    if match:
        candidates.append(match.group(0))
    for candidate in candidates:
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, TypeError):
            continue
    raise ValueError("Model output did not contain a JSON object")


class _HttpProviderBase:
    """Shared HTTP plumbing: retries, timeouts, usage extraction."""

    name = "base"
    default_base_url = ""
    _json_mode_supported = True

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.base_url = (settings.model_base_url or self.default_base_url).rstrip("/")
        self.api_key = settings.model_api_key or ""
        self.default_model = settings.model_name

    # ---- hooks implemented by subclasses ---------------------------------
    def _url(self) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def _headers(self) -> dict[str, str]:  # pragma: no cover - overridden
        raise NotImplementedError

    def _body(
        self, *, model: str, system: str, user: str, temperature: float, max_tokens: int, json_mode: bool
    ) -> dict[str, Any]:  # pragma: no cover - overridden
        raise NotImplementedError

    def _parse(self, payload: dict[str, Any]) -> tuple[str, int, int, str]:  # pragma: no cover
        raise NotImplementedError

    # ---- shared call path -------------------------------------------------
    async def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = True,
        model: str | None = None,
    ) -> ModelResponse:
        if not self.api_key:
            raise ModelProviderNotConfigured(
                "No model credential configured on the server. "
                "Set MDT_MODEL_PROVIDER and MDT_MODEL_API_KEY (see docs/deployment.md)."
            )

        use_json = json_mode and self._json_mode_supported
        body = self._body(
            model=model or self.default_model,
            system=system,
            user=user,
            temperature=self.settings.model_temperature if temperature is None else temperature,
            max_tokens=self.settings.model_max_tokens if max_tokens is None else max_tokens,
            json_mode=use_json,
        )
        started = time.perf_counter()
        last_error: Exception | None = None

        async with httpx.AsyncClient(timeout=self.settings.model_timeout_seconds) as client:
            for attempt in range(self.settings.model_max_retries + 1):
                try:
                    response = await client.post(self._url(), headers=self._headers(), json=body)
                    if response.status_code >= 400:
                        raise UpstreamModelError(
                            f"Model provider returned HTTP {response.status_code}",
                            details={"body": response.text[:500]},
                        )
                    payload = response.json()
                    text, tokens_in, tokens_out, model_version = self._parse(payload)
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    return ModelResponse(
                        text=text,
                        model=model or self.default_model,
                        model_version=model_version or model or self.default_model,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        latency_ms=latency_ms,
                        cost_usd=self._estimate_cost(model or self.default_model, tokens_in, tokens_out),
                        raw=payload,
                    )
                except (httpx.HTTPError, UpstreamModelError) as exc:  # transient
                    last_error = exc
                    if attempt >= self.settings.model_max_retries:
                        break
                    await asyncio.sleep(0.5 * (2**attempt))

        raise UpstreamModelError(
            "Model provider call failed",
            details={"error": str(last_error), "provider": self.name},
        )

    @staticmethod
    def _estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
        rates = _PRICE_PER_MTOK.get(model)
        if not rates:
            return 0.0
        return round((tokens_in / 1_000_000) * rates[0] + (tokens_out / 1_000_000) * rates[1], 6)


class OpenAICompatibleProvider(_HttpProviderBase):
    name = "openai_compatible"
    default_base_url = "https://api.openai.com/v1"

    def _url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def _body(self, *, model, system, user, temperature, max_tokens, json_mode) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        return body

    def _parse(self, payload: dict[str, Any]) -> tuple[str, int, int, str]:
        choice = (payload.get("choices") or [{}])[0]
        text = choice.get("message", {}).get("content", "") or ""
        usage = payload.get("usage") or {}
        return text, int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0), payload.get("model", "")


class OpenAIProvider(OpenAICompatibleProvider):
    name = "openai"


class AnthropicProvider(_HttpProviderBase):
    name = "anthropic"
    default_base_url = "https://api.anthropic.com"
    _json_mode_supported = False  # steer via prompting, then extract

    def _url(self) -> str:
        return f"{self.base_url}/v1/messages"

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

    def _body(self, *, model, system, user, temperature, max_tokens, json_mode) -> dict[str, Any]:
        suffix = "\n\nRespond with a single valid JSON object and nothing else." if json_mode else ""
        return {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system,
            "messages": [{"role": "user", "content": user + suffix}],
        }

    def _parse(self, payload: dict[str, Any]) -> tuple[str, int, int, str]:
        blocks = payload.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = payload.get("usage") or {}
        return (
            text,
            int(usage.get("input_tokens") or 0),
            int(usage.get("output_tokens") or 0),
            payload.get("model", ""),
        )


class LmarenaProvider(OpenAICompatibleProvider):
    """LMArena gateway adapter.

    Disabled by default. lmarena.ai does not publish a general-purpose public
    inference API; this adapter targets an OpenAI-compatible endpoint that the
    operator supplies (approved gateway / private deployment). It must stay out
    of the clinical decision path until the operator has verified the current
    LMArena terms (docs/lmarena-integration.md).
    """

    name = "lmarena"
    default_base_url = ""  # must be provided explicitly

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        if not settings.model_base_url:
            raise ModelProviderNotConfigured(
                "LMArena adapter requires MDT_MODEL_BASE_URL to point at an "
                "authorised OpenAI-compatible LMArena gateway."
            )


_PROVIDERS: dict[str, type[_HttpProviderBase]] = {
    "openai": OpenAIProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "anthropic": AnthropicProvider,
    "lmarena": LmarenaProvider,
}


def build_provider(settings: Settings | None = None) -> ModelProvider:
    settings = settings or get_settings()
    if settings.model_provider == "none":
        raise ModelProviderNotConfigured(
            "MDT_MODEL_PROVIDER is 'none'. Configure a server-side model provider "
            "before running MDT sessions."
        )
    provider_cls = _PROVIDERS.get(settings.model_provider)
    if provider_cls is None:  # pragma: no cover - guarded by Settings literal
        raise ModelProviderNotConfigured(f"Unknown provider '{settings.model_provider}'")
    return provider_cls(settings)


class ProviderBundle:
    """Resolves per-agent model overrides while keeping one shared config.

    `provider=` injects an explicit implementation. Production always builds
    from server settings; the injection point exists for automated tests, which
    must exercise the protocol without a live model credential.
    """

    def __init__(
        self, settings: Settings | None = None, provider: ModelProvider | None = None
    ) -> None:
        self.settings = settings or get_settings()
        self._override = provider
        self._cache: dict[str, ModelProvider] = {}

    def for_model(self, model: str | None = None) -> ModelProvider:
        if self._override is not None:
            return self._override
        key = model or "default"
        if key not in self._cache:
            self._cache[key] = build_provider(self.settings)
        return self._cache[key]

    @property
    def configured(self) -> bool:
        return True if self._override is not None else self.settings.model_provider_configured


async def complete_json(
    provider: ModelProvider,
    *,
    system: str,
    user: str,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> tuple[dict[str, Any], ModelResponse]:
    """Call the model and parse a JSON object, with one repair attempt."""
    try:
        response = await provider.complete(
            system=system, user=user, model=model, temperature=temperature,
            max_tokens=max_tokens, json_mode=True,
        )
        return extract_json(response.text), response
    except (ValueError, KeyError, IndexError) as first_error:
        logger.warning("Model returned non-JSON output; retrying with repair instruction")
        repair_user = (
            user
            + "\n\nYour previous response could not be parsed as JSON "
            f"({first_error}). Return ONLY a single valid JSON object, no markdown, no commentary."
        )
        response = await provider.complete(
            system=system, user=repair_user, model=model, temperature=temperature,
            max_tokens=max_tokens, json_mode=True,
        )
        try:
            return extract_json(response.text), response
        except ValueError as second_error:
            raise UpstreamModelError(
                "Model output was not valid JSON after repair attempt",
                details={"error": str(second_error)},
            ) from second_error
