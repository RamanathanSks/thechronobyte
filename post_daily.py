#!/usr/bin/env python3
"""Thin CLI entry script kept for convenience.

Prefer ``python -m poster``; all implementation lives under the ``poster/`` package.
"""

from __future__ import annotations

import sys

from poster.cli import main

if __name__ == "__main__":
    sys.exit(main())
