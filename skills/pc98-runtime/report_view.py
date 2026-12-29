#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Split a saved report into log streams and query a single channel."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
from pathlib import Path

from pc98_toolkit.report_logs import CHANNELS, view, write_logs
from pc98_toolkit.io import read_json


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-dir", required=True, type=Path)
    parser.add_argument("--capture", type=Path, help="Create a new log directory from this report before querying")
    parser.add_argument("--view", choices=["summary", "issues", "detail", "full", "diff"], default="summary")
    parser.add_argument("--channel", choices=CHANNELS, default="issues")
    parser.add_argument("--report", type=Path, help="Original file for a full view")
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--cursor")
    for field in ("file", "page", "kind", "id", "section", "route"):
        parser.add_argument("--" + field)
    args = parser.parse_args(argv)
    try:
        if args.capture:
            write_logs(read_json(args.capture), args.log_dir, source=args.capture)
        filters = {
            k: v
            for k, v in vars(args).items()
            if k in ("file", "page", "kind", "id", "section", "route") and v is not None
        }
        value = view(
            args.log_dir,
            args.view,
            channel=args.channel,
            limit=args.limit,
            cursor=args.cursor,
            filters=filters,
            previous=args.previous,
            report=args.report or args.capture,
        )
        print(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
        return 0
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
