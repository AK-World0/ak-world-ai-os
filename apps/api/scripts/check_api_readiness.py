from __future__ import annotations

import json
import sys
from urllib.error import URLError
from urllib.request import urlopen


try:
    with urlopen("http://127.0.0.1:8000/api/v1/health/ready", timeout=4) as response:
        payload = json.loads(response.read().decode("utf-8"))
        if response.status != 200 or payload.get("status") != "ready":
            raise RuntimeError("API is not ready")
except (URLError, TimeoutError, RuntimeError, ValueError):
    sys.exit(1)
