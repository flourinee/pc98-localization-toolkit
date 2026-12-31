#!/usr/bin/env python3
"""Validate scoped terminology and report contextual candidates without editing prose."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS
from pc98_toolkit.terminology import (
    _matcher as _matcher,
)
from pc98_toolkit.terminology import (
    audit_terms as audit_terms,
)
from pc98_toolkit.terminology import (
    scope_matches as scope_matches,
)
from pc98_toolkit.terminology import (
    scopes_overlap as scopes_overlap,
)
from pc98_toolkit.terminology import (
    validate_terms as validate_terms,
)
from pc98_toolkit.text_manifest import atomic_json, effective_records, load, read_json


def main():
    p = ConfiguredParser(description=__doc__)
    p.add_argument("--terminology", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--overrides", type=Path, action="append", default=[])
    p.add_argument("--report", type=Path, required=True)
    a = configured_args(p, "translate-pc98-text", "terminology.py")
    try:
        if a.report.resolve() in {x.resolve() for x in [a.terminology, a.manifest] + a.overrides}:
            raise ValueError("report must differ from inputs")
        report = audit_terms(read_json(a.terminology), effective_records(load(a.manifest), a.overrides))
        atomic_json(a.report, report)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    except CLI_ERRORS as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
