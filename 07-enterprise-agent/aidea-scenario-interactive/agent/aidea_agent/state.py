"""Conversation state per A2A contextId with pluggable persistence, configurable TTL/cleanup, and plan-version expiry.

Backends (env AIDEA_STATE_BACKEND):
- "memory" (default): in-process memory with TTL + expired-session tombstones.
- "sqlite": local SQLite file (AIDEA_STATE_DB, default ./aidea_sessions.sqlite3 when backend=sqlite). Survives restarts.
- "file": atomic per-session JSON files in AIDEA_STATE_DIR (hashed filenames, no path traversal). Survives restarts.
- "gcs" (optional, opt-in only): private Google Cloud Storage JSON objects under dedicated prefix
  `aidea-state/v1/` (override via AIDEA_STATE_PREFIX) in AIDEA_STATE_BUCKET (fallback AIDEA_GCS_BUCKET),
  using generation preconditions (`if_generation_match`) for CAS concurrency control and app-enforced TTL.
  NOTE on billing: enabling `AIDEA_STATE_BACKEND=gcs` incurs standard Google Cloud Storage data storage,
  Class A (write/list), and Class B (read) operation charges under official Cloud Storage pricing (not free).
Custom backends (e.g., Firestore/Redis) can implement StateBackend and register via set_backend().
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
import time
from typing import Any, Callable, Protocol

log = logging.getLogger(__name__)

TTL_S = 2 * 3600
PLAN_TTL_S = 3600
DEFAULT_GCS_STATE_PREFIX = "aidea-state/v1/"
MAX_STATE_BYTES = 1048576  # 1 MiB hard cap per serialized state object


class StateBackendError(RuntimeError):
    """Base error for session state backend failures (client-safe, never embeds state bodies)."""


class StateConflictError(StateBackendError):
    """Raised when optimistic CAS retries on HTTP 412 PreconditionFailed are exhausted."""


class StateSizeLimitError(ValueError):
    """Raised when serialized session state exceeds MAX_STATE_BYTES (1 MiB)."""


def session_ttl_s() -> float:
    raw = os.getenv("AIDEA_SESSION_TTL_SECONDS")
    if raw is not None:
        try:
            return max(1.0, float(raw))
        except ValueError:
            pass
    return float(TTL_S)


def plan_ttl_s() -> float:
    raw = os.getenv("AIDEA_PLAN_TTL_SECONDS")
    if raw is not None:
        try:
            return max(1.0, float(raw))
        except ValueError:
            pass
    return float(PLAN_TTL_S)


def new_consult_memory() -> dict:
    return {
        "constraints": [],
        "facts": [],
        "assumptions": [],
        "open_questions": [],
        "scope_notes": [],
        "history": [],
    }


def new_state() -> dict:
    return {
        "stage": "start",
        "asked_url": False,
        "answers": {},
        "provenance": {},
        "notes": [],
        "timings": {},
        "t0": time.time(),
        "basics_draft": "",
        "r1_draft": {"category": None, "channels": [], "pain1": None, "pain2": None, "other1": ""},
        "r2_draft": {},
        "slots": [],
        "pain2_rule": "n/a",
        "selected_scenario": None,
        "pending_selection": None,
        "consult_memory": new_consult_memory(),
        "plan_versions": [],
        "current_plan_id": None,
        "rendered_ppts": {},
    }


def ensure_fields(st: dict) -> dict:
    """Backfill new upgrade fields on legacy or partial state dicts without clobbering existing keys."""
    defaults = new_state()
    for k, v in defaults.items():
        if k not in st:
            st[k] = copy.deepcopy(v)
    if isinstance(st.get("consult_memory"), dict):
        for mk, mv in new_consult_memory().items():
            st["consult_memory"].setdefault(mk, copy.deepcopy(mv))
    else:
        st["consult_memory"] = new_consult_memory()
    return st


class StateBackend(Protocol):
    def get_record(self, ctx_id: str, now: float, ttl_s: float) -> tuple[dict | None, str]:
        """Return (state_dict_or_None, status) where status is 'found' | 'expired' | 'missing'."""
        ...

    def put_record(self, ctx_id: str, st: dict, now: float) -> None: ...

    def delete_record(self, ctx_id: str) -> None: ...

    def cleanup(self, now: float, ttl_s: float) -> int: ...


class MemoryStateBackend:
    def __init__(self):
        self._lock = threading.RLock()
        self._store: dict[str, tuple[float, dict]] = {}
        self._expired: dict[str, float] = {}

    def cleanup(self, now: float, ttl_s: float) -> int:
        removed = 0
        tombstone_keep = max(ttl_s * 2, 3600.0)
        with self._lock:
            for k in [k for k, (ts, _) in self._store.items() if now - ts > ttl_s]:
                self._store.pop(k, None)
                self._expired[k] = now
                removed += 1
            for k in [k for k, ts in self._expired.items() if now - ts > tombstone_keep]:
                self._expired.pop(k, None)
        return removed

    def get_record(self, ctx_id: str, now: float, ttl_s: float) -> tuple[dict | None, str]:
        with self._lock:
            self.cleanup(now, ttl_s)
            if ctx_id in self._store:
                return copy.deepcopy(self._store[ctx_id][1]), "found"
            if ctx_id in self._expired:
                return None, "expired"
            return None, "missing"

    def put_record(self, ctx_id: str, st: dict, now: float) -> None:
        with self._lock:
            self._expired.pop(ctx_id, None)
            self._store[ctx_id] = (now, copy.deepcopy(st))

    def delete_record(self, ctx_id: str) -> None:
        with self._lock:
            self._store.pop(ctx_id, None)
            self._expired.pop(ctx_id, None)


class SqliteStateBackend:
    """Durable SQLite session store for single-host / volume-mounted persistence across restarts."""

    def __init__(self, db_path: str):
        self.db_path = os.path.abspath(db_path)
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS aidea_sessions (
                    ctx_id TEXT PRIMARY KEY,
                    updated_at REAL NOT NULL,
                    expired INTEGER NOT NULL DEFAULT 0,
                    state_json TEXT NOT NULL
                )"""
            )
            conn.commit()

    def cleanup(self, now: float, ttl_s: float) -> int:
        tombstone_keep = max(ttl_s * 2, 3600.0)
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "UPDATE aidea_sessions SET expired = 1, state_json = '{}' WHERE expired = 0 AND (? - updated_at) > ?",
                (now, ttl_s),
            )
            changed = cur.rowcount
            conn.execute(
                "DELETE FROM aidea_sessions WHERE expired = 1 AND (? - updated_at) > ?",
                (now, tombstone_keep),
            )
            conn.commit()
            return max(0, changed)

    def get_record(self, ctx_id: str, now: float, ttl_s: float) -> tuple[dict | None, str]:
        with self._lock:
            self.cleanup(now, ttl_s)
            with self._conn() as conn:
                row = conn.execute(
                    "SELECT expired, state_json FROM aidea_sessions WHERE ctx_id = ?",
                    (ctx_id,),
                ).fetchone()
            if not row:
                return None, "missing"
            expired, state_json = row
            if expired:
                return None, "expired"
            return json.loads(state_json), "found"

    def put_record(self, ctx_id: str, st: dict, now: float) -> None:
        payload = json.dumps(st, ensure_ascii=False)
        with self._lock, self._conn() as conn:
            conn.execute(
                """INSERT INTO aidea_sessions (ctx_id, updated_at, expired, state_json)
                   VALUES (?, ?, 0, ?)
                   ON CONFLICT(ctx_id) DO UPDATE SET updated_at = excluded.updated_at, expired = 0, state_json = excluded.state_json""",
                (ctx_id, now, payload),
            )
            conn.commit()

    def delete_record(self, ctx_id: str) -> None:
        with self._lock, self._conn() as conn:
            conn.execute("DELETE FROM aidea_sessions WHERE ctx_id = ?", (ctx_id,))
            conn.commit()


