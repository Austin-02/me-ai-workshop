"""Call the PPT renderer: HTTP (Cloud Run, with ID token) or local subprocess (dev / single-container)."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import time

import httpx

PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
DEFAULT_CLI = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "ppt_service", "render_cli.cjs"))


class PptRenderError(RuntimeError):
    """Client-safe PPT rendering error (never exposes internal service URLs, tokens, or raw stderr)."""

    def __init__(self, user_message: str, code: str = "render_error"):
        super().__init__(user_message)
        self.user_message = user_message
        self.code = code


def _mode() -> str:
    return os.getenv("PPT_RENDER_MODE") or ("http" if os.getenv("PPT_SERVICE_URL") else "subprocess")


def _id_token(audience: str) -> str | None:
    if audience.startswith(("http://localhost", "http://127.0.0.1")):
        return None
    import google.auth.transport.requests
    import google.oauth2.id_token
    return google.oauth2.id_token.fetch_id_token(google.auth.transport.requests.Request(), audience)


def _node_bin() -> str:
    found = shutil.which("node")
    if found:
        return found
    for cand in (os.path.expanduser("~/.local/bin/node"), "/opt/homebrew/bin/node", "/usr/local/bin/node"):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return "node"


async def render(deck: dict) -> tuple[bytes, dict]:
    t0 = time.perf_counter()
    if _mode() == "http":
        base = os.environ["PPT_SERVICE_URL"].rstrip("/")
        headers = {"Content-Type": "application/json"}
        try:
            tok = await asyncio.to_thread(_id_token, base)
            if tok:
                headers["Authorization"] = f"Bearer {tok}"
            async with httpx.AsyncClient(timeout=60) as c:
                r = await c.post(f"{base}/render", content=json.dumps(deck, ensure_ascii=False).encode(), headers=headers)
        except Exception as exc:  # noqa: BLE001
            raise PptRenderError("PPT 渲染服务暂时连接失败，已确认的规划版本仍已保留，请稍后重试或先下载 Markdown 规划。", code=type(exc).__name__) from None
        if r.status_code != 200:
            raise PptRenderError(
                "PPT 渲染未通过版式校验或服务繁忙，已确认的规划版本仍已保留，请稍后重试或先下载 Markdown 规划。",
                code=f"http_{r.status_code}",
            )
        data = r.content
        info = {"mode": "http", "render_ms": int(r.headers.get("X-Render-Ms", "0"))}
    else:
        cli = os.getenv("PPT_RENDER_CLI", DEFAULT_CLI)
        with tempfile.TemporaryDirectory() as d:
            inp, out = os.path.join(d, "deck.json"), os.path.join(d, "deck.pptx")
            json.dump(deck, open(inp, "w", encoding="utf-8"), ensure_ascii=False)
            try:
                proc = await asyncio.create_subprocess_exec(_node_bin(), cli, inp, out, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                so, se = await proc.communicate()
            except OSError as exc:
                raise PptRenderError(
                    "PPT 本地渲染环境不可用，已确认的规划版本仍已保留，请稍后重试或先下载 Markdown 规划。",
                    code=type(exc).__name__,
                ) from None
            if proc.returncode != 0:
                raise PptRenderError(
                    "PPT 本地渲染失败，已确认的规划版本仍已保留，请稍后重试或先下载 Markdown 规划。",
                    code=f"cli_{proc.returncode}",
                )
            data = open(out, "rb").read()
        info = {"mode": "subprocess", "render_ms": json.loads(so.decode().strip().splitlines()[-1]).get("ms")}
    info["total_ms"] = int((time.perf_counter() - t0) * 1000)
    info["bytes"] = len(data)
    return data, info
