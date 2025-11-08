import os
import time
import requests

AZURE_ENDPOINT = os.getenv("AZURE_ENDPOINT", "").rstrip("/")
AZURE_KEY = os.getenv("AZURE_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "prebuilt-invoice")
API_VERSION = os.getenv("API_VERSION", "2024-11-30")
POLL_MAX_SECONDS = int(os.getenv("POLL_MAX_SECONDS", "45"))
POLL_INTERVAL_SECONDS = float(os.getenv("POLL_INTERVAL_SECONDS", "1.5"))

def _req_headers():
    if not AZURE_KEY:
        raise RuntimeError("Missing AZURE_KEY environment variable.")
    return {
        "Ocp-Apim-Subscription-Key": AZURE_KEY,
        "Content-Type": "application/json"
    }

def handler(image_url: str) -> dict:
    """
    Replicate entrypoint: receives public URL to an image/PDF and forwards to Azure DI.
    """
    if not AZURE_ENDPOINT.startswith("https://"):
        raise RuntimeError("AZURE_ENDPOINT must start with https:// (set your resource endpoint).")
    if not image_url or not isinstance(image_url, str):
        raise ValueError("image_url input is required and must be a string.")

    analyze_url = f"{AZURE_ENDPOINT}/documentintelligence/documentModels/{MODEL_NAME}:analyze?api-version={API_VERSION}"
    payload = {"urlSource": image_url}

    # Kick off analysis
    res = requests.post(analyze_url, headers=_req_headers(), json=payload, timeout=60)
    res.raise_for_status()

    # Some service versions may return inline JSON; prefer Operation-Location when present.
    op_loc = res.headers.get("operation-location") or res.headers.get("Operation-Location")
    if not op_loc:
        try:
            data = res.json()
            # If inline and already finished, just return it
            if isinstance(data, dict) and data.get("status"):
                return data
        except Exception:
            pass
        raise RuntimeError("Azure did not return Operation-Location and no usable inline body.")

    # Poll for completion
    deadline = time.time() + POLL_MAX_SECONDS
    while time.time() < deadline:
        poll = requests.get(op_loc, headers=_req_headers(), timeout=60)
        poll.raise_for_status()
        data = poll.json()
        status = str(data.get("status", "")).lower()
        if status in ("succeeded", "failed"):
            return data
        time.sleep(POLL_INTERVAL_SECONDS)

    raise TimeoutError("Timed out waiting for Azure analysis result.")