class FileStateBackend:
    """Atomic JSON file per hashed context_id."""

    def __init__(self, dir_path: str):
        self.dir_path = os.path.abspath(dir_path)
        os.makedirs(self.dir_path, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, ctx_id: str) -> str:
        digest = hashlib.sha256(ctx_id.encode("utf-8")).hexdigest()
        return os.path.join(self.dir_path, f"{digest}.json")

    def _write_atomic(self, path: str, obj: dict) -> None:
        fd, tmp = tempfile.mkstemp(dir=self.dir_path, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def cleanup(self, now: float, ttl_s: float) -> int:
        tombstone_keep = max(ttl_s * 2, 3600.0)
        removed = 0
        with self._lock:
            for fn in os.listdir(self.dir_path):
                if not fn.endswith(".json"):
                    continue
                p = os.path.join(self.dir_path, fn)
                try:
                    rec = json.load(open(p, encoding="utf-8"))
                except Exception:
                    continue
                ts = float(rec.get("updated_at", 0))
                if not rec.get("expired") and now - ts > ttl_s:
                    self._write_atomic(p, {"updated_at": ts, "expired": True, "state": {}})
                    removed += 1
                elif rec.get("expired") and now - ts > tombstone_keep:
                    try:
                        os.unlink(p)
                    except OSError:
                        pass
        return removed

    def get_record(self, ctx_id: str, now: float, ttl_s: float) -> tuple[dict | None, str]:
        with self._lock:
            self.cleanup(now, ttl_s)
            p = self._path(ctx_id)
            if not os.path.exists(p):
                return None, "missing"
            rec = json.load(open(p, encoding="utf-8"))
            if rec.get("expired"):
                return None, "expired"
            return rec.get("state"), "found"

    def put_record(self, ctx_id: str, st: dict, now: float) -> None:
        with self._lock:
            self._write_atomic(self._path(ctx_id), {"updated_at": now, "expired": False, "state": st})

    def delete_record(self, ctx_id: str) -> None:
        with self._lock:
            p = self._path(ctx_id)
            if os.path.exists(p):
                os.unlink(p)


_GCS_CLIENT_FACTORY: Callable[[], Any] | None = None


def set_gcs_client_factory(factory: Callable[[], Any] | None) -> None:
    """Inject a fake/custom GCS client factory for offline tests (or None to restore lazy google-cloud-storage)."""
    global _GCS_CLIENT_FACTORY, _BACKEND
    _GCS_CLIENT_FACTORY = factory
    _BACKEND = None


def _default_gcs_client_factory() -> Any:
    # Lazy SDK import: never import google.cloud.storage at module load time or when backend != "gcs".
    from google.cloud import storage  # type: ignore[import-untyped]

    return storage.Client()


def sanitize_context_id(ctx_id: str) -> str:
    """Validate contextId and reject empty, path-separator, traversal, or control-character inputs."""
    if not isinstance(ctx_id, str):
        raise ValueError("context_id must be a string")
    cid = ctx_id.strip()
    if not cid or len(cid) > 512:
        raise ValueError("context_id must be non-empty and <= 512 chars")
    if "/" in cid or "\\" in cid or ".." in cid:
        raise ValueError("context_id contains forbidden path characters")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cid):
        raise ValueError("context_id contains forbidden control characters")
    return cid


