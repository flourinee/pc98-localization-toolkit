# SPDX-License-Identifier: GPL-2.0-only
"""Offline relocation and declared-byte audits. This module never patches a file."""
from __future__ import annotations
import json
from ne_format import NEError, span, u16, sha


SOURCE_TYPES = {0: ('low-byte', 1), 2: ('selector', 2), 3: ('pointer16:16', 4),
                5: ('offset16', 2), 11: ('pointer16:32', 6), 13: ('offset32', 4)}
MANIFEST_FORMAT = 'pc98-ne-patch-audit-v1'


def layout_findings(image):
    """Identify physical aliases which cannot be independently audited as ordinary segments."""
    findings, segments = [], []
    for s in image.segments:
        if s['file_offset'] is None or s['iterated']:
            continue
        start = s['file_offset']
        end = start + s['declared_bytes']
        if s['flags'] & 0x100:
            end += 2 + 8 * len(s['relocations'])
        segments.append((start, end, s['segment']))
    segment_spans = {(a, b) for a, b, _ in segments}
    metadata = [x for x in image.protected if x not in segment_spans]
    for i, (a, b, number) in enumerate(segments):
        if any(max(a, c) < min(b, d) for c, d in metadata):
            findings.append({'code': 'segment-overlaps-metadata', 'segment': number})
        for c, d, other in segments[i + 1:]:
            if max(a, c) < min(b, d):
                findings.append({'code': 'overlapping-segments', 'segments': [number, other]})
        for r in image.resources:
            if max(a, r['file_offset']) < min(b, r['file_offset'] + r['bytes']):
                findings.append({'code': 'segment-overlaps-resource', 'segment': number,
                                 'resource_key': r['key']})
    return findings


def _target(image, record, source_type, modules, entries):
    kind, a, b = record['target_kind'], record['target1'], record['target2']
    if kind == 0:
        if a > 255:
            raise NEError('nonzero reserved byte in internal target')
        if a == 255:
            entry = entries.get(b)
            if entry is None:
                raise NEError('internal target refers to an absent entry ordinal')
            number, offset = entry['segment'], entry['offset']
            target = {'kind': 'internal-entry', 'ordinal': b, 'segment': number,
                      'offset': None if source_type == 2 else offset}
        else:
            number, offset = a, b
            target = {'kind': 'internal-segment', 'segment': number,
                      'offset': None if source_type == 2 else offset}
        if not 1 <= number <= len(image.segments):
            raise NEError('internal target refers to an absent segment')
        segment = image.segments[number - 1]
        extent = max(segment['declared_bytes'], segment['minimum_allocation'])
        # Selector-only relocations do not consume the target offset word.
        if source_type != 2 and offset >= extent:
            raise NEError('internal target offset exceeds segment allocation')
        return target
    if kind not in (1, 2):
        raise NEError('OS fixup requires a platform-specific adapter')
    module = modules.get(a)
    if module is None or not module['raw_hex']:
        raise NEError('import refers to an absent/empty module')
    target = {'kind': 'import-ordinal' if kind == 1 else 'import-name',
              'module_raw_hex': module['raw_hex']}
    if kind == 1:
        if b == 0:
            raise NEError('import ordinal must be nonzero')
        target['ordinal'] = b
    else:
        names = image.relative(image.header['import_names_offset'])
        raw, _ = image.pascal(names + b, image.table_limit(names))
        if not raw or b'\0' in raw:
            raise NEError('empty or NUL-containing imported symbol name')
        target['name_raw_hex'] = raw.hex()
    return target


def relocation_semantic(site):
    return {k: site[k] for k in ('source_type', 'additive', 'target', 'addend_hex')}


