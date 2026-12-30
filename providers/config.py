"""Postroom private storage. All provider traffic uses fixed provider endpoints."""

import os
from pathlib import Path

DATA_DIR = (
    Path(os.environ.get("MANAGER_DATA", Path(__file__).resolve().parents[1] / "data"))
    / "connections"
)
DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
PUBLIC_URL = "http://127.0.0.1:8787"
LINKEDIN_VERSION = os.getenv("POSTROOM_LINKEDIN_VERSION", "202611")
ZERNIO_API = "https://api.zernio.com/v2"
