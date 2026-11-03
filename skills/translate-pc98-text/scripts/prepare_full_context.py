#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare all original/translated text and the complete glossary for reading."""
import argparse
import json
from pathlib import Path
import sys
from translation_context import make_context, tm
from terminology import validate_terms

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args, read_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--terminology", type=Path, required=True)
    p.add_argument("--overrides", type=Path, action="append", default=[])
    p.add_argument("--out", type=Path, required=True)
    a = configured_args(p, "translate-pc98-text", "prepare_full_context.py")
    try:
        snapshot = make_context(tm.load(a.manifest), validate_terms(read_json(a.terminology)), a.overrides)
        if a.out.exists():
            raise FileExistsError("use a new full-context output path")
        tm.atomic_json(a.out, snapshot)
        print(json.dumps({"ok": True, "full_text_rows": len(snapshot["full_text"]),
                          "terminology_entries": len(snapshot["terminology"]["terms"]),
                          "sha256": tm.digest(a.out.read_bytes()), "read_or_reviewed": False}))
        return 0
    except Exception as error:
        p.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