def validate_state_prefix(prefix: str | None) -> str:
    """Normalize dedicated GCS state prefix and reject traversal or collision with `aidea/YYYYMMDD/...` PPT keys."""
    if prefix is None:
        raw = DEFAULT_GCS_STATE_PREFIX
    else:
        if not isinstance(prefix, str):
            raise ValueError("state prefix must be a string")
        raw = prefix.strip()
    if not raw or raw.startswith("/") or "\\" in raw or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError("Invalid GCS state prefix")
    trimmed = raw.rstrip("/")
    segments = trimmed.split("/")
    if not trimmed or any(seg in ("", ".", "..") for seg in segments):
        raise ValueError("Invalid GCS state prefix segments")
    # Disallow any overlap with delivery.py's `aidea/{YYYYMMDD}/{uuid}/{filename}` namespace.
    lower_trimmed = trimmed.lower()
    if lower_trimmed == "aidea" or lower_trimmed.startswith("aidea/"):
        raise ValueError("GCS state prefix must not collide with the `aidea/` file-delivery namespace")
    return trimmed + "/"


def state_object_key(prefix: str, ctx_id: str) -> str:
    """Build unguessable GCS object key `{validated_prefix}{sha256(sanitized_context_id)}.json`."""
    norm_prefix = validate_state_prefix(prefix)
    cid = sanitize_context_id(ctx_id)
    digest = hashlib.sha256(cid.encode("utf-8")).hexdigest()
    return f"{norm_prefix}{digest}.json"


