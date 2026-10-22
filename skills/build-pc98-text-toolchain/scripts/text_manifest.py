#!/usr/bin/env python3
"""Canonical PC-98 text manifest, validated CSV views, and explicit v1 migration."""
from __future__ import annotations
import argparse
import copy
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args, project_vcs_enabled

FORMAT = 'pc98-text-manifest-v2'
TRANSLATION_FIELDS = ('translation_draft', 'translation_second', 'translation_final')
LEGACY_EDITABLE = ('translation_draft', 'translation_final', 'notes')
EDITABLE = TRANSLATION_FIELDS + ('notes',)
FIXED = ('id', 'file', 'offset', 'length', 'raw_hex', 'codec', 'original_text', 'speaker', 'scene', 'scope', 'byte_limit')
FIELDS = FIXED + EDITABLE + ('source_fingerprint', 'translation_fingerprint')
MINIMAL_FIELDS = ('id', 'offset') + TRANSLATION_FIELDS
MINIMAL_FORMAT = 'pc98-minimal-text-view-v1'
SCOPES = {'editable', 'structural', 'resource_key', 'empty', 'out_of_scope'}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def fingerprint(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'))

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def safe_relative(value):
    path = PurePosixPath(str(value).replace('\\', '/'))
    if not path.parts or path.is_absolute() or '..' in path.parts or ':' in str(path):
        raise ValueError(f'unsafe relative path: {value!r}')
    return path.as_posix()

def source_file(root, name):
    root = Path(root).resolve()
    path = (root / safe_relative(name)).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f'source escapes root: {name}')
    return path

