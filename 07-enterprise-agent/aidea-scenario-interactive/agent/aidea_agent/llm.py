"""Model access through ADK (LlmAgent + Runner).

Modes (env AIDEA_LLM_MODE):
- "vertex": real Vertex AI Gemini via ADK. Requires GOOGLE_GENAI_USE_VERTEXAI=TRUE, GOOGLE_CLOUD_PROJECT,
  GOOGLE_CLOUD_LOCATION and MODEL (e.g. a Gemini Flash model available in that region).
- "mock": ADK agents/runners/sessions are real, but the model is replaced by OfflineMockLlm, a BaseLlm subclass
  that returns canned responses. **No network, no Google Search, no billing.** Used for local tests only.
Default: "vertex" when GOOGLE_GENAI_USE_VERTEXAI=TRUE and GOOGLE_CLOUD_PROJECT are set, otherwise "mock".
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import uuid
from collections.abc import AsyncGenerator, Callable
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

log = logging.getLogger(__name__)
APP = "aidea_scenario_agent"


def llm_mode() -> str:
    m = os.getenv("AIDEA_LLM_MODE")
    if m in ("vertex", "mock"):
        return m
    if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").upper() == "TRUE" and os.getenv("GOOGLE_CLOUD_PROJECT"):
        return "vertex"
    return "mock"


def model_name() -> str:
    return os.getenv("MODEL", "gemini-2.5-flash")


CustomResponder = Callable[[str, str, LlmRequest], tuple[str, Any] | None]
_CUSTOM_RESPONDER: CustomResponder | None = None


def set_mock_responder(fn: CustomResponder | None) -> None:
    """Install or clear a replaceable test/fake LLM responder `(agent_name, prompt, llm_request) -> (text, grounding)`."""
    global _CUSTOM_RESPONDER
    _CUSTOM_RESPONDER = fn


def get_mock_responder() -> CustomResponder | None:
    return _CUSTOM_RESPONDER


@contextlib.contextmanager
def use_mock_responder(fn: CustomResponder):
    """Context manager to inject a recording/fake LLM in unit tests without live Vertex calls."""
    prev = _CUSTOM_RESPONDER
    set_mock_responder(fn)
    try:
        yield
    finally:
        set_mock_responder(prev)


class OfflineMockLlm(BaseLlm):
    """Offline stand-in for Gemini (local tests only). `responder(prompt_text) -> (text, grounding_or_None)`."""

    responder: Callable[[str], tuple[str, Any]]
    agent_name: str = "default"

    @property
    def capabilities(self):  # declare explicitly (no name-based fallback)
        from google.adk.models.base_llm import LlmCapabilities
        return LlmCapabilities(output_schema_and_tools=True)

    async def generate_content_async(self, llm_request: LlmRequest, stream: bool = False) -> AsyncGenerator[LlmResponse, None]:
        prompt = ""
        for c in llm_request.contents or []:
            for p in c.parts or []:
                if p.text:
                    prompt += p.text
        override = _CUSTOM_RESPONDER(self.agent_name, prompt, llm_request) if _CUSTOM_RESPONDER is not None else None
        if override is not None:
            text, grounding = override
        else:
            text, grounding = self.responder(prompt)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part.from_text(text=text)]),
                          grounding_metadata=grounding, turn_complete=True)


def thinking_budget(kind: str) -> int:
    """Gemini 2.5 Flash thinking budget per call kind (env override). 0 = no thinking → much lower latency."""
    return int(os.getenv(f"AIDEA_THINKING_{kind.upper()}", os.getenv("AIDEA_THINKING_BUDGET", "0")))


def make_model(responder: Callable[[str], tuple[str, Any]] | None, agent_name: str = "default"):
    if _CUSTOM_RESPONDER is not None:
        return OfflineMockLlm(
            model="gemini-offline-mock",
            responder=responder or (lambda _: ("", None)),
            agent_name=agent_name,
        )
    if llm_mode() == "vertex":
        return model_name()  # ADK resolves "gemini-*" to the Gemini class; Vertex via env vars
    assert responder is not None, "mock mode needs a responder"
    return OfflineMockLlm(model="gemini-offline-mock", responder=responder, agent_name=agent_name)


async def run_once(agent: LlmAgent, prompt: str, user_id: str = "aidea") -> tuple[str, list[Any]]:
    """Run an agent for one turn in a throwaway session. Returns (final_text, grounding_metadata_list)."""
    runner = Runner(app_name=APP, agent=agent, session_service=InMemorySessionService())
    session = await runner.session_service.create_session(app_name=APP, user_id=user_id, session_id=uuid.uuid4().hex)
    texts, grounding = [], []
    async for ev in runner.run_async(user_id=user_id, session_id=session.id,
                                     new_message=types.Content(role="user", parts=[types.Part.from_text(text=prompt)])):
        if getattr(ev, "grounding_metadata", None):
            grounding.append(ev.grounding_metadata)
        if ev.content and ev.content.parts:
            for p in ev.content.parts:
                if p.text and not getattr(p, "thought", False):
                    texts.append(p.text)
    return "".join(texts), grounding


def parse_json_loose(text: str) -> Any:
    """Parse a JSON object from model text (tolerates ```json fences and leading prose)."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("\n") + 1:] if "\n" in t else t
    start = min([i for i in (t.find("{"), t.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError("no JSON in model output")
    dec = json.JSONDecoder()
    obj, _ = dec.raw_decode(t[start:])
    return obj
