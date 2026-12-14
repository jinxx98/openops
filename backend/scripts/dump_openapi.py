"""Write the OpenAPI schema to a file, deterministically, without a server or database.

Usage: uv run python scripts/dump_openapi.py ../frontend/openapi.json
"""

import json
import sys
from pathlib import Path

from openops.core.config import Settings
from openops.main import create_app


def main() -> None:
    target = Path(sys.argv[1])
    # Default settings, not the environment: the schema must not depend on local config.
    schema = create_app(Settings(_env_file=None)).openapi()
    target.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
