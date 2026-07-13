from __future__ import annotations

import json
import sys
from pathlib import Path

api_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(api_root))

from app.main import app  # noqa: E402

output = api_root / "openapi.json"
output.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True), encoding="utf-8")
print(f"OpenAPI contract exported to {output}")
