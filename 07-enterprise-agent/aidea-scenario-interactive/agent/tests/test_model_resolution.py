"""Vertex model resolution: explicit MODEL is kept; unset MODEL walks Gemini ids this project can call."""
import asyncio
import os

import pytest
from google.genai.errors import ClientError

os.environ.setdefault("AIDEA_LLM_MODE", "mock")

from aidea_agent import llm  # noqa: E402
from aidea_agent.llm import LlmRequest  # noqa: E402
from google.genai import types  # noqa: E402


PUBLISHER_404 = (
    "Publisher model `projects/customer-project/locations/us-central1/publishers/google/models/"
    "listed-gemini` was not found or your project does not have access to it."
)


def _not_found(message: str = PUBLISHER_404, code: int = 404) -> ClientError:
    status = "NOT_FOUND" if code == 404 else "PERMISSION_DENIED"
    return ClientError(code, {"error": {"code": code, "status": status, "message": message}})


class _FakeDelegate:
    def __init__(self, model, location, script, calls, seen_lengths):
        self.model = model
        self.location = location
        self.script = script
        self.calls = calls
        self.seen_lengths = seen_lengths

    async def generate_content_async(self, llm_request, stream=False):
        self.calls.append((self.model, self.location))
        self.seen_lengths.append(len(llm_request.contents))
        llm_request.contents.append(types.Content(role="user", parts=[types.Part.from_text(text="mutated")]))
        action = self.script.get((self.model, self.location), self.script.get(self.model, "ok"))
        if isinstance(action, Exception):
            raise action
        if False:
            yield None
        yield action


@pytest.fixture(autouse=True)
def _clean_resolution(monkeypatch):
    llm.reset_model_resolution()
    monkeypatch.delenv("MODEL", raising=False)
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    yield
    llm.reset_model_resolution()


def test_unset_model_has_no_pinned_default(monkeypatch):
    monkeypatch.delenv("MODEL", raising=False)
    assert llm.explicit_model() is None
    assert llm.model_name() == "auto"
    assert "gemini-2.5-flash" not in llm.model_name()


def test_explicit_model_is_kept(monkeypatch):
    monkeypatch.setenv("MODEL", "customer-chosen-id")
    assert llm.explicit_model() == "customer-chosen-id"
    assert llm.model_name() == "customer-chosen-id"


def test_screenshot_404_is_publisher_unavailable():
    err = _not_found()
    assert "404" in str(err)
    assert llm._is_publisher_model_unavailable(err)


def test_other_api_errors_do_not_failover():
    bad_prompt = ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad prompt"}})
    denied = ClientError(
        403,
        {"error": {"code": 403, "status": "PERMISSION_DENIED", "message": "Permission 'aiplatform.endpoints.predict' denied"}},
    )
    assert not llm._is_publisher_model_unavailable(bad_prompt)
    assert not llm._is_publisher_model_unavailable(denied)


def test_listed_models_drop_non_gemini_and_order_flash_first():
    raw = [
        "publishers/google/models/gemini-2.5-pro",
        "publishers/google/models/gemini-2.5-flash-preview",
        "publishers/google/models/imagen-3.0-generate-002",
        "publishers/google/models/gemini-embedding-001",
        "publishers/google/models/gemini-2.0-flash",
        "publishers/google/models/text-bison",
    ]
    assert llm.usable_ids(raw) == [
        "gemini-2.0-flash",
        "gemini-2.5-flash-preview",
        "gemini-2.5-pro",
    ]


def test_discover_uses_only_listed_ids_and_retries_global(monkeypatch):
    def listed(location):
        if location == "us-central1":
            return ["publishers/google/models/gemini-2.0-flash", "publishers/google/models/imagen-3.0"]
        return None

    monkeypatch.setattr(llm, "_list_publisher_models", listed)
    assert llm.discover_pairs("us-central1") == [
        ("gemini-2.0-flash", "us-central1"),
        ("gemini-2.0-flash", "global"),
    ]


def test_discover_merges_ids_from_both_locations(monkeypatch):
    def listed(location):
        if location == "global":
            return ["publishers/google/models/gemini-2.5-pro"]
        return ["publishers/google/models/gemini-2.0-flash"]

    monkeypatch.setattr(llm, "_list_publisher_models", listed)
    assert llm.discover_pairs("us-central1") == [
        ("gemini-2.0-flash", "us-central1"),
        ("gemini-2.0-flash", "global"),
        ("gemini-2.5-pro", "us-central1"),
        ("gemini-2.5-pro", "global"),
    ]


def test_discover_stops_when_list_cannot_be_read(monkeypatch):
    monkeypatch.setattr(llm, "_list_publisher_models", lambda location: None)
    assert llm.discover_pairs("us-central1") == []


