"""Lead score: plain, deterministic Python. The AI never sets the score.

    score = round( sum of weight * factor )   weights add up to 100, factors are 0 to 1

| Factor               | Weight | Factor value                                                 |
|----------------------|--------|--------------------------------------------------------------|
| Purchase intent      | 30     | buy/rent/invest/sell/service = 1.0 · unknown = 0             |
| Budget suitability   | 25     | inside the org's range = 1.0 · outside = 0.4 · none = 0      |
| Timeline             | 20     | ≤1 month 1.0 · ≤3 0.9 · ≤6 0.6 · ≤12 0.3 · later 0.1 · none 0 |
| Contact completeness | 15     | email + phone = 1.0 · one of them = 0.5                      |
| Requirement clarity  | 10     | type + size + area = 1.0 · two = 0.4 · one = 0.2             |

An AI-extracted value is used only when the model's confidence in that field
is at least 0.5; otherwise the factor counts as missing. Priority comes from
the score bands (High ≥ 80, Medium ≥ 60, else Low by default). All numbers come
from the organization's AI Agent settings.
"""

from dataclasses import dataclass
from typing import Any

from app.ai.schemas import QualificationExtraction

FACTORS: tuple[str, ...] = ("intent", "budget", "timeline", "contact", "clarity")
FACTOR_LABELS: dict[str, str] = {
    "intent": "Purchase intent",
    "budget": "Budget suitability",
    "timeline": "Timeline",
    "contact": "Contact completeness",
    "clarity": "Requirement clarity",
}
DEFAULT_WEIGHTS: dict[str, int] = {
    "intent": 30,
    "budget": 25,
    "timeline": 20,
    "contact": 15,
    "clarity": 10,
}
DEFAULT_PRIORITY_RULES: dict[str, Any] = {
    "high_min": 80,
    "medium_min": 60,
    "budget_min": 1_000_000,  # the price range of what the business sells (PKR)
    "budget_max": 1_000_000_000,
}
FIELD_CONFIDENCE_MIN = 0.5


@dataclass
class FactorResult:
    key: str
    label: str
    weight: int
    value: float
    points: float
    reason: str


@dataclass
class ScoreResult:
    score: int
    priority: str
    factors: list[FactorResult]

    def breakdown(self) -> dict[str, Any]:
        return {
            "formula": "score = sum(weight * factor), weights total 100",
            "factors": [
                {
                    "key": f.key,
                    "label": f.label,
                    "weight": f.weight,
                    "value": round(f.value, 2),
                    "points": round(f.points, 1),
                    "reason": f.reason,
                }
                for f in self.factors
            ],
        }


def merged_weights(custom: dict[str, Any] | None) -> dict[str, int]:
    weights = dict(DEFAULT_WEIGHTS)
    for key, value in (custom or {}).items():
        if key in weights and isinstance(value, int | float):
            weights[key] = int(value)
    return weights


def merged_rules(custom: dict[str, Any] | None) -> dict[str, Any]:
    rules = dict(DEFAULT_PRIORITY_RULES)
    for key, value in (custom or {}).items():
        if key in rules and isinstance(value, int | float):
            rules[key] = value
    return rules


def _confident(extraction: QualificationExtraction, field: str) -> bool:
    return float(getattr(extraction.field_confidence, field)) >= FIELD_CONFIDENCE_MIN


def _intent(x: QualificationExtraction) -> tuple[float, str]:
    if x.intent == "unknown" or not _confident(x, "intent"):
        return 0.0, "Intent not clear"
    return 1.0, f"Clear intent: {x.intent}"


def _budget(x: QualificationExtraction, rules: dict[str, Any]) -> tuple[float, str]:
    if x.budget_amount is None or not _confident(x, "budget"):
        return 0.0, "No budget given"
    low, high = float(rules["budget_min"]), float(rules["budget_max"])
    if low <= x.budget_amount <= high:
        return 1.0, "Budget within your range"
    return 0.4, "Budget given but outside your range"


def _timeline(x: QualificationExtraction) -> tuple[float, str]:
    months = x.timeline_months
    if months is None or not _confident(x, "timeline"):
        return 0.0, "Timeline unknown"
    for limit, value in ((1, 1.0), (3, 0.9), (6, 0.6), (12, 0.3)):
        if months <= limit:
            return value, f"Wants to act within {limit} month{'s' if limit > 1 else ''}"
    return 0.1, "Timeline more than a year away"


def _contact(has_email: bool, has_phone: bool) -> tuple[float, str]:
    if has_email and has_phone:
        return 1.0, "Email and phone present"
    if has_email or has_phone:
        return 0.5, "Only one way to contact"
    return 0.0, "No contact details"


def _clarity(x: QualificationExtraction) -> tuple[float, str]:
    has_type = bool(x.property_type) and _confident(x, "property_type")
    parts = [has_type, bool(x.size), bool(x.preferred_area)]
    count = sum(parts)
    value = {3: 1.0, 2: 0.4, 1: 0.2}.get(count, 0.0)
    named = [n for n, ok in zip(("type", "size", "area"), parts, strict=True) if ok]
    return value, ("Specified: " + ", ".join(named)) if named else "No specific requirements"


def priority_for(score: int, rules: dict[str, Any]) -> str:
    if score >= rules["high_min"]:
        return "high"
    if score >= rules["medium_min"]:
        return "medium"
    return "low"


def compute_score(
    extraction: QualificationExtraction,
    *,
    has_email: bool,
    has_phone: bool,
    weights: dict[str, Any] | None = None,
    rules: dict[str, Any] | None = None,
) -> ScoreResult:
    w = merged_weights(weights)
    r = merged_rules(rules)
    values = {
        "intent": _intent(extraction),
        "budget": _budget(extraction, r),
        "timeline": _timeline(extraction),
        "contact": _contact(has_email, has_phone),
        "clarity": _clarity(extraction),
    }
    factors = [
        FactorResult(
            key=key,
            label=FACTOR_LABELS[key],
            weight=w[key],
            value=values[key][0],
            points=w[key] * values[key][0],
            reason=values[key][1],
        )
        for key in FACTORS
    ]
    score = max(0, min(100, round(sum(f.points for f in factors))))
    return ScoreResult(score=score, priority=priority_for(score, r), factors=factors)
