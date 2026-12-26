"""Phase 2 voice input: speech -> text, on this server, in memory only.

Engine: faster-whisper (open-source Whisper, runs locally on CPU). The audio never leaves the server and is never
written to disk: bytes are decoded from memory, transcribed, and dropped when the request ends.
Hinglish: Whisper is steered toward romanised Hinglish with an initial prompt, so "do lakh" stays "do lakh"
instead of switching to Devanagari, which the rule-based reader can parse.

Indian-language STT services (Sarvam AI, Bhashini) would plug in behind the same `transcribe()` signature;
they are not wired up because they would send audio to a third party and need their own consent text.
"""
from __future__ import annotations

import io
import logging
import os
import threading
from typing import Any

log = logging.getLogger("lifethread.stt")

MODEL_SIZE = os.environ.get("LIFETHREAD_STT_MODEL", "small")
MAX_SECONDS = 60
MAX_BYTES = 2 * 1024 * 1024
HINGLISH_PROMPT = ("Main apne parents ko har mahine 15 hazaar bhejti hoon. Bhai ki engineering ki fees 2 lakh saal. "
                   "Education loan 6 lakh baaki hai. Company ka group cover 10 lakh hai.")

try:
    from faster_whisper import WhisperModel  # type: ignore
except ImportError:  # pragma: no cover
    WhisperModel = None  # type: ignore

_model: Any = None
_lock = threading.Lock()
_override: Any = None  # tests inject a fake transcriber


class STTError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def engine() -> str | None:
    if _override is not None:
        return "test"
    if os.environ.get("LIFETHREAD_STT", "").lower() in ("0", "off", "false") or WhisperModel is None:
        return None
    return f"faster-whisper-{MODEL_SIZE} (on this server)"


def set_override(fn: Any) -> None:
    global _override
    _override = fn


def _get_model() -> Any:
    global _model
    if _model is None:
        _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    return _model


def transcribe(audio: bytes, lang: str = "hinglish") -> dict:
    if _override is not None:
        return _override(audio, lang)
    if engine() is None:
        raise STTError(503, "Voice input isn't set up on this server. You can type instead.")
    if not audio:
        raise STTError(400, "No audio received.")
    if len(audio) > MAX_BYTES:
        raise STTError(413, "That recording is too long. Keep it under a minute.")
    with _lock:  # one transcription at a time keeps CPU use predictable
        model = _get_model()
        try:
            kwargs: dict = {"beam_size": 1, "vad_filter": True}
            if lang == "hinglish":
                kwargs.update(language="en", initial_prompt=HINGLISH_PROMPT)
            elif lang == "hi":
                kwargs.update(language="hi")
            else:
                kwargs.update(language="en")
            segments, info = model.transcribe(io.BytesIO(audio), **kwargs)
            if info.duration and info.duration > MAX_SECONDS + 2:
                raise STTError(413, "That recording is too long. Keep it under a minute.")
            text = " ".join(s.text.strip() for s in segments).strip()
        except STTError:
            raise
        except Exception as e:
            log.warning("transcription failed: %s", type(e).__name__)
            raise STTError(422, "We couldn't read that recording. Try again, or type instead.") from e
        finally:
            audio = b""  # drop our reference promptly
    return {"text": text[:4000], "seconds": round(float(info.duration or 0), 1), "engine": engine()}
