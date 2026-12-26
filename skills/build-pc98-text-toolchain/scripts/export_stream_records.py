#!/usr/bin/env python3
"""Export parser records through the canonical manifest; legacy flag names remain accepted."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_toolkit.text_manifest import atomic_json, create, export_views, read_json, minimal_identity_path

from pc98_options import configured_args
from pc98_toolkit.io import CLI_ERRORS

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('input', 'text-csv', 'controls', 'manifest', 'source-root'):
        parser.add_argument('--' + flag, type=Path, required=True)
    parser.add_argument('--csv-layout', choices=['full','minimal'], default='full')
    args = configured_args(parser, "build-pc98-text-toolchain", "export_stream_records.py")
    try:
        paths = [args.input, args.text_csv, args.controls, args.manifest] + ([minimal_identity_path(args.text_csv)] if args.csv_layout=='minimal' else [])
        if len({p.resolve() for p in paths}) != len(paths):
            raise ValueError('input and outputs must be distinct')
        data = create(read_json(args.input), args.source_root)
        export_views(data, args.text_csv, args.controls, args.csv_layout)
        atomic_json(args.manifest, data)
        print('exported canonical manifest and derived views')
        return 0
    except CLI_ERRORS as error:
        parser.error(str(error))

if __name__ == '__main__':
    raise SystemExit(main())
