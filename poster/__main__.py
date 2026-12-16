"""Allow running the package directly with ``python -m poster``."""

from __future__ import annotations

import sys

from poster.cli import main

if __name__ == "__main__":
    sys.exit(main())
