"""Entry point: A2A JSON-RPC server (a2a-sdk Starlette app) for Cloud Run or local runs."""
import logging
import os

import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from dotenv import load_dotenv

from aidea_agent import llm
from aidea_agent.card import build_card
from aidea_agent.executor import AideaExecutor

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("aidea")


def build_app():
    port = int(os.environ.get("PORT", 8080))
    base_url = os.environ.get("AGENT_URL", f"http://localhost:{port}")
    card = build_card(base_url)
    handler = DefaultRequestHandler(agent_executor=AideaExecutor(card), task_store=InMemoryTaskStore())
    log.info("LLM mode: %s (model=%s)", llm.llm_mode(), llm.model_name())
    if llm.llm_mode() == "mock":
        log.warning("AIDEA_LLM_MODE=mock → OFFLINE MOCK model (no Gemini, no Google Search). Local testing only.")
    return A2AStarletteApplication(agent_card=card, http_handler=handler).build()


def serve():
    uvicorn.run(build_app(), host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))


if __name__ == "__main__":
    serve()
