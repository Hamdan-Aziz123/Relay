"""Talking to the AI model.

Relay never calls a model directly from business code. It calls an
`AIProvider`, which hides the details and turns every failure into one of four
clear errors:

- AIUnavailableError    Ollama isn't running / can't be reached      → retry later
- AIModelMissingError   the chosen model isn't downloaded           → tell the admin
- AITimeoutError        the model took too long                     → retry later
- AIInvalidOutputError  the answer isn't JSON / doesn't fit schema  → one corrective retry

Providers:
- OllamaProvider: the real local model, through Ollama's HTTP API on your Mac.
- RuleBasedProvider: no AI at all; simple keyword rules. Used in tests and as a
  demo fallback, so the app still works on a machine without Ollama.
"""

import json
import re
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

import httpx

from app.core.config import get_settings
from app.services.normalization import parse_budget


class AIError(Exception):
    code = "AI_ERROR"
    retryable = False

    def __init__(self, message: str, raw_output: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.raw_output = raw_output


class AIUnavailableError(AIError):
    code = "AI_UNAVAILABLE"
    retryable = True


class AIModelMissingError(AIError):
    code = "AI_MODEL_MISSING"


class AITimeoutError(AIError):
    code = "AI_TIMEOUT"
    retryable = True


class AIInvalidOutputError(AIError):
    code = "AI_INVALID_OUTPUT"


@dataclass
class Message:
    role: str  # system | user | assistant
    content: str


@dataclass
class ProviderResult:
    data: dict[str, Any]
    raw_output: str
    duration_ms: int
    model: str
    provider: str


@dataclass
class ModelInfo:
    name: str
    size_bytes: int | None = None
    quantization: str | None = None


@dataclass
class ProviderStatus:
    available: bool
    provider: str
    models: list[ModelInfo] = field(default_factory=list)
    error_code: str | None = None
    message: str | None = None


class AIProvider(Protocol):
    name: str

    def generate_structured(
        self,
        messages: list[Message],
        schema: dict[str, Any],
        *,
        model: str,
        timeout_s: float,
        temperature: float,
    ) -> ProviderResult: ...

    def status(self) -> ProviderStatus: ...


def _parse_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    # Some models wrap JSON in ```json fences or add a <think> block.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AIInvalidOutputError("The model's answer is not valid JSON.", raw_output=raw) from exc
    if not isinstance(data, dict):
        raise AIInvalidOutputError("The model's answer is not a JSON object.", raw_output=raw)
    return data


class OllamaProvider:
    """Ollama's /api/chat with `format=<JSON schema>` (structured outputs)."""

    name = "ollama"

    def __init__(self, base_url: str | None = None, connect_timeout_s: float | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.connect_timeout_s = connect_timeout_s or settings.ai_connect_timeout_seconds

    def _timeout(self, read_s: float) -> httpx.Timeout:
        return httpx.Timeout(read_s, connect=self.connect_timeout_s)

    def generate_structured(
        self,
        messages: list[Message],
        schema: dict[str, Any],
        *,
        model: str,
        timeout_s: float,
        temperature: float,
    ) -> ProviderResult:
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "format": schema,
            "stream": False,
            "keep_alive": "10m",  # keep the model in memory between leads
            "options": {"temperature": temperature},
        }
        if model.startswith("qwen3"):
            body["think"] = False  # Qwen3's "thinking" is slow on a CPU and not needed here
        started = time.monotonic()
        try:
            response = httpx.post(
                f"{self.base_url}/api/chat", json=body, timeout=self._timeout(timeout_s)
            )
        except httpx.TimeoutException as exc:
            raise AITimeoutError(
                f"The model didn't answer within {int(timeout_s)} seconds."
            ) from exc
        except httpx.HTTPError as exc:
            raise AIUnavailableError(
                "Can't reach Ollama. Is the Ollama app running on your Mac?"
            ) from exc
        duration_ms = int((time.monotonic() - started) * 1000)

        if response.status_code == 404 and "not found" in response.text.lower():
            raise AIModelMissingError(
                f"The model '{model}' isn't downloaded. Run: ollama pull {model}"
            )
        if response.status_code >= 500:
            raise AIUnavailableError(f"Ollama returned an error ({response.status_code}).")
        if response.status_code >= 400:
            raise AIInvalidOutputError(f"Ollama refused the request ({response.status_code}).")
        try:
            payload = response.json()
        except ValueError as exc:
            raise AIInvalidOutputError("Ollama's reply wasn't JSON.") from exc
        raw = str(payload.get("message", {}).get("content", ""))
        if not raw.strip():
            raise AIInvalidOutputError("The model returned an empty answer.", raw_output=raw)
        return ProviderResult(
            data=_parse_json(raw),
            raw_output=raw,
            duration_ms=duration_ms,
            model=model,
            provider=self.name,
        )

    def status(self) -> ProviderStatus:
        try:
            response = httpx.get(f"{self.base_url}/api/tags", timeout=self._timeout(5))
            response.raise_for_status()
            models = [
                ModelInfo(
                    name=str(item.get("name", "")),
                    size_bytes=item.get("size"),
                    quantization=(item.get("details") or {}).get("quantization_level"),
                )
                for item in response.json().get("models", [])
            ]
        except httpx.HTTPError:
            return ProviderStatus(
                available=False,
                provider=self.name,
                error_code=AIUnavailableError.code,
                message="Can't reach Ollama. Open the Ollama app on your Mac and try again.",
            )
        return ProviderStatus(available=True, provider=self.name, models=models)


# ---------------------------------------------------------------- rule-based fallback

_CITIES = (
    "lahore",
    "karachi",
    "islamabad",
    "rawalpindi",
    "faisalabad",
    "multan",
    "peshawar",
    "quetta",
    "sialkot",
    "gujranwala",
    "dubai",
    "london",
)
_AREAS = ("dha", "gulberg", "bahria town", "johar town", "model town", "clifton", "f-7", "e-11")
_TYPES = ("apartment", "flat", "house", "villa", "plot", "office", "shop", "commercial")


class RuleBasedProvider:
    """Keyword rules instead of AI. Honest about being simple: confidence stays modest."""

    name = "rules"

    def generate_structured(
        self,
        messages: list[Message],
        schema: dict[str, Any],
        *,
        model: str,
        timeout_s: float,
        temperature: float,
    ) -> ProviderResult:
        started = time.monotonic()
        user = next((m.content for m in messages if m.role == "user"), "")
        found = re.findall(r"<customer_message>(.*?)</customer_message>", user, flags=re.DOTALL)
        text = (found[-1] if found else user).strip()
        title = str(schema.get("title", ""))
        if title == "EmailDraftOutput":
            data = _draft_with_rules(text)
        elif title == "ConversationSummary":
            data = _summary_with_rules(found)
        elif title == "SentimentResult":
            data = _sentiment_with_rules(text)
        else:
            data = extract_with_rules(text)
        return ProviderResult(
            data=data,
            raw_output=json.dumps(data),
            duration_ms=int((time.monotonic() - started) * 1000),
            model="rules",
            provider=self.name,
        )

    def status(self) -> ProviderStatus:
        return ProviderStatus(available=True, provider=self.name, models=[ModelInfo(name="rules")])


def extract_with_rules(text: str) -> dict[str, Any]:
    lower = text.lower()
    intent = "unknown"
    for word, value in (
        ("rent", "rent"),
        ("invest", "invest"),
        ("sell", "sell"),
        ("buy", "buy"),
        ("purchase", "buy"),
    ):
        if word in lower:
            intent = value
            break
    budget: Decimal | None = None
    money = re.search(
        r"\d[\d,]*(?:\.\d+)?\s*(?:crore|cr|lakh|lac|million|m\b)"
        r"|(?:pkr|rs\.?)\s*\d[\d,]*(?:\.\d+)?",
        lower,
    )
    if money:
        budget = parse_budget(money.group(0))
    location = next((c.title() for c in _CITIES if c in lower), None)
    area = next((a.upper() if len(a) <= 4 else a.title() for a in _AREAS if a in lower), None)
    prop_type = next((t for t in _TYPES if t in lower), None)
    size_match = re.search(r"(\d+)\s*-?\s*(bed|bedroom|marla|kanal)", lower)
    months: float | None = None
    m = re.search(r"(\d+)\s*(month|week|year)", lower)
    if m:
        unit = m.group(2)
        months = float(m.group(1)) * (0.25 if unit == "week" else 12 if unit == "year" else 1)
    elif "asap" in lower or "as soon as possible" in lower or "urgent" in lower:
        months = 1
    if months is None:
        urgency = "unknown"
    else:
        urgency = "high" if months <= 3 else "medium" if months <= 6 else "low"
    found = {
        "intent": 0.7 if intent != "unknown" else 0.0,
        "budget": 0.7 if budget else 0.0,
        "location": 0.7 if location else 0.0,
        "timeline": 0.7 if months is not None else 0.0,
        "property_type": 0.7 if prop_type else 0.0,
    }
    missing = [
        label
        for key, label in (
            ("budget", "budget"),
            ("location", "location"),
            ("timeline", "timeline"),
            ("property_type", "property type"),
        )
        if not found[key]
    ]
    if not area:
        missing.append("preferred area")
    known = sum(1 for v in found.values() if v)
    return {
        "intent": intent,
        "budget_amount": float(budget) if budget else None,
        "currency": "PKR" if budget else None,
        "location": location,
        "preferred_area": area,
        "property_type": prop_type,
        "size": size_match.group(0) if size_match else None,
        "requirements": " ".join(
            x for x in (size_match.group(0) if size_match else "", prop_type or "") if x
        )
        or None,
        "timeline_text": m.group(0) if m else None,
        "timeline_months": months,
        "urgency": urgency,
        "missing_info": missing,
        "key_details": [],
        "summary": "Extracted with simple keyword rules (no AI model).",
        "next_action": "Call the customer to confirm their requirements.",
        "field_confidence": found,
        "confidence": round(0.3 + 0.1 * known, 2),
    }


def _draft_with_rules(text: str) -> dict[str, Any]:
    return {
        "subject": "Re: your inquiry",
        "body": (
            "Dear customer,\n\nThank you for contacting us. We have received your message "
            "and a member of our team will share suitable options shortly. Could you let us "
            "know a good time for a short call?\n\nKind regards"
        ),
        "tone_used": "professional",
        "assumptions": ["Written from a template (no AI model)."],
        "needs_info": ["Specific options to offer"],
    }


def _summary_with_rules(texts: list[str]) -> dict[str, Any]:
    data = extract_with_rules(" ".join(texts))
    requirements = [
        f"{label}: {value}"
        for label, value in (
            ("Intent", data["intent"] if data["intent"] != "unknown" else None),
            ("Budget", f"PKR {int(data['budget_amount']):,}" if data["budget_amount"] else None),
            ("Location", data["location"]),
            ("Timeline", data["timeline_text"]),
        )
        if value
    ]
    return {
        "overview": f"{len(texts)} customer message(s). Summary made with keyword rules.",
        "requirements": requirements,
        "decisions": [],
        "outstanding_questions": [f"Confirm {m}" for m in data["missing_info"][:3]],
        "commitments": [],
        "next_steps": ["Reply to the customer"],
    }


_NEGATIVE = ("not happy", "disappointed", "angry", "worst", "complain", "no longer", "stop")
_POSITIVE = ("thank", "great", "perfect", "interested", "love", "excellent", "sounds good")


def _sentiment_with_rules(text: str) -> dict[str, Any]:
    lower = text.lower()
    if any(word in lower for word in _NEGATIVE):
        return {"label": "negative", "confidence": 0.6, "reason": "Negative words"}
    if any(word in lower for word in _POSITIVE):
        return {"label": "positive", "confidence": 0.6, "reason": "Positive words"}
    return {"label": "neutral", "confidence": 0.5, "reason": "No strong words"}


def get_provider(name: str | None = None) -> AIProvider:
    """The provider for an organization's setting (or the server default)."""
    chosen = name or get_settings().ai_provider
    if chosen == "rules":
        return RuleBasedProvider()
    return OllamaProvider()