def atomic_json(path, data, *, expected=None, backup=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    if expected is not None and (not path.exists() or digest(path.read_bytes()) != expected):
        raise ValueError('manifest changed before write')
    temporary = path.with_name(path.name + '.tmp')
    if temporary.exists():
        raise FileExistsError(temporary)
    temporary.write_bytes(payload)
    try:
        if expected is not None:
            prior = path.read_bytes()
            if digest(prior) != expected:
                raise ValueError('manifest changed before replacement')
            if backup and not project_vcs_enabled(path):
                path.with_name(path.name + '.bak').write_bytes(prior)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()

def text_records(data):
    for entry in data['files']:
        for record in entry['records']:
            if record['kind'] == 'text':
                yield entry, record


def source_projection(data):
    """Immutable source identity; mutable translations/import history are excluded."""
    validate(data)
    source = copy.deepcopy(data)
    source.pop('translation_imports', None)
    source.setdefault('context', {})
    for _, record in text_records(source):
        for key in EDITABLE:
            record.pop(key, None)
    return source

def validate(data, source_root=None):
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        raise ValueError('expected pc98-text-manifest-v2; migrate legacy data explicitly')
    if not isinstance(data.get('adapter_id'), str) or data['adapter_id'] in ('', 'unknown'):
        raise ValueError('a verified adapter_id is required')
    if not isinstance(data.get('files'), list) or not data['files']:
        raise ValueError('files must be a nonempty list')
    files, ids = set(), set()
    for entry in data['files']:
        name = safe_relative(entry['file'])
        if name in files:
            raise ValueError(f'duplicate file: {name}')
        files.add(name)
        cursor, raw_file = 0, bytearray()
        if not isinstance(entry.get('records'), list):
            raise ValueError('records must be a list')
        for record in entry['records']:
            identifier = record.get('id')
            if not isinstance(identifier, str) or not identifier or identifier in ids:
                raise ValueError(f'missing/duplicate record id: {identifier}')
            ids.add(identifier)
            raw = bytes.fromhex(record['raw_hex'])
            if type(record['offset']) is not int or type(record['length']) is not int:
                raise ValueError(f'byte offset/length must be integers: {identifier}')
            if record['offset'] != cursor or record['length'] <= 0 or len(raw) != record['length']:
                raise ValueError(f'coverage gap/overlap or raw length mismatch: {identifier}')
            if not isinstance(record.get('kind'), str) or not record['kind']:
                raise ValueError(f'missing token kind: {identifier}')
            cursor += len(raw)
            raw_file.extend(raw)
            if record['kind'] == 'text':
                for field in ('original_text',) + LEGACY_EDITABLE:
                    if not isinstance(record.get(field), str):
                        raise ValueError(f'{identifier}: missing string {field}')
                if 'translation_second' in record and not isinstance(record['translation_second'], str):
                    raise ValueError(f'{identifier}: invalid second-pass text')
                scope = record.get('scope')
                if scope not in SCOPES or (scope != 'editable' and not record.get('scope_reason')):
                    raise ValueError(f'{identifier}: invalid scope/reason')
                if scope == 'empty' and record['original_text']:
                    raise ValueError(f'{identifier}: nonempty source has empty scope')
        if cursor != entry['size'] or digest(raw_file) != str(entry['sha256']).lower():
            raise ValueError(f'file coverage/hash mismatch: {name}')
        if source_root is not None and source_file(source_root, name).read_bytes() != raw_file:
            raise ValueError(f'original file differs: {name}')
    return data

def load(path, source_root=None):
    return validate(read_json(path), source_root)

def create(parser_data, source_root):
    data = copy.deepcopy(parser_data)
    data['format'] = FORMAT
    for entry in data['files']:
        entry['file'] = safe_relative(entry['file'])
        raw = source_file(source_root, entry['file']).read_bytes()
        if 'sha256' in entry and entry['sha256'] and str(entry['sha256']).lower() != digest(raw):
            raise ValueError('declared source hash differs')
        if 'size' in entry and entry['size'] != len(raw):
            raise ValueError('declared source size differs')
        entry.update(size=len(raw), sha256=digest(raw))
        for record in entry['records']:
            record.setdefault('id', f"{entry['file']}:0x{record['offset']:X}")
            if record['kind'] == 'text':
                for field in EDITABLE:
                    record.setdefault(field, '')
                record.setdefault('scope', 'editable' if record.get('original_text') else 'empty')
                if record['scope'] == 'empty':
                    record.setdefault('scope_reason', 'empty source')
    return validate(data, source_root)

def row_for(entry, record):
    row = {field: str(record.get(field, '')) for field in FIXED + EDITABLE}
    row.update(file=entry['file'], offset=f"0x{record['offset']:X}", length=str(record['length']))
    row['source_fingerprint'] = fingerprint({'file_sha256': entry['sha256'], 'record': {k: v for k, v in record.items() if k not in EDITABLE}})
    row['translation_fingerprint'] = fingerprint({k: record.get(k, '') for k in EDITABLE})
    return row

def minimal_identity_path(csv_path):
    return Path(str(csv_path) + '.identity.json')


def export_views(data, csv_path, controls_path, layout='full'):
    validate(data)
    if layout not in ('full', 'minimal'):
        raise ValueError('CSV layout must be full or minimal')
    outputs = [Path(csv_path).resolve(), Path(controls_path).resolve()]
    if layout == 'minimal':outputs.append(minimal_identity_path(csv_path).resolve())
    if len(set(outputs)) != len(outputs):raise ValueError('CSV, controls and identity sidecar must be distinct')
    views = [row_for(e, r) for e, r in text_records(data)]
    for path in (csv_path, controls_path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(csv_path).open('w', encoding='utf-8-sig', newline='') as handle:
        fields = MINIMAL_FIELDS if layout == 'minimal' else FIELDS
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row[key] for key in fields} for row in views)
    if layout == 'minimal':
        identity = {'format': MINIMAL_FORMAT, 'source_fingerprint': fingerprint(source_projection(data)),
                    'records': [{key: row[key] for key in ('id','offset','source_fingerprint','translation_fingerprint')} for row in views]}
        identity['fingerprint'] = fingerprint(identity)
        atomic_json(minimal_identity_path(csv_path), identity, backup=False)
    controls = {'format': 'pc98-controls-v1', 'adapter_id': data['adapter_id'], 'files': []}
    for entry in data['files']:
        controls['files'].append({**{k: entry[k] for k in ('file', 'size', 'sha256')}, 'records': [r for r in entry['records'] if r['kind'] != 'text']})
    atomic_json(controls_path, controls)

