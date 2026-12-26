"""Ask a provider for JSON that fits a Pydantic model, with one corrective retry.

Used by drafting, summaries and sentiment (qualification has its own copy of
this logic in qualification.extract, written first).
"""

from pydantic import BaseModel, ValidationError

from app.ai.client import AIInvalidOutputError, AIProvider, Message, ProviderResult
from app.ai.inbox_schemas import schema_for
from app.ai.prompts import Prompt, correction_message


def generate_validated[T: BaseModel](
    provider: AIProvider,
    model_cls: type[T],
    prompt: Prompt,
    *,
    model: str,
    timeout_s: float,
    temperature: float,
) -> tuple[T, ProviderResult]:
    schema = schema_for(model_cls)
    messages = [Message("system", prompt.system), Message("user", prompt.user)]

    def call(msgs: list[Message]) -> ProviderResult:
        return provider.generate_structured(
            msgs, schema, model=model, timeout_s=timeout_s, temperature=temperature
        )

    raw = ""
    try:
        result = call(messages)
        raw = result.raw_output
        return model_cls.model_validate(result.data), result
    except AIInvalidOutputError as exc:
        problem, raw = exc.message, exc.raw_output or ""
    except ValidationError as exc:
        problem = f"{exc.error_count()} field(s) invalid"

    retry = [
        *messages,
        Message("assistant", raw[:2000]),
        Message("user", correction_message(problem)),
    ]
    result = call(retry)
    try:
        return model_cls.model_validate(result.data), result
    except ValidationError as exc:
        raise AIInvalidOutputError(
            "The model's answer didn't match the expected format twice.",
            raw_output=result.raw_output,
        ) from exc