def _short_ctx_hash(ctx_id: str) -> str:
    return hashlib.sha256((ctx_id or "").encode("utf-8")).hexdigest()[:12]


def _is_not_found_exc(exc: BaseException) -> bool:
    code = getattr(exc, "code", None)
    if code == 404 or getattr(exc, "status_code", None) == 404:
        return True
    return type(exc).__name__ in ("NotFound", "BlobNotFoundError")


def _is_precondition_failed_exc(exc: BaseException) -> bool:
    code = getattr(exc, "code", None)
    if code == 412 or getattr(exc, "status_code", None) == 412:
        return True
    return type(exc).__name__ in ("PreconditionFailed",)


def _merge_session_states(remote_st: dict, local_st: dict) -> dict:
    """Deterministic state merge used on CAS 412 retry so concurrent consult notes/constraints are not lost."""
    merged = copy.deepcopy(local_st)
    r_mem = remote_st.get("consult_memory")
    l_mem = merged.get("consult_memory")
    if isinstance(r_mem, dict) and isinstance(l_mem, dict):
        for list_key in ("constraints", "scope_notes", "facts", "assumptions"):
            combined: list[Any] = []
            for item in [*(r_mem.get(list_key) or []), *(l_mem.get(list_key) or [])]:
                if item not in combined:
                    combined.append(item)
            l_mem[list_key] = combined[-12:]
    if isinstance(remote_st.get("notes"), list) and isinstance(merged.get("notes"), list):
        notes_merged: list[Any] = []
        for n in [*remote_st["notes"], *merged["notes"]]:
            if n not in notes_merged:
                notes_merged.append(n)
        merged["notes"] = notes_merged
    if isinstance(remote_st.get("rendered_ppts"), dict) and isinstance(merged.get("rendered_ppts"), dict):
        merged["rendered_ppts"] = {**remote_st["rendered_ppts"], **merged["rendered_ppts"]}
    r_bd = str(remote_st.get("basics_draft") or "").strip()
    l_bd = str(merged.get("basics_draft") or "").strip()
    if r_bd and not l_bd:
        merged["basics_draft"] = r_bd
    elif r_bd and l_bd and r_bd not in l_bd:
        merged["basics_draft"] = f"{r_bd}\n{l_bd}"[:1000]
    return ensure_fields(merged)


