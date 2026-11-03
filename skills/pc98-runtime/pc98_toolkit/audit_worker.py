# SPDX-License-Identifier: GPL-2.0-only
"""Internal subprocess entry point for one static OP audit (no game execution)."""
from pathlib import Path
import sys

# -I ignores ambient PYTHONPATH and the working directory. Only our own scripts
# enter the search path before the selected project adapter is loaded.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "build-pc98-text-toolchain/scripts"))
from pc98_toolkit.audit_ops import _audit_in_process
from pc98_toolkit.text_manifest import atomic_json, read_json


def main():
    try:
        request_path, result_path = map(Path, sys.argv[1:])
        result = _audit_in_process(**read_json(request_path))
        atomic_json(result_path, result)
        return 0
    except Exception as error:
        print(f'{type(error).__name__}: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
