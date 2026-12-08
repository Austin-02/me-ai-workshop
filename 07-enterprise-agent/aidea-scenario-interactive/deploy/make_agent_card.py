"""Print the Agent Card JSON (exactly what the server serves) for a customer Cloud Run URL. Offline; no GCP calls.

Usage (from aidea-scenario-interactive/):
  python3 deploy/make_agent_card.py "$AGENT_URL"

$AGENT_URL is the URL returned by this deploy's `gcloud run services describe`.
Do not register the placeholder, and do not point the card at a teaching Cloud Run service.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "agent"))
from aidea_agent.card import build_card  # noqa: E402

url = sys.argv[1] if len(sys.argv) > 1 else "https://CUSTOMER_CLOUD_RUN_URL"
print(json.dumps(build_card(url).model_dump(mode="json", by_alias=True, exclude_none=True), ensure_ascii=False, indent=1))