class GcsStateBackend:
    """Optional shared session backend stored as private JSON objects in Google Cloud Storage.

    Design & official GCS semantics:
    - Concurrency / CAS: uses live-object generation preconditions (`if_generation_match=0` for create-if-absent,
      `if_generation_match=<live_generation>` for atomic read-modify-write) with bounded retries on HTTP 412
      `PreconditionFailed`. Object versioning is NOT required because preconditions match live generation numbers.
      Ref: https://cloud.google.com/storage/docs/request-preconditions
    - Consistency: relies on Cloud Storage strong global read-after-write and read-after-metadata-update consistency.
      Ref: https://cloud.google.com/storage/docs/consistency
    - Lifecycle & TTL: application enforces session TTL (`TTL_S=7200`s) and plan TTL (`PLAN_TTL_S=3600`s) on every read;
      any bucket-level 1-day Delete lifecycle rule or 7-day soft-delete policy acts only as physical storage cleanup
      after application expiry.
    - Privacy & URL isolation: state objects live under `aidea-state/v1/<sha256>.json` (disjoint from `aidea/YYYYMMDD/...`
      PPT delivery blobs) and NEVER invoke `generate_signed_url` or `make_public`. Logs never include session bodies.
      Object keys are `sha256(A2A context_id)` only: this provides session-key isolation (unguessable names; ctx A cannot
      read ctx B), not owner/principal IAM isolation (there is no owner field, and the agent SA with `objectUser` can
      list/get every state object under the prefix).
    - Cost notice: enabling `AIDEA_STATE_BACKEND=gcs` incurs normal Google Cloud Storage storage and Class A / Class B
      operation charges (not free).
    """

    def __init__(
        self,
        bucket_name: str | None = None,
        prefix: str | None = None,
        *,
        client_factory: Callable[[], Any] | None = None,
        max_retries: int = 4,
    ):
        resolved_bucket = (bucket_name or "").strip()
        if not resolved_bucket:
            raise ValueError("GcsStateBackend requires bucket_name (set AIDEA_STATE_BUCKET or AIDEA_GCS_BUCKET)")
        if "/" in resolved_bucket or "\\" in resolved_bucket or ".." in resolved_bucket:
            raise ValueError("Invalid GCS bucket name")
        self.bucket_name = resolved_bucket
        self.prefix = validate_state_prefix(prefix)
        self.max_retries = max(0, int(max_retries))
        factory = client_factory or _GCS_CLIENT_FACTORY or _default_gcs_client_factory
        self._client = factory()
        self._bucket = self._client.bucket(self.bucket_name)
        self._lock = threading.RLock()
        self._seen_generations: dict[str, int] = {}

    def _key(self, ctx_id: str) -> tuple[str, str]:
        cid = sanitize_context_id(ctx_id)
        return cid, state_object_key(self.prefix, cid)

    @staticmethod
    def _encode_envelope(envelope: dict) -> bytes:
        raw_bytes = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(raw_bytes) > MAX_STATE_BYTES:
            raise StateSizeLimitError(
                f"Serialized session state ({len(raw_bytes)} bytes) exceeds MAX_STATE_BYTES ({MAX_STATE_BYTES})"
            )
        return raw_bytes

    def _download_raw(self, cid: str, key: str) -> tuple[dict | None, int, str]:
        """Return (parsed_envelope_or_None, live_generation, raw_status) where raw_status is 'ok'|'missing'|'corrupt'."""
        blob = self._bucket.blob(key)
        try:
            data = blob.download_as_bytes()
        except Exception as exc:  # noqa: BLE001
            if _is_not_found_exc(exc):
                return None, 0, "missing"
            log.warning("gcs_state read_error ctx=%s err=%s", _short_ctx_hash(cid), type(exc).__name__)
            raise StateBackendError(f"GCS state read failed ({type(exc).__name__})") from None
        gen = int(getattr(blob, "generation", 0) or 0)
        try:
            text = data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else str(data)
            rec = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            log.warning("gcs_state corrupt_json ctx=%s gen=%s err=%s", _short_ctx_hash(cid), gen, type(exc).__name__)
            return None, gen, "corrupt"
        if not isinstance(rec, dict):
            log.warning("gcs_state invalid_envelope ctx=%s gen=%s", _short_ctx_hash(cid), gen)
            return None, gen, "corrupt"
        return rec, gen, "ok"

    def get_record(self, ctx_id: str, now: float, ttl_s: float) -> tuple[dict | None, str]:
        cid, key = self._key(ctx_id)
        rec, gen, raw_status = self._download_raw(cid, key)
        with self._lock:
            if raw_status == "missing":
                self._seen_generations.pop(cid, None)
                return None, "missing"
            self._seen_generations[cid] = gen
            if raw_status == "corrupt":
                return None, "missing"
            try:
                ts = float(rec.get("updated_at", 0))  # type: ignore[union-attr]
            except (TypeError, ValueError):
                return None, "missing"
            if rec.get("expired") or (now - ts) > ttl_s:  # type: ignore[union-attr]
                return None, "expired"
            st = rec.get("state")  # type: ignore[union-attr]
            if not isinstance(st, dict):
                return None, "missing"
            return copy.deepcopy(st), "found"

    def put_record(self, ctx_id: str, st: dict, now: float) -> None:
        cid, key = self._key(ctx_id)
        candidate_st = copy.deepcopy(st)
        # Validate size upfront before touching GCS
        self._encode_envelope({"v": 1, "updated_at": now, "expired": False, "state": candidate_st})

        with self._lock:
            known_gen = self._seen_generations.get(cid)

        for attempt in range(self.max_retries + 1):
            if known_gen is None or attempt > 0:
                remote_rec, live_gen, raw_status = self._download_raw(cid, key)
                if raw_status == "ok" and remote_rec is not None and live_gen > 0 and attempt > 0:
                    try:
                        r_ts = float(remote_rec.get("updated_at", 0))
                    except (TypeError, ValueError):
                        r_ts = 0.0
                    if (
                        not remote_rec.get("expired")
                        and (now - r_ts) <= session_ttl_s()
                        and isinstance(remote_rec.get("state"), dict)
                    ):
                        candidate_st = _merge_session_states(remote_rec["state"], candidate_st)
                target_gen = 0 if raw_status == "missing" else live_gen
            else:
                target_gen = known_gen

            payload = self._encode_envelope({"v": 1, "updated_at": now, "expired": False, "state": candidate_st})
            blob = self._bucket.blob(key)
            try:
                blob.upload_from_string(
                    payload,
                    content_type="application/json",
                    if_generation_match=target_gen,
                )
                new_gen = int(getattr(blob, "generation", 0) or 0)
                with self._lock:
                    self._seen_generations[cid] = new_gen
                return
            except Exception as exc:  # noqa: BLE001
                if _is_precondition_failed_exc(exc):
                    log.warning(
                        "gcs_state cas_conflict ctx=%s attempt=%d expected_gen=%d err=%s",
                        _short_ctx_hash(cid),
                        attempt + 1,
                        target_gen,
                        type(exc).__name__,
                    )
                    known_gen = None
                    continue
                log.warning(
                    "gcs_state write_error ctx=%s bytes=%d err=%s",
                    _short_ctx_hash(cid),
                    len(payload),
                    type(exc).__name__,
                )
                raise StateBackendError(f"GCS state write failed ({type(exc).__name__})") from None

        raise StateConflictError("GCS state CAS update failed due to concurrent modification (HTTP 412) after retries")

    def update_record(
        self,
        ctx_id: str,
        mutator: Callable[[dict], dict],
        now: float | None = None,
        ttl_s: float | None = None,
    ) -> dict:
        """Atomic read-modify-write helper using `if_generation_match` and bounded re-apply retries on HTTP 412."""
        cid, key = self._key(ctx_id)
        ts = time.time() if now is None else now
        eff_ttl = session_ttl_s() if ttl_s is None else ttl_s

        for attempt in range(self.max_retries + 1):
            remote_rec, live_gen, raw_status = self._download_raw(cid, key)
            if raw_status == "ok" and remote_rec is not None:
                try:
                    r_ts = float(remote_rec.get("updated_at", 0))
                except (TypeError, ValueError):
                    r_ts = 0.0
                if not remote_rec.get("expired") and (ts - r_ts) <= eff_ttl and isinstance(remote_rec.get("state"), dict):
                    base_st = ensure_fields(copy.deepcopy(remote_rec["state"]))
                else:
                    base_st = new_state()
                target_gen = live_gen
            elif raw_status == "corrupt":
                base_st = new_state()
                target_gen = live_gen
            else:
                base_st = new_state()
                target_gen = 0

            updated_st = ensure_fields(mutator(base_st))
            prune_expired_plans(updated_st, ts)
            payload = self._encode_envelope({"v": 1, "updated_at": ts, "expired": False, "state": updated_st})
            blob = self._bucket.blob(key)
            try:
                blob.upload_from_string(
                    payload,
                    content_type="application/json",
                    if_generation_match=target_gen,
                )
                new_gen = int(getattr(blob, "generation", 0) or 0)
                with self._lock:
                    self._seen_generations[cid] = new_gen
                return copy.deepcopy(updated_st)
            except Exception as exc:  # noqa: BLE001
                if _is_precondition_failed_exc(exc):
                    log.warning(
                        "gcs_state cas_rmw_conflict ctx=%s attempt=%d expected_gen=%d err=%s",
                        _short_ctx_hash(cid),
                        attempt + 1,
                        target_gen,
                        type(exc).__name__,
                    )
                    continue
                log.warning(
                    "gcs_state rmw_error ctx=%s bytes=%d err=%s",
                    _short_ctx_hash(cid),
                    len(payload),
                    type(exc).__name__,
                )
                raise StateBackendError(f"GCS state atomic update failed ({type(exc).__name__})") from None

        raise StateConflictError("GCS state atomic update failed due to concurrent modification (HTTP 412) after retries")

    def delete_record(self, ctx_id: str) -> None:
        cid, key = self._key(ctx_id)
        blob = self._bucket.blob(key)
        with self._lock:
            self._seen_generations.pop(cid, None)
        try:
            blob.delete()
        except Exception as exc:  # noqa: BLE001
            if not _is_not_found_exc(exc):
                log.warning("gcs_state delete_error ctx=%s err=%s", _short_ctx_hash(cid), type(exc).__name__)
                raise StateBackendError(f"GCS state delete failed ({type(exc).__name__})") from None

    def cleanup(self, now: float, ttl_s: float) -> int:
        """Best-effort sweep strictly confined to `self.prefix` (app TTL is already enforced on every `get_record`)."""
        removed = 0
        tombstone_keep = max(ttl_s * 4, 86400.0)
        list_fn = getattr(self._bucket, "list_blobs", None)
        if not callable(list_fn):
            return 0
        for blob in list_fn(prefix=self.prefix):
            name = getattr(blob, "name", "") or ""
            if not name.startswith(self.prefix) or not name.endswith(".json"):
                continue
            try:
                raw = blob.download_as_bytes()
                rec = json.loads(raw.decode("utf-8"))
                if not isinstance(rec, dict):
                    continue
                ts = float(rec.get("updated_at", 0))
                gen = int(getattr(blob, "generation", 0) or 0)
                if not rec.get("expired") and (now - ts) > ttl_s:
                    tomb = self._encode_envelope({"v": 1, "updated_at": ts, "expired": True, "state": {}})
                    blob.upload_from_string(tomb, content_type="application/json", if_generation_match=gen)
                    removed += 1
                elif rec.get("expired") and (now - ts) > tombstone_keep:
                    blob.delete()
            except Exception:  # noqa: BLE001
                continue
        return removed


