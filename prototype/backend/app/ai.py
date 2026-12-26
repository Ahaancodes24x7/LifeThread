"""Phase 2 AI paths (optional, off unless an Anthropic credential is configured AND the user opts in per use).

Two jobs, both behind code-side checks so the model can propose but never decide:
  1. read_story():   story text -> ProposedCard list. Every card is re-checked by extract.verify_ai_cards:
                     its quote must be in the story and every amount must be one the user wrote.
  2. narrate():      rewrites story-scene wording. It may only reference facts as {f1}-style placeholders;
                     any digit outside a placeholder rejects the whole narration (templates are used instead).

Privacy: the text is sent to Anthropic (a processor) for that one request and LifeThread stores none of it.
Credentials: `ant auth login` on the server machine, or ANTHROPIC_API_KEY. Never sent to the browser.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Optional

log = logging.getLogger("lifethread.ai")

MODEL = os.environ.get("LIFETHREAD_LLM_MODEL", "claude-opus-5-5")
BETAS = ["server-side-fallback-2026-07-01"]

try:  # the SDK is optional: without it, the rule-based paths keep working
    import anthropic
except ImportError:  # pragma: no cover
    anthropic = None  # type: ignore

_client: Any = None


class AIUnavailable(Exception):
    """Raised with a short, user-safe reason; callers fall back to the deterministic path."""


def _has_credentials() -> bool:
    if os.environ.get("LIFETHREAD_LLM", "").lower() in ("0", "off", "false"):
        return False
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    # an `ant auth login` profile also works with the zero-arg client; opt in explicitly so we don't guess
    return os.environ.get("LIFETHREAD_LLM", "").lower() in ("1", "on", "true")


def available() -> bool:
    return anthropic is not None and (_client is not None or _has_credentials())


def set_client(client: Any) -> None:
    """Tests inject a fake client here."""
    global _client
    _client = client


def _get_client() -> Any:
    global _client
    if _client is None:
        if not available():
            raise AIUnavailable("AI reading isn't set up on this server.")
        _client = anthropic.Anthropic(timeout=45.0, max_retries=1)
    return _client


def _call(system: str, user: str, schema: dict, effort: str = "low") -> dict:
    client = _get_client()
    try:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=BETAS,
            fallbacks="default",
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            system=system,
            messages=[{"role": "user", "content": user}],
        )
    except AIUnavailable:
        raise
    except Exception as e:  # typed SDK errors, most specific first
        if anthropic is not None:
            if isinstance(e, anthropic.RateLimitError):
                raise AIUnavailable("The AI service is busy right now.") from e
            if isinstance(e, anthropic.AuthenticationError):
                log.error("Anthropic credential rejected")
                raise AIUnavailable("AI reading isn't set up correctly on this server.") from e
            if isinstance(e, anthropic.APIConnectionError):
                raise AIUnavailable("Couldn't reach the AI service.") from e
            if isinstance(e, anthropic.APIStatusError):
                log.warning("Anthropic API error %s", getattr(e, "status_code", "?"))
                raise AIUnavailable("The AI service returned an error.") from e
        log.exception("AI call failed")
        raise AIUnavailable("The AI service returned an error.") from e

    if resp.stop_reason == "refusal":
        raise AIUnavailable("The AI declined this text.")
    if resp.stop_reason == "max_tokens":
        raise AIUnavailable("The AI answer was cut short.")
    text = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), None)
    if not text:
        raise AIUnavailable("The AI returned nothing usable.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise AIUnavailable("The AI returned something we couldn't read.") from e
    if not isinstance(data, dict):
        raise AIUnavailable("The AI returned something we couldn't read.")
    return data


# ---------------------------------------------------------------- 1. story reading

_NUM_OR_NULL = {"type": ["number", "null"]}
_STR_OR_NULL = {"type": ["string", "null"]}

CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": [
                        "support", "commitment", "liability", "final", "dream",
                        "group_cover", "personal_cover", "savings", "credit_life"]},
                    "label": {"type": "string"},
                    "who": _STR_OR_NULL,
                    "amount": _NUM_OR_NULL,
                    "period": {"type": ["string", "null"], "enum": ["month", "year", None]},
                    "years": _NUM_OR_NULL,
                    "outstanding": _NUM_OR_NULL,
                    "co_borrower": _STR_OR_NULL,
                    "source_span": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["kind", "label", "who", "amount", "period", "years",
                             "outstanding", "co_borrower", "source_span", "confidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["cards"],
    "additionalProperties": False,
}

READ_SYSTEM = """You read short life stories written by young Indian earners, in English or Hinglish (Hindi in Latin script), \
and list the promises and protections they mention, for a life-insurance needs tool.

