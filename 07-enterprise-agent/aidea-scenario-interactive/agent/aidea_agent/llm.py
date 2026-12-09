"""Model access through ADK (LlmAgent + Runner).

Modes (env AIDEA_LLM_MODE):
- "vertex": real Vertex AI Gemini via ADK. Requires GOOGLE_GENAI_USE_VERTEXAI=TRUE,
  GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION. MODEL is optional. When MODEL is set, that id is
  used. When it is unset, the service asks this project which Gemini publisher models it can see
  and calls one that answers. A publisher-model 404 / not-found / no-access tries another Gemini
  in this same project before the user sees an error.
- "mock": ADK agents/runners/sessions are real, but the model is replaced by OfflineMockLlm, a BaseLlm subclass
  that returns canned responses. **No network, no Google Search, no billing.** Used for local tests only.
Default: "vertex" when GOOGLE_GENAI_USE_VERTEXAI=TRUE and GOOGLE_CLOUD_PROJECT are set, otherwise "mock".
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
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

# Tried only when a location's publisher-model list cannot be read. The first id that answers is
# kept for this process. None of these is a required default, and a 404 does not grant access.
_LIST_FAILURE_CANDIDATES = (
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
)
_GEMINI_SKIP = re.compile(r"(embed|imagen|veo|tts|audio|live|aqa|image|robot)", re.IGNORECASE)

_NO_ACCESS = (
    "当前这个 GCP 项目调用不到可用的 Gemini 模型，这一步停在这里。"
    "需要在本项目开通 Vertex 上的 Gemini。"
)

_chosen: tuple[str, str] | None = None
_catalog: list[tuple[str, str]] | None = None
_catalog_region: str | None = None
_blocked_key: str | None = None
_blocked_message: str | None = None
_resolve_lock: asyncio.Lock | None = None


class GeminiAccessError(RuntimeError):
    """This GCP project cannot call a Gemini publisher model. Fallback does not create access."""

    code = "gemini_access"

    def __init__(self, user_message: str | None = None):
        self.user_message = user_message or _NO_ACCESS
        super().__init__(self.user_message)


def llm_mode() -> str:
    m = os.getenv("AIDEA_LLM_MODE")
    if m in ("vertex", "mock"):
        return m
    if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").upper() == "TRUE" and os.getenv("GOOGLE_CLOUD_PROJECT"):
        return "vertex"
    return "mock"


def explicit_model() -> str | None:
    """The deployer-chosen model id, or None when MODEL is unset or blank."""
    value = os.getenv("MODEL", "").strip()
    return value or None


def configured_location() -> str:
    return os.getenv("GOOGLE_CLOUD_LOCATION", "").strip() or "us-central1"


def model_name() -> str:
    """Id the process is using. Unset MODEL stays unresolved until a call succeeds."""
    pinned = explicit_model()
    if pinned:
        return pinned
    if _chosen:
        return _chosen[0]
    return "auto"


def reset_model_resolution() -> None:
    """Clear the process cache. Tests use this so one case does not leak into the next."""
    global _chosen, _catalog, _catalog_region, _blocked_key, _blocked_message
    _chosen = None
    _catalog = None
    _catalog_region = None
    _blocked_key = None
    _blocked_message = None


def _policy_key() -> str:
    return explicit_model() or "*"


def _lock() -> asyncio.Lock:
    global _resolve_lock
    if _resolve_lock is None:
        _resolve_lock = asyncio.Lock()
    return _resolve_lock


def _short_id(name: str) -> str:
    text = (name or "").strip()
    if "/" in text:
        text = text.rstrip("/").split("/")[-1]
    return text


def _usable_gemini(model_id: str) -> bool:
    mid = model_id.lower()
    return "gemini" in mid and _GEMINI_SKIP.search(mid) is None


def _rank(model_id: str) -> tuple:
    mid = model_id.lower()
    if "flash" in mid and "lite" not in mid:
        tier = 0
    elif "flash" in mid:
        tier = 1
    elif "pro" in mid:
        tier = 2
    else:
        tier = 3
    preview = 1 if ("preview" in mid or "-exp" in mid) else 0
    return (tier, preview, mid)


def usable_ids(raw_names: list[str]) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for raw in raw_names:
        mid = _short_id(raw)
        if not mid or mid in seen or not _usable_gemini(mid):
            continue
        seen.add(mid)
        found.append(mid)
    found.sort(key=_rank)
    return found


def explicit_location_pairs(model_id: str, region: str) -> list[tuple[str, str]]:
    """Same id at the configured location, then global when that location is different."""
    locs: list[str] = []
    for loc in (region, "global"):
        if loc and loc not in locs:
            locs.append(loc)
    return [(model_id, loc) for loc in locs]


def _list_publisher_models(location: str) -> list[str] | None:
    """Publisher model names at one Vertex location. None means the list call failed."""
    project = os.getenv("GOOGLE_CLOUD_PROJECT", "").strip()
    if not project:
        log.warning("AIDEA_MODEL_LIST_FAIL location=%s reason=no_project", location)
        return None
    try:
        from google import genai

        client = genai.Client(vertexai=True, project=project, location=location)
        names: list[str] = []
        for model in client.models.list(config={"query_base": True, "page_size": 100}):
            name = getattr(model, "name", "") or ""
            if name:
                names.append(name)
            if len(names) >= 200:
                break
        return names
    except Exception:
        log.warning("AIDEA_MODEL_LIST_FAIL location=%s", location, exc_info=True)
        return None


def discover_pairs(region: str) -> list[tuple[str, str]]:
    """Gemini ids this project listed, plus a short probe only where listing failed.

    Successful empty catalogs do not get probe ids. A failed list does not invent access;
    generate still has to answer before an id is kept.
    """
    locations = [region] if region == "global" else [region, "global"]
    listed: dict[str, list[str] | None] = {loc: _list_publisher_models(loc) for loc in locations}
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(model_id: str, loc: str) -> None:
        pair = (model_id, loc)
        if pair not in seen:
            seen.add(pair)
            pairs.append(pair)

    for loc in locations:
        raw = listed[loc]
        if raw is None:
            continue
        for mid in usable_ids(raw):
            add(mid, loc)
    for mid in _LIST_FAILURE_CANDIDATES:
        for loc in locations:
            if listed[loc] is None:
                add(mid, loc)
    return pairs


def _is_publisher_model_unavailable(exc: BaseException) -> bool:
    """True for the publisher-model 404 / not-found / no-access seen on Vertex."""
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    message = str(getattr(exc, "message", "") or "")
    blob = f"{exc} {message}".lower()
    publisherish = (
        "publisher model" in blob
        or "publishers/google/models" in blob
        or "was not found or your project does not have access" in blob
    )
    not_found = code == 404 or status == "NOT_FOUND" or "not_found" in blob
    no_access = "does not have access" in blob or "no access" in blob or "not found" in blob
    if publisherish and (not_found or no_access or code in (403, 404)):
        return True
    return bool(not_found and "model" in blob and no_access)


def _access_error(pinned: str | None, region: str) -> GeminiAccessError:
    if pinned:
        where = region if region == "global" else f"{region} 与 global"
        return GeminiAccessError(
            f"当前项目在 {where} 端点都调用不到已指定的型号 {pinned}。"
            "服务仍使用这个指定型号。需要在本项目开通该型号，或去掉环境变量 MODEL 后重新部署，"
            "让服务在本项目能调用的 Gemini 里选择。"
        )
    return GeminiAccessError(_NO_ACCESS)


def _remember(model_id: str, location: str) -> None:
    global _chosen, _blocked_key, _blocked_message
    _blocked_key = None
    _blocked_message = None
    if _chosen == (model_id, location):
        return
    _chosen = (model_id, location)
    log.info("AIDEA_MODEL_USE model=%s location=%s", model_id, location)


def _forget(model_id: str, location: str) -> None:
    global _chosen
    if _chosen == (model_id, location):
        _chosen = None


def _block(message: str) -> None:
    global _blocked_key, _blocked_message
    _blocked_key = _policy_key()
    _blocked_message = message


def _prefer(pairs: list[tuple[str, str]], pinned: str | None) -> list[tuple[str, str]]:
    chosen = _chosen
    if chosen is None:
        return pairs
    if pinned and chosen[0] != pinned:
        return pairs
    if not pinned and chosen not in pairs:
        return [chosen] + pairs
    if chosen in pairs:
        return [chosen] + [pair for pair in pairs if pair != chosen]
    return pairs


def _build_delegate(model_id: str, location: str) -> BaseLlm:
    from google.adk.models.google_llm import Gemini

    project = os.getenv("GOOGLE_CLOUD_PROJECT") or None
    return Gemini(
        model=model_id,
        client_kwargs={"vertexai": True, "project": project, "location": location},
    )


def _snapshot(req: LlmRequest):
    return (
        req.model,
        [item.model_copy(deep=True) for item in req.contents],
        req.config.model_copy(deep=True) if req.config is not None else None,
    )


def _restore(req: LlmRequest, snap) -> None:
    model, contents, config = snap
    req.model = model
    req.contents = [item.model_copy(deep=True) for item in contents]
    req.config = config.model_copy(deep=True) if config is not None else None


async def _candidate_pairs(region: str) -> list[tuple[str, str]]:
    global _catalog, _catalog_region
    pinned = explicit_model()
    if pinned:
        return explicit_location_pairs(pinned, region)
    if _catalog is not None and _catalog_region == region:
        return list(_catalog)
    async with _lock():
        if _catalog is not None and _catalog_region == region:
            return list(_catalog)
        pairs = await asyncio.to_thread(discover_pairs, region)
        _catalog = pairs
        _catalog_region = region
        return list(pairs)


class ProjectGemini(BaseLlm):
    """Vertex Gemini for this project. Unset MODEL is resolved from what the project can call."""

    model: str = "auto"

    @property
    def capabilities(self):
        from google.adk.models.base_llm import LlmCapabilities

        return LlmCapabilities(output_schema_and_tools=True)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        pinned = explicit_model()
        region = configured_location()
        if _blocked_key == _policy_key() and _blocked_message:
            raise GeminiAccessError(_blocked_message)
        pairs = _prefer(await _candidate_pairs(region), pinned)
        if not pairs:
            err = _access_error(pinned, region)
            _block(err.user_message)
            log.warning("AIDEA_MODEL_NONE %s", err.user_message)
            raise err
        original = _snapshot(llm_request)
        last: BaseException | None = None
        for index, (model_id, location) in enumerate(pairs):
            if index:
                _restore(llm_request, original)
            llm_request.model = model_id
            delegate = _build_delegate(model_id, location)
            yielded = False
            try:
                async for item in delegate.generate_content_async(llm_request, stream):
                    if not yielded:
                        _remember(model_id, location)
                        self.model = model_id
                        yielded = True
                    yield item
                if not yielded:
                    _remember(model_id, location)
                    self.model = model_id
                return
            except Exception as exc:
                if yielded or not _is_publisher_model_unavailable(exc):
                    raise
                _forget(model_id, location)
                last = exc
                log.warning("AIDEA_MODEL_SKIP model=%s location=%s err=%s", model_id, location, exc)
        err = _access_error(pinned, region)
        _block(err.user_message)
        log.warning("AIDEA_MODEL_NONE %s", err.user_message)
        raise err from last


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
    """Gemini thinking budget per call kind (env override). 0 = no thinking → much lower latency."""
    return int(os.getenv(f"AIDEA_THINKING_{kind.upper()}", os.getenv("AIDEA_THINKING_BUDGET", "0")))


def make_model(responder: Callable[[str], tuple[str, Any]] | None, agent_name: str = "default"):
    if _CUSTOM_RESPONDER is not None:
        return OfflineMockLlm(
            model="gemini-offline-mock",
            responder=responder or (lambda _: ("", None)),
            agent_name=agent_name,
        )
    if llm_mode() == "vertex":
        pinned = explicit_model()
        return ProjectGemini(model=pinned or "auto")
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