def audit_relocations(image):
    if not image.windows:
        raise NEError('relocation audit requires a Windows NE target')
    errors, unsupported, sites = [], layout_findings(image), []
    modules = {m['module_index']: m for m in image.modules}
    entries = {e['ordinal']: e for e in image.entries}
    for segment in image.segments:
        number = segment['segment']
        if segment['iterated']:
            unsupported.append({'code': 'iterated-segment', 'segment': number})
            continue
        if segment['file_offset'] is None:
            if segment['flags'] & 0x100:
                unsupported.append({'code': 'unbacked-segment-with-relocations', 'segment': number})
            continue
        # A chain link occupies two file bytes, even for a low-byte destination.
        occupied: dict[int, int] = {}
        for index, record in enumerate(segment['relocations']):
            context = {'segment': number, 'record_index': index,
                       'source_offset': record['source_offset']}
            source_type, flags = record['source_type'], record['flags']
            if source_type not in SOURCE_TYPES or flags & ~7:
                unsupported.append({**context, 'code': 'unknown-relocation-type-or-flags',
                                    'source_type': source_type, 'flags': flags})
                continue
            if record['target_kind'] == 3:
                unsupported.append({**context, 'code': 'os-fixup'})
                continue
            try:
                target = _target(image, record, source_type, modules, entries)
            except NEError as exc:
                errors.append({**context, 'code': 'invalid-target', 'detail': str(exc)})
                continue
            label, width = SOURCE_TYPES[source_type]
            additive = bool(flags & 4)
            source, seen = record['source_offset'], set()
            if not additive and source == 0xffff:
                errors.append({**context, 'code': 'empty-chain'})
                continue
            while True:
                if source in seen:
                    errors.append({**context, 'code': 'chain-cycle', 'source_offset': source})
                    break
                seen.add(source)
                storage_width = width if additive else max(width, 2)
                if source + storage_width > segment['declared_bytes']:
                    errors.append({**context, 'code': 'source-out-of-bounds',
                                   'source_offset': source, 'storage_bytes': storage_width})
                    break
                overlap = next((p for p in range(source, source + storage_width) if p in occupied), None)
                if overlap is not None:
                    errors.append({**context, 'code': 'duplicate-or-overlapping-source',
                                   'source_offset': source, 'other_record_index': occupied[overlap]})
                    break
                for p in range(source, source + storage_width):
                    occupied[p] = index
                at = segment['file_offset'] + source
                sites.append({**context, 'id': f'seg-{number}:offset-{source:04x}',
                              'source_offset': source, 'file_offset': at,
                              'source_type': source_type, 'source_type_name': label, 'width': width,
                              'additive': additive, 'target': target,
                              'addend_hex': span(image.data, at, width).hex() if additive else None,
                              'record_raw_hex': record['raw_hex']})
                if additive:
                    break
                source = u16(image.data, at)
                if source == 0xffff:
                    break
    return {'format': 'pc98-ne-relocation-audit-v1', 'source_sha256': sha(image.data),
            'source_bytes': len(image.data), 'ok': not errors and not unsupported,
            'complete': not errors and not unsupported, 'sites': sites,
            'errors': errors, 'unsupported': unsupported,
            'scope': 'file-structure-and-symbolic-targets', 'runtime_verified': False,
            'import_exports_verified': False}


def load_patch_manifest(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise NEError('duplicate manifest key: ' + key)
            result[key] = value
        return result
    def invalid_constant(value):
        raise NEError('non-finite JSON value: ' + value)
    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid_constant)


def _keys(value, expected, description):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise NEError('unexpected/missing fields in ' + description)


def _integer(value, description):
    if type(value) is not int or value < 0:
        raise NEError(description + ' must be a nonnegative integer')
    return value


def _hex(value, description):
    if not isinstance(value, str):
        raise NEError(description + ' must be hex text')
    try:
        return bytes.fromhex(value)
    except ValueError as exc:
        raise NEError(description + ' is not valid hex') from exc


def _reason(value):
    if not isinstance(value, str) or not value.strip():
        raise NEError('each declared change needs a nonempty reason')


def _semantic(value):
    if value is None:
        return
    _keys(value, ('source_type', 'additive', 'target', 'addend_hex'), 'relocation semantic')
    if type(value['source_type']) is not int or value['source_type'] not in SOURCE_TYPES:
        raise NEError('unknown source_type in relocation declaration')
    if type(value['additive']) is not bool:
        raise NEError('additive must be boolean')
    target = value['target']
    if not isinstance(target, dict):
        raise NEError('relocation target must be an object')
    schemas = {'internal-segment': ('kind', 'segment', 'offset'),
               'internal-entry': ('kind', 'ordinal', 'segment', 'offset'),
               'import-ordinal': ('kind', 'module_raw_hex', 'ordinal'),
               'import-name': ('kind', 'module_raw_hex', 'name_raw_hex')}
    if target.get('kind') not in schemas:
        raise NEError('unsupported target kind in declaration')
    _keys(target, schemas[target['kind']], 'relocation target')
    for key in ('segment', 'ordinal'):
        if key in target and not 1 <= _integer(target[key], key) <= 65535:
            raise NEError(key + ' outside NE range')
    if 'offset' in target:
        if value['source_type'] == 2:
            if target['offset'] is not None:
                raise NEError('selector-only target offset must be null')
        elif _integer(target['offset'], 'offset') > 65535:
            raise NEError('target offset outside NE range')
    for key in ('module_raw_hex', 'name_raw_hex'):
        if key in target:
            raw = _hex(target[key], key)
            if not raw or b'\0' in raw or raw.hex() != target[key]:
                raise NEError(key + ' must be nonempty canonical lowercase hex without NUL')
    if value['additive']:
        raw = _hex(value['addend_hex'], 'addend_hex')
        if len(raw) != SOURCE_TYPES[value['source_type']][1] or raw.hex() != value['addend_hex']:
            raise NEError('addend width/representation does not match source_type')
    elif value['addend_hex'] is not None:
        raise NEError('chained relocation addend must be null')


def _difference_ranges(a, b):
    ranges: list[dict[str, int]] = []
    count, start = 0, None
    size = max(len(a), len(b))
    for i in range(size):
        different = i >= len(a) or i >= len(b) or a[i] != b[i]
        if different and start is None:
            start = i
        if start is not None and (not different or i == size - 1):
            end = i + 1 if different else i
            count += 1
            if len(ranges) < 100:
                ranges.append({'offset': start, 'bytes': end - start})
            start = None
    return {'ranges': ranges, 'range_count': count, 'ranges_omitted': max(0, count - len(ranges))}


