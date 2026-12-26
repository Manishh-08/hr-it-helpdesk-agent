"""Pydantic schemas shared across the agent, guardrails, and FastAPI layer."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)


class AgentResponse(BaseModel):
    answer: str
    sources: list[str] = Field(default_factory=list)
    blocked: bool = False
    block_reason: str | None = None
    pii_redacted: bool = False
    redacted_types: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    ticket_id: str | None = None
    latency_ms: int = 0


class VoiceResponse(BaseModel):
    transcript: str
    agent_response: AgentResponse
    audio_base64: str


class GuardrailVerdict(BaseModel):
    is_prompt_injection: bool
    is_in_scope_hr_it: bool
    reason: str