Card kinds:
- support: money the writer regularly gives someone (parents, sibling, partner). amount + period (month/year) + years if said.
- commitment: a future cost they have promised (a sibling's fees, a wedding). amount (+ period and years if recurring).
- liability: a loan. outstanding = balance still owed. co_borrower = who else is on the loan, if said.
- final: one-off costs at death (funeral, final expenses).
- dream: a goal with no money attached.
- group_cover: life cover from an employer. amount = sum assured.
- personal_cover: a life policy they bought. amount = sum assured.
- savings: savings or investments they would count. amount.
- credit_life: cover attached to a loan. amount = sum assured.

Rules that matter more than completeness:
- source_span must be copied exactly, character for character, from the story: the shortest phrase that supports the card.
- Use only amounts written in that source_span, converted to rupees (2 lakh = 200000, 15k = 15000, 1.2 crore = 12000000). \
If an amount isn't written, use null. Never estimate, never assume a typical figure.
- years: only if the story says how long (or a course length like "4 saal ki engineering"); otherwise null.
- label: 2 to 5 plain words, e.g. "Parents' monthly support".
- confidence: 0 to 1, how sure you are this card is what the writer meant.
- Ignore anything that is not about money people rely on or existing cover. Do not add health, salary, or advice."""


def read_story(story: str) -> list[dict]:
    """Return raw card dicts proposed by the model. Callers MUST pass them through verify_ai_cards."""
    data = _call(READ_SYSTEM, f"<story>\n{story}\n</story>", CARD_SCHEMA, effort="low")
    cards = data.get("cards")
    if not isinstance(cards, list):
        raise AIUnavailable("The AI returned something we couldn't read.")
    return [c for c in cards if isinstance(c, dict)]


# ---------------------------------------------------------------- 2. narration

PLACEHOLDER = re.compile(r"\{(f\d{1,2})\}")

NARRATE_SCHEMA = {
    "type": "object",
    "properties": {
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "text": {"type": "string"}},
                "required": ["id", "text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scenes"],
    "additionalProperties": False,
}

NARRATE_SYSTEM = """You polish the wording of short story cards in a life-insurance planning app for young Indians. \
Each card is one or two sentences. Make them warmer and more specific to the person named, in plain English.

Hard rules:
- Keep every {fN} placeholder exactly as written, and add none. Never write a number, amount, year or percentage yourself: \
numbers only ever appear through the placeholders.
- No fear, guilt, urgency or social pressure. Never say or imply the reader is failing someone. No death imagery.
- Never mention a product, insurer, plan or price. Never promise an outcome.
- Keep each card under 45 words. Return every card id you were given, once."""


def validate_narration(text: str, allowed: set[str]) -> Optional[str]:
    """Return a reason the narration is unsafe, or None if it may be shown."""
    used = set(PLACEHOLDER.findall(text))
    if not used <= allowed:
        return "unknown fact"
    if used != allowed:
        return "a fact was dropped"
    if re.search(r"\d", PLACEHOLDER.sub("", text)):
        return "a number outside a fact"
    if re.search(r"[₹$%]|\brs\.?\b|\blakh|\bcrore", PLACEHOLDER.sub("", text), re.I):
        return "an amount outside a fact"
    if len(text) > 400:
        return "too long"
    return None


def narrate(scenes: list[dict]) -> dict[str, str]:
    """scenes: [{id, text, facts:[ids]}]. Returns {scene_id: new_text} only for scenes that pass validation."""
    payload = json.dumps([{"id": s["id"], "text": s["text"]} for s in scenes], ensure_ascii=False)
    data = _call(NARRATE_SYSTEM, payload, NARRATE_SCHEMA, effort="low")
    by_id = {s["id"]: s for s in scenes}
    out: dict[str, str] = {}
    for item in data.get("scenes") or []:
        if not isinstance(item, dict):
            continue
        sid, text = item.get("id"), item.get("text")
        if sid not in by_id or not isinstance(text, str):
            continue
        if validate_narration(text, set(by_id[sid]["facts"])) is None:
            out[sid] = text.strip()
    return out