_BACKEND: StateBackend | None = None
_ENV_SIG: tuple[str | None, ...] | None = None


def _current_env_sig() -> tuple[str | None, ...]:
    return (
        os.getenv("AIDEA_STATE_BACKEND"),
        os.getenv("AIDEA_STATE_DB"),
        os.getenv("AIDEA_STATE_DIR"),
        os.getenv("AIDEA_STATE_BUCKET"),
        os.getenv("AIDEA_GCS_BUCKET"),
        os.getenv("AIDEA_STATE_PREFIX"),
    )


def _build_backend_from_env() -> StateBackend:
    kind = (os.getenv("AIDEA_STATE_BACKEND") or "").strip().lower()
    db_path = os.getenv("AIDEA_STATE_DB")
    dir_path = os.getenv("AIDEA_STATE_DIR")
    if kind == "gcs":
        bucket_name = os.getenv("AIDEA_STATE_BUCKET") or os.getenv("AIDEA_GCS_BUCKET")
        raw_prefix = os.getenv("AIDEA_STATE_PREFIX")
        return GcsStateBackend(bucket_name=bucket_name, prefix=raw_prefix)
    if kind == "sqlite" or (not kind and db_path):
        return SqliteStateBackend(db_path or os.path.join(tempfile.gettempdir(), "aidea_sessions.sqlite3"))
    if kind == "file" or (not kind and dir_path):
        return FileStateBackend(dir_path or os.path.join(tempfile.gettempdir(), "aidea_sessions"))
    return MemoryStateBackend()


