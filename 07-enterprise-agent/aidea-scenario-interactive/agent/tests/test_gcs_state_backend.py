"""Offline unit tests for optional `GcsStateBackend` using an in-memory `FakeGcsClient`.

Covers (zero live GCP/GCS calls):
1. Default environment (`AIDEA_STATE_BACKEND` unset, even with `AIDEA_GCS_BUCKET` set) selects `MemoryStateBackend`,
   never `GcsStateBackend`; `AIDEA_STATE_BACKEND=gcs` opts in cleanly.
2. Create / get roundtrip + restart recovery across independent `GcsStateBackend` instances sharing the same fake store.
3. App-enforced session TTL (`7200`s) and plan TTL (`3600`s) without relying on bucket 1-day physical lifecycle delete.
4. Context isolation (`ctx_A` vs `ctx_B`), unguessable SHA-256 object keys under `aidea-state/v1/`, and path-traversal rejection.
5. Generation-precondition CAS (`if_generation_match=0` on create, live generation on update), HTTP 412 conflict bounded
   read-merge-write retry success, and `StateConflictError` when retries are exhausted.
6. Hard 1 MiB (`1048576` bytes) payload cap rejected before upload.
7. Prefix isolation from `aidea/YYYYMMDD/<uuid>/...` PPT delivery keys, rejection of colliding prefixes (`aidea/`,
   `aidea/20261119/`), zero calls to `generate_signed_url` or `make_public`, and no session bodies/URLs leaked in logs.
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Callable

import pytest

from aidea_agent import state


class FakeNotFound(Exception):
    code = 404


class FakePreconditionFailed(Exception):
    code = 412


class _StoredObject:
    def __init__(self, data: bytes, content_type: str, generation: int) -> None:
        self.data = data
        self.content_type = content_type
        self.generation = generation


class FakeBlob:
    def __init__(self, store: "FakeBucketStore", name: str) -> None:
        self._store = store
        self.name = name
        cur = store.objects.get(name)
        self.generation: int = cur.generation if cur else 0

    def download_as_bytes(self) -> bytes:
        cur = self._store.objects.get(self.name)
        if cur is None:
            raise FakeNotFound(f"No such object: {self.name}")
        self.generation = cur.generation
        self._store.read_ops.append((self.name, cur.generation))
        return cur.data

    def upload_from_string(
        self,
        data: bytes | str,
        content_type: str = "application/octet-stream",
        if_generation_match: int | None = None,
    ) -> None:
        raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        if self._store.before_upload_hook is not None:
            self._store.before_upload_hook(self.name, if_generation_match)
        cur = self._store.objects.get(self.name)
        live_gen = cur.generation if cur is not None else 0
        if if_generation_match is not None and if_generation_match != live_gen:
            self._store.cas_412_count += 1
            raise FakePreconditionFailed("Precondition Failed (412)")
        self._store.next_generation += 1
        new_gen = self._store.next_generation
        self._store.objects[self.name] = _StoredObject(raw, content_type, new_gen)
        self.generation = new_gen
        self._store.write_ops.append((self.name, if_generation_match, new_gen, len(raw)))

    def delete(self) -> None:
        if self.name not in self._store.objects:
            raise FakeNotFound(f"No such object: {self.name}")
        del self._store.objects[self.name]
        self._store.delete_ops.append(self.name)

    def generate_signed_url(self, *args: Any, **kwargs: Any) -> str:
        self._store.signed_url_calls += 1
        raise AssertionError("State objects must never call generate_signed_url")

    def make_public(self, *args: Any, **kwargs: Any) -> None:
        self._store.make_public_calls += 1
        raise AssertionError("State objects must never call make_public")


class FakeBucketStore:
    def __init__(self, bucket_name: str) -> None:
        self.bucket_name = bucket_name
        self.objects: dict[str, _StoredObject] = {}
        self.next_generation = 1000
        self.read_ops: list[tuple[str, int]] = []
        self.write_ops: list[tuple[str, int | None, int, int]] = []
        self.delete_ops: list[str] = []
        self.signed_url_calls = 0
        self.make_public_calls = 0
        self.before_upload_hook: Callable[[str, int | None], None] | None = None
        self.cas_412_count = 0

    def blob(self, name: str) -> FakeBlob:
        return FakeBlob(self, name)

    def list_blobs(self, prefix: str = "") -> list[FakeBlob]:
        return [FakeBlob(self, k) for k in sorted(self.objects) if k.startswith(prefix)]


class FakeGcsClient:
    def __init__(self) -> None:
        self.buckets: dict[str, FakeBucketStore] = {}

    def bucket(self, name: str) -> FakeBucketStore:
        if name not in self.buckets:
            self.buckets[name] = FakeBucketStore(name)
        return self.buckets[name]


@pytest.fixture(autouse=True)
def _reset_state_globals():
    state.set_gcs_client_factory(None)
    state.set_backend(None)
    yield
    state.set_gcs_client_factory(None)
    state.set_backend(None)


def test_default_env_is_memory_not_gcs_and_opt_in_selects_gcs(monkeypatch):
    monkeypatch.delenv("AIDEA_STATE_BACKEND", raising=False)
    monkeypatch.delenv("AIDEA_STATE_DB", raising=False)
    monkeypatch.delenv("AIDEA_STATE_DIR", raising=False)
    # Even if AIDEA_GCS_BUCKET is configured for PPT signed URLs, state backend must stay Memory by default.
    monkeypatch.setenv("AIDEA_GCS_BUCKET", "aidea-poc-pptx-data-test-me")

    factory_called = False

    def fail_if_called():
        nonlocal factory_called
        factory_called = True
        return FakeGcsClient()

    state.set_gcs_client_factory(fail_if_called)
    backend = state.get_backend()
    assert isinstance(backend, state.MemoryStateBackend)
    assert not factory_called

    # Opting in explicitly with AIDEA_STATE_BACKEND=gcs selects GcsStateBackend using FakeGcsClient
    fake_client = FakeGcsClient()
    state.set_gcs_client_factory(lambda: fake_client)
    monkeypatch.setenv("AIDEA_STATE_BACKEND", "GCS")
    gcs_backend = state.get_backend()
    assert isinstance(gcs_backend, state.GcsStateBackend)
    assert gcs_backend.bucket_name == "aidea-poc-pptx-data-test-me"
    assert gcs_backend.prefix == "aidea-state/v1/"


def test_gcs_create_get_restart_recovery_and_app_ttl(monkeypatch):
    fake_client = FakeGcsClient()
    monkeypatch.setenv("AIDEA_STATE_BACKEND", "gcs")
    monkeypatch.setenv("AIDEA_STATE_BUCKET", "aidea-poc-pptx-data-test-me")
    state.set_gcs_client_factory(lambda: fake_client)

    t0 = 1_700_000_000.0
    st = state.new_state()
    st["stage"] = "consult"
    st["selected_scenario"] = {"id": "S09-1", "name": "买家评论与客服之声洞察"}
    st["consult_memory"]["constraints"] = ["所有对外内容必须经人工终审"]
    st["plan_versions"] = [
        {
            "plan_id": "S09-1-v1",
            "scenario_id": "S09-1",
            "version": "v1",
            "confirmed": True,
            "expired": False,
            "expires_at": t0 + state.PLAN_TTL_S,
        }
    ]
    st["current_plan_id"] = "S09-1-v1"
    state.put("ctx-restart-1", st, now=t0)

    # Simulate Cloud Run instance restart: brand new GcsStateBackend pointing to same fake GCS store
    restarted_backend = state.GcsStateBackend(
        bucket_name="aidea-poc-pptx-data-test-me",
        client_factory=lambda: fake_client,
    )
    state.set_backend(restarted_backend)

    # Within 1h: both session and plan remain active
    loaded, status = state.get_with_meta("ctx-restart-1", now=t0 + 1800)
    assert status == "found"
    assert loaded["stage"] == "consult"
    assert loaded["consult_memory"]["constraints"] == ["所有对外内容必须经人工终审"]
    plan_obj, p_status = state.get_current_plan(loaded, now=t0 + 1800)
    assert p_status == "ok" and plan_obj is not None and plan_obj["confirmed"] is True

    # Past 1h plan TTL (at 3700s) but within 2h session TTL: session found, plan pruned as expired
    loaded_mid, status_mid = state.get_with_meta("ctx-restart-1", now=t0 + 3700)
    assert status_mid == "found"
    plan_mid, p_status_mid = state.get_current_plan(loaded_mid, now=t0 + 3700)
    assert p_status_mid == "expired" and plan_mid is not None and plan_mid["confirmed"] is False

    # Past 2h session TTL (at 7201s), even though object still sits in GCS before 1-day physical lifecycle delete:
    restarted_again = state.GcsStateBackend(
        bucket_name="aidea-poc-pptx-data-test-me",
        client_factory=lambda: fake_client,
    )
    state.set_backend(restarted_again)
    loaded_exp, status_exp = state.get_with_meta("ctx-restart-1", now=t0 + 7201)
    assert status_exp == "expired"
    assert loaded_exp["stage"] == "start"
    assert loaded_exp["consult_memory"]["constraints"] == []


def test_gcs_context_isolation_hashed_keys_and_traversal_rejection():
    fake_client = FakeGcsClient()
    backend = state.GcsStateBackend(bucket_name="test-bkt", client_factory=lambda: fake_client)

    st_a = state.new_state()
    st_a["notes"] = ["SECRET_ALPHA"]
    st_b = state.new_state()
    st_b["notes"] = ["SECRET_BETA"]

    backend.put_record("tenant-alpha", st_a, now=100.0)
    backend.put_record("tenant-beta", st_b, now=100.0)

    got_a, status_a = backend.get_record("tenant-alpha", now=110.0, ttl_s=7200.0)
    got_b, status_b = backend.get_record("tenant-beta", now=110.0, ttl_s=7200.0)
    assert status_a == "found" and got_a is not None and got_a["notes"] == ["SECRET_ALPHA"]
    assert status_b == "found" and got_b is not None and got_b["notes"] == ["SECRET_BETA"]

    # Verify object keys use SHA-256 hex digest under `aidea-state/v1/` and never contain raw contextId
    store = fake_client.bucket("test-bkt")
    expected_key_a = f"aidea-state/v1/{hashlib.sha256(b'tenant-alpha').hexdigest()}.json"
    assert expected_key_a in store.objects
    assert all("tenant-alpha" not in k and "tenant-beta" not in k for k in store.objects)

    # Path traversal and invalid context_id inputs are rejected
    for bad_cid in ("", "   ", "../etc/passwd", "foo/bar", "foo\\bar", "bad\x00id"):
        with pytest.raises(ValueError):
            backend.get_record(bad_cid, now=110.0, ttl_s=7200.0)
        with pytest.raises(ValueError):
            backend.put_record(bad_cid, st_a, now=110.0)


def test_gcs_cas_generation_precondition_retry_merge_and_exhaustion():
    fake_client = FakeGcsClient()
    store = fake_client.bucket("cas-bkt")
    b1 = state.GcsStateBackend(bucket_name="cas-bkt", client_factory=lambda: fake_client, max_retries=3)
    b2 = state.GcsStateBackend(bucket_name="cas-bkt", client_factory=lambda: fake_client, max_retries=3)

    # Initial create uses if_generation_match == 0
    init_st = state.new_state()
    init_st["stage"] = "consult"
    b1.put_record("ctx-cas", init_st, now=1000.0)
    assert store.write_ops[0][1] == 0
    first_gen = store.write_ops[0][2]

    # Both workers read generation `first_gen`
    s1, _ = b1.get_record("ctx-cas", now=1001.0, ttl_s=7200.0)
    s2, _ = b2.get_record("ctx-cas", now=1001.0, ttl_s=7200.0)
    assert s1 is not None and s2 is not None

    # Worker 1 commits constraint A (succeeds on first_gen -> advances generation)
    s1["consult_memory"]["constraints"].append("不接广告平台自动投放")
    b1.put_record("ctx-cas", s1, now=1002.0)
    assert store.write_ops[-1][1] == first_gen

    # Worker 2 still holds stale `first_gen`, writes constraint B -> triggers 412, retries read-merge-write, succeeds!
    s2["consult_memory"]["constraints"].append("所有对外内容必须经人工终审")
    b2.put_record("ctx-cas", s2, now=1003.0)
    assert store.cas_412_count == 1

    merged, status = b1.get_record("ctx-cas", now=1004.0, ttl_s=7200.0)
    assert status == "found" and merged is not None
    assert "不接广告平台自动投放" in merged["consult_memory"]["constraints"]
    assert "所有对外内容必须经人工终审" in merged["consult_memory"]["constraints"]

    # Also test atomic `update_record` under persistent concurrent interference -> raises StateConflictError after bounded retries
    def always_interfere(obj_name: str, expected_gen: int | None) -> None:
        # Advance remote generation right before every upload so every CAS precondition fails with 412
        store.next_generation += 1
        cur = store.objects[obj_name]
        store.objects[obj_name] = _StoredObject(cur.data, cur.content_type, store.next_generation)

    store.before_upload_hook = always_interfere
    try:
        with pytest.raises(state.StateConflictError):
            b1.update_record(
                "ctx-cas",
                lambda st_in: {**st_in, "notes": [*st_in.get("notes", []), "race"]},
                now=1005.0,
            )
    finally:
        store.before_upload_hook = None


def test_gcs_enforces_1_mib_payload_cap_before_upload():
    fake_client = FakeGcsClient()
    store = fake_client.bucket("cap-bkt")
    backend = state.GcsStateBackend(bucket_name="cap-bkt", client_factory=lambda: fake_client)

    huge_st = state.new_state()
    huge_st["notes"] = ["X" * (state.MAX_STATE_BYTES + 2048)]

    with pytest.raises(state.StateSizeLimitError):
        backend.put_record("ctx-huge", huge_st, now=500.0)

    assert store.write_ops == []
    assert store.objects == {}


def test_gcs_prefix_isolation_no_ppt_collision_no_signed_urls_and_log_hygiene(caplog):
    fake_client = FakeGcsClient()
    store = fake_client.bucket("shared-ppt-bkt")

    # Reject prefixes that collide with `aidea/YYYYMMDD/<uuid>/<file>` delivery objects or traverse paths
    for bad_prefix in ("", "/", "../escape", "aidea", "aidea/", "aidea/20261119", "aidea/20261119/abc"):
        with pytest.raises(ValueError):
            state.GcsStateBackend(bucket_name="shared-ppt-bkt", prefix=bad_prefix, client_factory=lambda: fake_client)

    # Pre-populate a simulated PPT delivery blob under `aidea/YYYYMMDD/<uuid>/...`
    ppt_key = "aidea/20261119/9f8e7d6c5b4a/AIDEA_Petlibro_S09-1_v1_plan.pptx"
    ppt_bytes = b"PK\x03\x04FAKE_PPTX_BINARY"
    store.blob(ppt_key).upload_from_string(ppt_bytes, content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation")

    backend = state.GcsStateBackend(
        bucket_name="shared-ppt-bkt",
        prefix="custom-state/v2",
        client_factory=lambda: fake_client,
    )
    assert backend.prefix == "custom-state/v2/"

    sensitive_marker = "CONFIDENTIAL_CLIENT_PLAN_CONSTRAINT_DO_NOT_LOG"
    st = state.new_state()
    st["consult_memory"]["constraints"] = [sensitive_marker]

    with caplog.at_level(logging.DEBUG, logger="aidea_agent.state"):
        backend.put_record("ctx-priv", st, now=100.0)
        # Corrupt the state JSON directly to trigger warning log path and verify zero body/URL leakage
        state_keys = [k for k in store.objects if k.startswith("custom-state/v2/")]
        assert len(state_keys) == 1
        store.objects[state_keys[0]] = _StoredObject(
            f"{{corrupt json with {sensitive_marker}".encode("utf-8"),
            "application/json",
            store.objects[state_keys[0]].generation,
        )
        got, status = backend.get_record("ctx-priv", now=105.0, ttl_s=7200.0)
        assert got is None and status == "missing"
        backend.cleanup(now=999_999.0, ttl_s=7200.0)

    # PPT delivery object is completely untouched, and signed URLs / public ACLs were never invoked
    assert store.objects[ppt_key].data == ppt_bytes
    assert store.signed_url_calls == 0
    assert store.make_public_calls == 0
    assert sensitive_marker not in caplog.text
    assert "shared-ppt-bkt" not in caplog.text
    assert "ctx-priv" not in caplog.text