def test_discover_stops_when_list_has_no_gemini(monkeypatch):
    monkeypatch.setattr(
        llm,
        "_list_publisher_models",
        lambda location: ["publishers/google/models/imagen-3.0-generate-002"],
    )
    assert llm.discover_pairs("us-central1") == []


def test_discover_empty_catalog_does_not_invent_ids(monkeypatch):
    monkeypatch.setattr(llm, "_list_publisher_models", lambda location: [])
    assert llm.discover_pairs("us-central1") == []


def test_explicit_pairs_stay_on_one_id():
    assert llm.explicit_location_pairs("customer-chosen-id", "us-central1") == [
        ("customer-chosen-id", "us-central1"),
        ("customer-chosen-id", "global"),
    ]
    assert llm.explicit_location_pairs("customer-chosen-id", "global") == [
        ("customer-chosen-id", "global"),
    ]


def _install_delegate(monkeypatch, script):
    calls = []
    seen_lengths = []

    def build(model_id, location):
        return _FakeDelegate(model_id, location, script, calls, seen_lengths)

    monkeypatch.setattr(llm, "_build_delegate", build)
    return calls, seen_lengths


def _request():
    return LlmRequest(contents=[types.Content(role="user", parts=[types.Part.from_text(text="hi")])])


def test_unset_model_skips_publisher_404_then_keeps_the_one_that_answers(monkeypatch):
    monkeypatch.setattr(
        llm,
        "discover_pairs",
        lambda region: [
            ("gemini-2.5-flash", "us-central1"),
            ("gemini-2.5-flash", "global"),
            ("gemini-2.0-flash", "us-central1"),
        ],
    )
    calls, seen = _install_delegate(
        monkeypatch,
        {
            ("gemini-2.5-flash", "us-central1"): _not_found(),
            ("gemini-2.5-flash", "global"): _not_found("Publisher model gemini-2.5-flash was not found"),
            ("gemini-2.0-flash", "us-central1"): "ok",
        },
    )
    model = llm.ProjectGemini()

    async def once():
        out = []
        async for item in model.generate_content_async(_request()):
            out.append(item)
        return out

    assert asyncio.run(once()) == ["ok"]
    assert calls == [
        ("gemini-2.5-flash", "us-central1"),
        ("gemini-2.5-flash", "global"),
        ("gemini-2.0-flash", "us-central1"),
    ]
    assert seen == [1, 1, 1]
    assert llm.model_name() == "gemini-2.0-flash"

    calls.clear()
    assert asyncio.run(once()) == ["ok"]
    assert calls == [("gemini-2.0-flash", "us-central1")]


def test_explicit_model_does_not_switch_ids_and_retries_global(monkeypatch):
    monkeypatch.setenv("MODEL", "gemini-2.5-flash")
    listed = []
    monkeypatch.setattr(llm, "_list_publisher_models", lambda location: listed.append(location))
    calls, _seen = _install_delegate(
        monkeypatch,
        {
            ("gemini-2.5-flash", "us-central1"): _not_found(),
            ("gemini-2.5-flash", "global"): "ok",
        },
    )
    model = llm.ProjectGemini(model="gemini-2.5-flash")

    async def once():
        out = []
        async for item in model.generate_content_async(_request()):
            out.append(item)
        return out

    assert asyncio.run(once()) == ["ok"]
    assert calls == [("gemini-2.5-flash", "us-central1"), ("gemini-2.5-flash", "global")]
    assert listed == []
    assert llm.model_name() == "gemini-2.5-flash"


def test_non_publisher_error_stops_the_walk(monkeypatch):
    monkeypatch.setattr(
        llm,
        "discover_pairs",
        lambda region: [("gemini-2.0-flash", "us-central1"), ("gemini-2.0-flash", "global")],
    )
    calls, _seen = _install_delegate(
        monkeypatch,
        {
            ("gemini-2.0-flash", "us-central1"): ClientError(
                400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad prompt"}}
            )
        },
    )
    model = llm.ProjectGemini()

    async def once():
        async for _item in model.generate_content_async(_request()):
            pass

    with pytest.raises(ClientError):
        asyncio.run(once())
    assert calls == [("gemini-2.0-flash", "us-central1")]


