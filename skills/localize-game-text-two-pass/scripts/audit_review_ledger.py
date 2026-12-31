#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.audit_review_ledger import (
    COVERAGE,
    FINDINGS,
    SCOPES,
    SHA256,
    audit,
    load_ledger,
    main,
    string_list,
    text_hash,
    validate_review,
)

__all__ = [
    "COVERAGE",
    "FINDINGS",
    "SCOPES",
    "SHA256",
    "audit",
    "load_ledger",
    "main",
    "string_list",
    "text_hash",
    "validate_review",
]

if __name__ == "__main__":
    raise SystemExit(main())
