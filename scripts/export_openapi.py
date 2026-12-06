"""Write the FastAPI OpenAPI schema to apps/web/lib/openapi.json (for type generation).

Usage: make types
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "sim"))

from kerbiq.api.app import create_app  # noqa: E402


def main() -> None:
    out = ROOT / "apps/web/lib/openapi.json"
    out.write_text(json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