def import_view(data, csv_path, layout='full'):
    result = copy.deepcopy(validate(data))
    if layout not in ('full', 'minimal'):
        raise ValueError('CSV layout must be full or minimal')
    expected = {r['id']: (e, r) for e, r in text_records(result)}
    with Path(csv_path).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if len(reader.fieldnames or []) != len(set(reader.fieldnames or [])):
            raise ValueError('duplicate CSV columns')
        headers = set(reader.fieldnames or [])
        if layout == 'minimal' and headers != set(MINIMAL_FIELDS):
            raise ValueError('minimal CSV must contain exactly id, offset, draft, second and final')
        if layout == 'full' and set(FIELDS) - {'translation_second'} - headers:
            raise ValueError('not a complete fingerprinted CSV view')
        rows = list(reader)
        if any(None in row or any(v is None for v in row.values()) for row in rows):
            raise ValueError('CSV row width differs from header')
    frozen = {}
    if layout == 'minimal':
        identity = read_json(minimal_identity_path(csv_path))
        if identity.get('format') != MINIMAL_FORMAT or identity.get('fingerprint') != fingerprint({k:v for k,v in identity.items() if k != 'fingerprint'}):
            raise ValueError('minimal CSV identity sidecar is invalid')
        if identity.get('source_fingerprint') != fingerprint(source_projection(data)):
            raise ValueError('minimal CSV source/adapter/context is stale')
        frozen = {row['id']: row for row in identity['records']}
        if len(frozen) != len(identity['records']) or set(frozen) != set(expected):
            raise ValueError('minimal CSV identity set differs')
    seen = set()
    for row in rows:
        identifier = row['id']
        if identifier in seen or identifier not in expected:
            raise ValueError(f'duplicate/unknown id: {identifier}')
        seen.add(identifier)
        entry, record = expected[identifier]
        current = row_for(entry, record)
        if layout == 'minimal':
            if row['offset'] != frozen[identifier]['offset'] or any(frozen[identifier][key] != current[key] for key in ('offset','source_fingerprint','translation_fingerprint')):
                raise ValueError(f'changed identity or stale translation: {identifier}')
            edits = TRANSLATION_FIELDS
        else:
            if any(row[k] != current[k] for k in FIXED + ('source_fingerprint',)):
                raise ValueError(f'changed identity or stale translation: {identifier}')
            fingerprints = {current['translation_fingerprint']}
            if 'translation_second' not in headers and not record.get('translation_second'):
                fingerprints.add(fingerprint({key:record[key] for key in LEGACY_EDITABLE}))
            if row['translation_fingerprint'] not in fingerprints:
                raise ValueError(f'changed identity or stale translation: {identifier}')
            edits = tuple(key for key in EDITABLE if key in headers)
        if (record['scope'] != 'editable' or record.get('locked')) and any(row[k] != current[k] for k in edits):
            raise ValueError(f'locked/non-editable text: {identifier}')
        for field in edits:
            if row[field] is None:
                raise ValueError(f'truncated row: {identifier}')
            if field != 'translation_second' or row[field] or field in record:
                record[field] = row[field]
    if seen != set(expected):
        raise ValueError('CSV view ID set differs from manifest')
    return validate(result)

def effective_records(data, overrides=()):
    records = {r['id']: {**copy.deepcopy(r), 'file': e['file'], 'effective_text': r['translation_final'] or r['original_text'], 'effective_source': 'translation_final' if r['translation_final'] else 'original_text'} for e, r in text_records(validate(data))}
    for path in overrides:
        layer = read_json(path)
        items = layer.get('overrides') if isinstance(layer, dict) else layer
        if not isinstance(items, list):
            raise ValueError('override layer must contain an overrides list')
        seen = set()
        for item in items:
            identifier = item['id']
            if identifier in seen or identifier not in records:
                raise ValueError(f'duplicate/unknown override: {identifier}')
            seen.add(identifier)
            record = records[identifier]
            if item.get('source_sha256') != digest(record['original_text'].encode('utf-8')):
                raise ValueError(f'override source fingerprint mismatch: {identifier}')
            if item.get('expected_translation_sha256') != digest(record['effective_text'].encode('utf-8')):
                raise ValueError(f'override current translation fingerprint mismatch: {identifier}')
            if not isinstance(item.get('translation_final'), str):
                raise ValueError('override requires exact translation_final')
            record.update(translation_final=item['translation_final'], effective_text=item['translation_final'] or record['original_text'], effective_source=str(path))
    return list(records.values())