def get_backend() -> StateBackend:
    global _BACKEND, _ENV_SIG
    sig = _current_env_sig()
    if _BACKEND is None or (_ENV_SIG is not None and sig != _ENV_SIG):
        _BACKEND = _build_backend_from_env()
        _ENV_SIG = sig
    return _BACKEND


def set_backend(backend: StateBackend | None) -> None:
    """Explicitly inject a custom persistence backend (or None to reset to env-configured backend)."""
    global _BACKEND, _ENV_SIG
    _BACKEND = backend
    _ENV_SIG = None if backend is not None else _current_env_sig()


def cleanup(now: float | None = None) -> int:
    return get_backend().cleanup(time.time() if now is None else now, session_ttl_s())


def prune_expired_plans(st: dict, now: float | None = None) -> list[str]:
    """Mark expired plan versions so stale plans cannot be confirmed or rendered to PPT."""
    ts = time.time() if now is None else now
    expired_ids: list[str] = []
    for p in st.get("plan_versions", []):
        exp = p.get("expires_at")
        if exp is not None and ts > float(exp) and not p.get("expired"):
            p["expired"] = True
            p["confirmed"] = False
            expired_ids.append(p.get("plan_id", ""))
    return expired_ids


def get_current_plan(st: dict, now: float | None = None) -> tuple[dict | None, str]:
    """Return (plan_or_None, status) where status is 'ok' | 'none' | 'expired' | 'scenario_mismatch'."""
    prune_expired_plans(st, now)
    sel = st.get("selected_scenario")
    pid = st.get("current_plan_id")
    plans = st.get("plan_versions", [])
    if not pid:
        if sel and any(p.get("scenario_id") != sel.get("id") for p in plans):
            return None, "scenario_mismatch"
        return None, "none"
    plan = next((p for p in plans if p.get("plan_id") == pid), None)
    if not plan:
        return None, "none"
    if not sel or plan.get("scenario_id") != sel.get("id"):
        return None, "scenario_mismatch"
    if plan.get("expired"):
        return plan, "expired"
    return plan, "ok"


def get_with_meta(ctx_id: str, now: float | None = None) -> tuple[dict, str]:
    """Return (state_dict, status) where status is 'found' | 'expired' | 'missing'."""
    ts = time.time() if now is None else now
    rec, status = get_backend().get_record(ctx_id, ts, session_ttl_s())
    if status == "found" and rec is not None:
        st = ensure_fields(rec)
        prune_expired_plans(st, ts)
        return st, "found"
    return new_state(), status


def get(ctx_id: str) -> dict:
    st, _ = get_with_meta(ctx_id)
    return st


def put(ctx_id: str, st: dict, now: float | None = None) -> None:
    ts = time.time() if now is None else now
    prune_expired_plans(st, ts)
    get_backend().put_record(ctx_id, ensure_fields(st), ts)


def delete(ctx_id: str) -> None:
    get_backend().delete_record(ctx_id)
