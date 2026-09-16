#!/usr/bin/env python3
"""Deprecated: use cli.py instead. Kept for backward compatibility."""
import sys

from cli import main

if __name__ == "__main__":
    print("[warn] eudamed_crawler.py is deprecated; use: python cli.py ...", file=sys.stderr)
    raise SystemExit(main())
