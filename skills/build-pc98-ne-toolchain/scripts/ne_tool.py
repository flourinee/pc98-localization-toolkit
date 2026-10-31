#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inspect Windows NE resources, scan text candidates and audit declared patches offline."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import tempfile

from ne_format import NEError, NEImage, export_strings, identify, rebuild_strings, sha
from ne_audit import audit_patch, audit_relocations, load_patch_manifest
from ne_scan import scan_native_strings

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'pc98-runtime'))
from pc98_options import configured_args


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def fresh_write(path, data, source=None):
    path = Path(path)
    if source is not None and path.resolve() == Path(source).resolve():
        raise NEError('output cannot overwrite the original input')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)


def bounded_read(path, maximum):
    size = path.stat().st_size
    if maximum < 64 or size > maximum:
        raise NEError('input exceeds the selected file-size bound')
    with path.open('rb') as stream:
        data = stream.read(maximum + 1)
    if len(data) != size:
        raise NEError('input changed while reading or exceeds file-size bound')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('inspect', 'extract-resources', 'export-strings', 'rebuild-strings',
                 'scan-native-strings', 'audit-relocations', 'audit-patch'):
        p = sub.add_parser(name)
        p.add_argument('--input', type=Path, required=True)
        p.add_argument('--max-file-bytes', type=int, default=67108864)
        if name == 'extract-resources':
            p.add_argument('--out-dir', type=Path, required=True)
        else:
            p.add_argument('--output', type=Path, required=True)
        if name in ('export-strings', 'scan-native-strings'):
            p.add_argument('--encoding')
        if name == 'scan-native-strings':
            p.add_argument('--min-chars', type=int, default=2)
            p.add_argument('--max-candidates', type=int, default=100000)
        if name == 'audit-patch':
            p.add_argument('--patched', type=Path, required=True)
            p.add_argument('--manifest', type=Path, required=True)
        if name == 'rebuild-strings':
            p.add_argument('--manifest', type=Path, required=True)
            p.add_argument('--target-encoding')
            p.add_argument('--allocation', choices=('in-place', 'append'), default='in-place')
    a = configured_args(parser, 'build-pc98-ne-toolchain', 'ne_tool.py')
    try:
        data = bounded_read(a.input, a.max_file_bytes)
        identity = identify(data)
        if a.command == 'inspect':
            report = NEImage(data).info() if identity['kind'] == 'ne' else identity
            fresh_write(a.output, json_bytes(report), a.input)
            print(json.dumps({'kind': identity['kind'], 'output': str(a.output), 'runtime_executed': False}))
            return 0
        image = NEImage(data)
        if not image.windows:
            raise NEError('resource operations require a Windows NE target, not OS/2/unknown NE')
        if a.command in ('scan-native-strings', 'audit-relocations', 'audit-patch'):
            inputs = [(a.input, data)]
            if a.command == 'scan-native-strings':
                report = scan_native_strings(image, a.encoding, a.min_chars, a.max_candidates)
                successful = report['scan_completed']
            elif a.command == 'audit-relocations':
                report = audit_relocations(image)
                successful = report['ok']
            else:
                patched = bounded_read(a.patched, a.max_file_bytes)
                raw_manifest = bounded_read(a.manifest, a.max_file_bytes)
                inputs += [(a.patched, patched), (a.manifest, raw_manifest)]
                manifest = load_patch_manifest(raw_manifest.decode('utf-8-sig'))
                report = audit_patch(image, NEImage(patched), manifest)
                report['manifest_file_sha256'] = sha(raw_manifest)
                successful = report['ok']
            if a.output.resolve() in [p.resolve() for p, _ in inputs]:
                raise NEError('report cannot overwrite any input file')
            for path, snapshot in inputs:
                if bounded_read(path, a.max_file_bytes) != snapshot:
                    raise NEError('input changed during audit: ' + str(path))
            fresh_write(a.output, json_bytes(report), a.input)
            print(json.dumps({'command': a.command, 'output': str(a.output),
                              'scan_completed' if a.command == 'scan-native-strings' else 'ok': successful,
                              'runtime_verified': False}))
            return 0 if successful else 1
        elif a.command == 'export-strings':
            doc = export_strings(image, a.encoding)
            fresh_write(a.output, json_bytes(doc), a.input)
            print(json.dumps({'strings': len(doc['rows']), 'output': str(a.output)}))
        elif a.command == 'extract-resources':
            output = a.out_dir.resolve()
            if output.exists():
                raise NEError('resource output directory must be new')
            output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.ne-export-', dir=output.parent) as temp:
                stage = Path(temp) / 'resources'; stage.mkdir()
                records = []
                for i, r in enumerate(image.resources):
                    name = f'resource-{i:05d}.bin'
                    (stage / name).write_bytes(image.payload(r))
                    records.append({**r, 'exported_path': name})
                (stage / 'manifest.json').write_bytes(json_bytes({'format': 'pc98-ne-resources-v1',
                    'source_sha256': sha(data), 'source_bytes': len(data), 'resources': records}))
                if output.exists():
                    raise NEError('output directory appeared during export')
                stage.rename(output)
            print(json.dumps({'resources': len(records), 'out_dir': str(output)}))
        else:
            manifest = json.loads(a.manifest.read_text(encoding='utf-8-sig'))
            rebuilt, report = rebuild_strings(image, manifest, a.target_encoding, a.allocation)
            report_path = a.output.with_name(a.output.name + '.report.json')
            if a.output.exists() or report_path.exists() or a.output.resolve() in (a.input.resolve(), a.manifest.resolve()):
                raise NEError('output/report must be fresh and distinct from source inputs')
            if sha(a.input.read_bytes()) != sha(data):
                raise NEError('original changed during rebuild')
            fresh_write(a.output, rebuilt, a.input)
            fresh_write(report_path, json_bytes(report))
            print(json.dumps(report))
        return 0
    except (OSError, ValueError, TypeError, KeyError, LookupError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