def audit_patch(original, patched, manifest):
    """Check an exact, reviewable declaration; ABI and behavior are always separate."""
    _keys(manifest, ('format', 'source_sha256', 'patched_sha256', 'byte_changes',
                     'relocation_changes'), 'patch manifest')
    if manifest['format'] != MANIFEST_FORMAT:
        raise NEError('unsupported patch manifest format')
    if (manifest['source_sha256'] != sha(original.data) or
            manifest['patched_sha256'] != sha(patched.data)):
        raise NEError('source/patched hash does not match manifest')
    if not isinstance(manifest['byte_changes'], list) or not isinstance(manifest['relocation_changes'], list):
        raise NEError('change declarations must be arrays')
    rebuilt = bytearray(original.data)
    previous_end, previous_start = 0, -1
    for i, change in enumerate(manifest['byte_changes']):
        _keys(change, ('offset', 'before_hex', 'after_hex', 'reason'), 'byte change')
        _reason(change['reason'])
        start = _integer(change['offset'], 'offset')
        before, after = _hex(change['before_hex'], 'before_hex'), _hex(change['after_hex'], 'after_hex')
        if before == after or start < previous_end or start <= previous_start:
            raise NEError('byte declarations must be sorted, disjoint and nonempty changes')
        if (start + len(before) > len(original.data) or start + len(after) > len(patched.data) or
                original.data[start:start + len(before)] != before or patched.data[start:start + len(after)] != after):
            raise NEError('declared byte preimage/postimage differs or exceeds file bounds')
        if len(before) != len(after):
            if (i != len(manifest['byte_changes']) - 1 or
                    start != min(len(original.data), len(patched.data)) or
                    start + len(before) != len(original.data) or
                    start + len(after) != len(patched.data) or before and after):
                raise NEError('length change is only supported as a final EOF append/removal')
        rebuilt[start:start + len(before)] = after
        previous_end, previous_start = start + max(len(before), len(after)), start
    byte_match = bytes(rebuilt) == patched.data
    before_audit, after_audit = audit_relocations(original), audit_relocations(patched)
    before_sites = {(s['segment'], s['source_offset']): relocation_semantic(s) for s in before_audit['sites']}
    after_sites = {(s['segment'], s['source_offset']): relocation_semantic(s) for s in after_audit['sites']}
    actual = {key: {'before': before_sites.get(key), 'after': after_sites.get(key)}
              for key in before_sites.keys() | after_sites.keys() if before_sites.get(key) != after_sites.get(key)}
    declared = {}
    for change in manifest['relocation_changes']:
        _keys(change, ('segment', 'source_offset', 'before', 'after', 'reason'), 'relocation change')
        _reason(change['reason'])
        key = (_integer(change['segment'], 'segment'), _integer(change['source_offset'], 'source_offset'))
        if key[0] < 1 or key[0] > 65535 or key[1] > 65535 or key in declared:
            raise NEError('invalid/duplicate relocation declaration location')
        _semantic(change['before']); _semantic(change['after'])
        if change['before'] == change['after']:
            raise NEError('relocation declaration does not describe a semantic change')
        declared[key] = {'before': change['before'], 'after': change['after']}
    mismatches = [{'segment': k[0], 'source_offset': k[1], 'actual': actual.get(k), 'declared': declared.get(k)}
                  for k in sorted(actual.keys() | declared.keys()) if actual.get(k) != declared.get(k)]
    errors = []
    if not byte_match:
        errors.append('undeclared-byte-changes')
    if mismatches:
        errors.append('undeclared-or-incorrect-relocation-changes')
    if not before_audit['ok'] or not after_audit['ok']:
        errors.append('relocation-audit-incomplete-or-invalid')
    return {'format': 'pc98-ne-patch-audit-report-v1', 'ok': not errors,
            'scope': 'declared-bytes-and-relocation-semantics-only',
            'source_sha256': sha(original.data), 'patched_sha256': sha(patched.data),
            'manifest_sha256': sha(json.dumps(manifest, sort_keys=True, ensure_ascii=False,
                                               separators=(',', ':')).encode('utf-8')),
            'no_edit_identity': original.data == patched.data,
            'declared_byte_changes': len(manifest['byte_changes']), 'all_byte_changes_declared': byte_match,
            'undeclared_bytes': _difference_ranges(rebuilt, patched.data),
            'relocation_change_count': len(actual), 'relocation_mismatches': mismatches,
            'relocations_outside_declared_changes_preserved': not mismatches and before_audit['ok'] and after_audit['ok'],
            'before_relocations': before_audit, 'after_relocations': after_audit, 'errors': errors,
            'abi_review': {'status': 'not-verified', 'requires': ['near/far call and return widths',
                          'argument widths/order and stack cleanup', 'register/DS preservation and reentrancy'],
                          'note': 'Byte declarations and valid fixups are not disassembly or ABI evidence.'},
            'runtime_verified': False}