def test_all_publisher_404s_say_this_project_has_no_gemini(monkeypatch):
    monkeypatch.setattr(
        llm,
        "discover_pairs",
        lambda region: [("gemini-2.5-flash", "us-central1"), ("gemini-2.0-flash", "global")],
    )
    calls, _seen = _install_delegate(monkeypatch, {})
    # default script value is "ok"; force every call to 404
    calls_box = calls

    def build(model_id, location):
        return _FakeDelegate(
            model_id,
            location,
            {(model_id, location): _not_found(f"Publisher model {model_id} was not found or your project does not have access to it.")},
            calls_box,
            [],
        )

    monkeypatch.setattr(llm, "_build_delegate", build)
    model = llm.ProjectGemini()

    async def once():
        async for _item in model.generate_content_async(_request()):
            pass

    with pytest.raises(llm.GeminiAccessError) as caught:
        asyncio.run(once())
    assert "当前这个 GCP 项目调用不到可用的 Gemini 模型" in caught.value.user_message
    assert calls == [("gemini-2.5-flash", "us-central1"), ("gemini-2.0-flash", "global")]

    calls.clear()
    with pytest.raises(llm.GeminiAccessError):
        asyncio.run(once())
    assert calls == []


def test_explicit_model_404_does_not_claim_another_model(monkeypatch):
    monkeypatch.setenv("MODEL", "gemini-2.5-flash")
    monkeypatch.setattr(llm, "_list_publisher_models", lambda location: ["publishers/google/models/gemini-2.0-flash"])

    def build(model_id, location):
        return _FakeDelegate(
            model_id,
            location,
            {(model_id, location): _not_found()},
            calls,
            [],
        )

    calls = []
    monkeypatch.setattr(llm, "_build_delegate", build)
    model = llm.ProjectGemini(model="gemini-2.5-flash")

    async def once():
        async for _item in model.generate_content_async(_request()):
            pass

    with pytest.raises(llm.GeminiAccessError) as caught:
        asyncio.run(once())
    assert "gemini-2.5-flash" in caught.value.user_message
    assert "仍使用这个指定型号" in caught.value.user_message
    assert calls == [("gemini-2.5-flash", "us-central1"), ("gemini-2.5-flash", "global")]


def test_vertex_make_model_is_not_a_hardcoded_id(monkeypatch):
    monkeypatch.delenv("MODEL", raising=False)
    monkeypatch.setattr(llm, "llm_mode", lambda: "vertex")
    made = llm.make_model(lambda _prompt: ("", None))
    assert isinstance(made, llm.ProjectGemini)
    assert made.model == "auto"


def test_unreadable_list_does_not_probe_model_names(monkeypatch):
    monkeypatch.setattr(llm, "_list_publisher_models", lambda location: None)
    calls, _seen = _install_delegate(
        monkeypatch,
        {
            ("gemini-2.5-flash", "us-central1"): "ok",
            ("gemini-flash-latest", "global"): "ok",
        },
    )
    model = llm.ProjectGemini()

    async def once():
        async for _item in model.generate_content_async(_request()):
            pass

    with pytest.raises(llm.GeminiAccessError) as caught:
        asyncio.run(once())
    assert "当前这个 GCP 项目调用不到可用的 Gemini 模型" in caught.value.user_message
    assert "开通 Vertex 上的 Gemini" in caught.value.user_message
    assert calls == []


def test_source_has_no_hardcoded_model_fallback():
    src = open(os.path.join(os.path.dirname(__file__), "..", "aidea_agent", "llm.py"), encoding="utf-8").read()
    assert "_LIST_FAILURE_CANDIDATES" not in src
    for pinned in ("gemini-flash-latest", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.", "gemini-4"):
        assert pinned not in src


def test_empty_catalog_does_not_call_a_model(monkeypatch):
    monkeypatch.setattr(llm, "discover_pairs", lambda region: [])
    calls, _seen = _install_delegate(monkeypatch, {})
    model = llm.ProjectGemini()

    async def once():
        async for _item in model.generate_content_async(_request()):
            pass

    with pytest.raises(llm.GeminiAccessError) as caught:
        asyncio.run(once())
    assert "当前这个 GCP 项目调用不到可用的 Gemini 模型" in caught.value.user_message
    assert calls == []


def test_customer_install_docs_do_not_require_one_model_id():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
    paths = [
        "07-enterprise-agent/aidea-scenario-interactive/deploy/README.md",
        "07-enterprise-agent/install-prompt.md",
        "prompts/ANTIGRAVITY-PROMPTS.md",
        "07-enterprise-agent/aidea-scenario-interactive/agent/.env.example",
    ]
    for rel in paths:
        text = open(os.path.join(root, rel), encoding="utf-8").read()
        assert "gemini-2.5-flash" not in text, rel
        assert "gemini-3." not in text, rel
        assert "gemini-4" not in text, rel


def test_vertex_make_model_keeps_explicit_id(monkeypatch):
    monkeypatch.setenv("MODEL", "customer-chosen-id")
    monkeypatch.setattr(llm, "llm_mode", lambda: "vertex")
    made = llm.make_model(lambda _prompt: ("", None))
    assert isinstance(made, llm.ProjectGemini)
    assert made.model == "customer-chosen-id"
