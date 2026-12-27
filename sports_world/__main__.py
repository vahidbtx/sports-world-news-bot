from __future__ import annotations

import asyncio
import json

from sports_world.pipeline import run_cycle
from sports_world.settings import Settings


def main() -> None:
    settings = Settings.from_env()
    diagnostics = asyncio.run(run_cycle(settings))
    print(json.dumps(diagnostics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
