"""HTTP-based STT (Whisper) and TTS audio pipeline.

No LiveKit/WebRTC/Pipecat — push-to-talk audio uploads go directly through
OpenAI-compatible /audio/transcriptions and /audio/speech endpoints.
"""

from __future__ import annotations

import logging
import re

import httpx

from src.config import get_settings

logger = logging.getLogger(__name__)

_EXTENSION_MIME = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".flac": "audio/flac",
}


def _guess_mime(filename: str) -> str:
    lower = (filename or "").lower()
    for ext, mime in _EXTENSION_MIME.items():
        if lower.endswith(ext):
            return mime
    return "audio/webm"


def _base_url() -> str:
    settings = get_settings()
    return (settings.effective_base_url or "https://api.openai.com/v1").rstrip("/")


def clean_text_for_speech(text: str) -> str:
    """Strip markdown formatting and noisy citation punctuation for natural TTS output."""
    cleaned = text or ""
    # Replace markdown links [label](url) -> label
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)
    # Remove file citation brackets like [leave_policy.md § Annual Leave Carryover]
    cleaned = re.sub(r"\[[a-zA-Z0-9_\-]+\.md\s*§\s*([^\]]+)\]", r"from \1", cleaned)
    # Keep redaction tags readable without harsh bracket punctuation
    cleaned = re.sub(r"\[REDACTED_([A-Z_]+)\]", lambda m: f"redacted {m.group(1).lower().replace('_', ' ')}", cleaned)
    # Strip markdown symbols
    cleaned = re.sub(r"[*_`#>]+", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*[-•]\s+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > 3500:
        cleaned = cleaned[:3500].rsplit(" ", 1)[0] + "."
    return cleaned


async def transcribe_audio(audio_bytes: bytes, filename: str = "recording.webm") -> str:
    """Transcribe uploaded audio bytes to text using Whisper STT."""
    if not audio_bytes:
        raise ValueError("Uploaded audio file is empty.")

    settings = get_settings()
    url = f"{_base_url()}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    mime_type = _guess_mime(filename)

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            url,
            headers=headers,
            data={"model": settings.stt_model},
            files={"file": (filename or "recording.webm", audio_bytes, mime_type)},
        )
        if response.status_code >= 400:
            logger.error("STT error %d: %s", response.status_code, response.text[:300])
            raise RuntimeError(f"Speech-to-text failed (HTTP {response.status_code}).")
        payload = response.json()
    return str(payload.get("text", "")).strip()


async def synthesize_speech(text: str) -> bytes:
    """Synthesize MP3 speech bytes from already-sanitized response text."""
    spoken_text = clean_text_for_speech(text)
    if not spoken_text:
        return b""

    settings = get_settings()
    url = f"{_base_url()}/audio/speech"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": settings.tts_model,
        "input": spoken_text,
        "voice": settings.tts_voice,
        "response_format": "mp3",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, headers=headers, json=body)
        if response.status_code >= 400:
            logger.error("TTS error %d: %s", response.status_code, response.text[:300])
            raise RuntimeError(f"Text-to-speech failed (HTTP {response.status_code}).")
        return response.content