def migrate(old, csv_path, controls, source_root, first_field='translation_draft', final_field='translation_final'):
    if old.get('format') != 'pc98-stream-manifest-v1' or controls.get('format') != 'pc98-controls-v1':
        raise ValueError('expected legacy stream manifest and controls v1')
    if old.get('adapter_id') != controls.get('adapter_id'):
        raise ValueError('legacy adapter revisions disagree')
    with Path(csv_path).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        required = {'id', 'file', 'offset', 'length', 'raw_hex', 'original_text', first_field, final_field}
        if required - set(reader.fieldnames or []):
            raise ValueError('legacy CSV missing required or explicitly mapped columns')
        rows = list(reader)
    by_id = {r['id']: r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError('duplicate legacy CSV IDs')
    ctl = {e['file']: e for e in controls['files']}
    if len(ctl) != len(controls['files']) or set(ctl) != {e['file'] for e in old['files']}:
        raise ValueError('legacy controls file set differs')
    data, used = copy.deepcopy(old), set()
    for entry in data['files']:
        control = ctl[entry['file']]
        if any(entry.get(k) != control.get(k) for k in ('size', 'sha256')):
            raise ValueError('legacy control source identity differs')
        if [r for r in entry['records'] if r['kind'] != 'text'] != control['records']:
            raise ValueError('legacy controls differ from stream records')
        for record in entry['records']:
            if record['kind'] != 'text':
                continue
            row = by_id.get(record['id'])
            if row is None or row['file'] != entry['file'] or int(row['offset'], 0) != record['offset'] or int(row['length'], 0) != record['length']:
                raise ValueError('legacy row missing or identity differs')
            used.add(row['id'])
            record.update({k: row.get(k, '') for k in ('raw_hex', 'codec', 'original_text', 'speaker', 'scene', 'notes', 'byte_limit')})
            record.update(translation_draft=row[first_field], translation_final=row[final_field])
    if used != set(by_id):
        raise ValueError('unmatched legacy rows')
    return create(data, source_root)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('create'); p.add_argument('--input', type=Path, required=True); p.add_argument('--source-root', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    p = sub.add_parser('migrate'); p.add_argument('--manifest', type=Path, required=True); p.add_argument('--csv', type=Path, required=True); p.add_argument('--controls', type=Path, required=True); p.add_argument('--source-root', type=Path, required=True); p.add_argument('--first-field', default='translation_draft'); p.add_argument('--final-field', default='translation_final'); p.add_argument('--out', type=Path, required=True)
    p = sub.add_parser('export'); p.add_argument('--manifest', type=Path, required=True); p.add_argument('--csv', type=Path, required=True); p.add_argument('--controls', type=Path, required=True); p.add_argument('--csv-layout',choices=['full','minimal'],default='full')
    p = sub.add_parser('import'); p.add_argument('--manifest', type=Path, required=True); p.add_argument('--csv', type=Path, required=True); p.add_argument('--out', type=Path, required=True); p.add_argument('--csv-layout',choices=['full','minimal'],default='full')
    p = sub.add_parser('verify'); p.add_argument('--manifest', type=Path, required=True); p.add_argument('--source-root', type=Path)
    args = configured_args(parser, "build-pc98-text-toolchain", "text_manifest.py")
    try:
        if args.command == 'create':
            result = create(read_json(args.input), args.source_root)
        elif args.command == 'migrate':
            result = migrate(read_json(args.manifest), args.csv, read_json(args.controls), args.source_root, args.first_field, args.final_field)
        elif args.command == 'import':
            before = digest(args.manifest.read_bytes())
            result = import_view(load(args.manifest), args.csv, args.csv_layout)
        elif args.command == 'export':
            paths = [args.manifest, args.csv, args.controls] + ([minimal_identity_path(args.csv)] if args.csv_layout == 'minimal' else [])
            if len({p.resolve() for p in paths}) != len(paths):
                raise ValueError('manifest and views must be distinct paths')
            export_views(load(args.manifest), args.csv, args.controls, args.csv_layout)
            print('exported views'); return 0
        else:
            load(args.manifest, args.source_root); print('manifest_valid=ok'); return 0
        same = args.command == 'import' and args.out.resolve() == args.manifest.resolve()
        if args.out.exists() and not same:
            raise FileExistsError('use a new output path')
        atomic_json(args.out, result, expected=before if same else None,
                    backup=same and not args.pc98_options.get('enable_project_vcs', False))
        print(f'wrote {args.out}')
        return 0
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))

if __name__ == '__main__':
    raise SystemExit(main())
