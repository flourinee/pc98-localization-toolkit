#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline work orders for a human listener. No model call or audio transport."""

import argparse
import json
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.io import atomic_json, read_json
from pc98_toolkit.listening import HumanReview


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("init", "status", "claim", "record", "abandon", "reopen", "export"):
        p = sub.add_parser(action)
        p.add_argument("--plan", type=Path, required=True)
        p.add_argument("--ledger", type=Path, required=True)
        if action == "init":
            p.add_argument("--previous", type=Path)
        if action in ("claim", "export"):
            p.add_argument("--out", type=Path, required=True)
        if action == "claim":
            p.add_argument("--session", required=True)
        if action == "record":
            p.add_argument("--human-decisions", type=Path, required=True)
        if action == "abandon":
            p.add_argument("--batch", required=True)
        if action == "reopen":
            p.add_argument("--id", required=True)
    args = parser.parse_args(argv)
    try:
        job = HumanReview(args.plan)
        action = args.action
        file = args.ledger
        if action == "init":
            job.start(file, args.previous)
        elif action == "claim":
            if args.out.exists():
                raise ValueError("choose a new work order file")
            atomic_json(args.out, job.claim(file, args.session), overwrite=False)
        elif action == "abandon":
            job.abandon(file, args.batch)
        elif action == "reopen":
            job.reopen(file, args.id)
        elif action == "record":
            job.record(file, read_json(args.human_decisions))
        elif action == "export":
            atomic_json(args.out, job.approved(file), overwrite=False)
        print(json.dumps(job.status(file), ensure_ascii=False))
        return 0
    except (KeyError, OSError, TypeError, ValueError, AttributeError, wave.Error, EOFError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
