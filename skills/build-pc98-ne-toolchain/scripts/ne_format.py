# SPDX-License-Identifier: GPL-2.0-only
"""Bounded Windows NE inspection and conservative RT_STRING reconstruction."""
from __future__ import annotations
import codecs
import hashlib
import json
import struct
from typing import Any


class NEError(ValueError):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def span(data, offset, size, limit=None):
    limit = len(data) if limit is None else min(limit, len(data))
    if offset < 0 or size < 0 or offset + size > limit:
        raise NEError(f"out-of-bounds span at 0x{offset:X}, size {size}")
    return data[offset:offset + size]


def u16(data, offset):
    return struct.unpack('<H', span(data, offset, 2))[0]


def u32(data, offset):
    return struct.unpack('<I', span(data, offset, 4))[0]


def identify(data):
    result = {'kind': 'unknown', 'bytes': len(data), 'sha256': sha(data)}
    if data[:2] != b'MZ':
        return result
    result['kind'] = 'dos-mz'
    if len(data) < 64:
        return result
    offset = u32(data, 0x3C)
    if offset < 64 or offset + 2 > len(data):
        return result
    signature = data[offset:offset + 4]
    kind = {'NE': 'ne', 'LE': 'le', 'LX': 'lx'}.get(signature[:2].decode('ascii', 'replace'))
    if signature == b'PE\0\0':
        kind = 'pe'
    if kind:
        result.update(kind=kind, secondary_header_offset=offset)
    return result


def name_value(raw):
    result = {'raw_hex': raw.hex()}
    try:
        result['ascii'] = raw.decode('ascii')
    except UnicodeDecodeError:
        pass
    return result


class NEImage:
    def __init__(self, data):
        self.data = bytes(data)
        self.identity = identify(data)
        if self.identity['kind'] != 'ne':
            raise NEError('input is not an MZ/NE executable')
        self.base = self.identity['secondary_header_offset']
        h = span(data, self.base, 64)
        self.header = {name: u16(h, offset) for name, offset in {
            'entry_offset': 4, 'entry_bytes': 6, 'flags': 12, 'auto_data_segment': 14,
            'heap_bytes': 16, 'stack_bytes': 18, 'initial_ip': 20, 'initial_cs_segment': 22,
            'initial_sp': 24, 'initial_ss_segment': 26, 'segment_count': 28,
            'module_count': 30, 'nonresident_bytes': 32, 'segment_table_offset': 34,
            'resource_table_offset': 36, 'resident_names_offset': 38,
            'module_table_offset': 40, 'import_names_offset': 42,
            'movable_entry_count': 48, 'segment_alignment_shift_raw': 50,
            'resource_segment_count': 52, 'expected_windows_version': 62}.items()}
        self.header.update(checksum=u32(h, 8), nonresident_file_offset=u32(h, 44),
                           target_os=h[54], other_flags=h[55])
        self.windows = h[54] in (2, 4)
        self.warnings = []
        self.protected = [(0, self.base + 64)]
        self.resources: list[dict[str, Any]] = []
        self.segments = self._segments()
        self.resources = self._resources() if self.windows else []
        if not self.windows:
            self.warnings.append('Windows resource interpretation disabled for this target OS')
        self.modules = self._modules()
        self.entries = self._entries()
        self.resident_names = self._names(self.header['resident_names_offset'], False)
        self.nonresident_names = self._names(self.header['nonresident_file_offset'], True)

    def relative(self, offset, size=0):
        if offset < 64:
            raise NEError('table overlaps NE header or has a missing offset')
        absolute = self.base + offset
        span(self.data, absolute, size)
        return absolute

    def table_limit(self, start):
        candidates = [len(self.data)]
        for key in ('entry_offset', 'segment_table_offset', 'resource_table_offset',
                    'resident_names_offset', 'module_table_offset', 'import_names_offset'):
            rel = self.header[key]
            if rel:
                candidates.append(self.base + rel)
        if self.header['nonresident_file_offset']:
            candidates.append(self.header['nonresident_file_offset'])
        candidates += [s['file_offset'] for s in self.segments if s['file_offset'] is not None]
        candidates += [r['file_offset'] for r in self.resources]
        return min(x for x in candidates if x > start)

    def pascal(self, at, limit):
        n = span(self.data, at, 1, limit)[0]
        return span(self.data, at + 1, n, limit), at + 1 + n

    def _segments(self):
        count = self.header['segment_count']
        if not count:
            return []
        shift = self.header['segment_alignment_shift_raw'] or 9
        if shift > 16:
            raise NEError('unsupported segment alignment')
        start = self.relative(self.header['segment_table_offset'], count * 8)
        self.protected.append((start, start + count * 8))
        result = []
        for i in range(count):
            at = start + 8 * i
            sector, size, flags, allocation = struct.unpack('<4H', span(self.data, at, 8))
            size = size or 65536
            offset = sector << shift if sector else None
            item = {'segment': i + 1, 'file_offset': offset, 'declared_bytes': size,
                    'flags': flags, 'minimum_allocation': allocation or 65536,
                    'iterated': bool(flags & 8), 'relocations': []}
            if offset is not None and flags & 8:
                span(self.data, offset, 1)
                self.warnings.append(f'iterated segment {i+1}: physical extent and fixups unresolved')
            elif offset is not None:
                span(self.data, offset, size)
                end = offset + size
                if flags & 0x100:
                    fixups = u16(self.data, end)
                    span(self.data, end + 2, fixups * 8)
                    for j in range(fixups):
                        raw = span(self.data, end + 2 + j * 8, 8)
                        source_type, rflags, source, target1, target2 = struct.unpack('<BBHHH', raw)
                        item['relocations'].append({'source_type': source_type, 'flags': rflags,
                            'source_offset': source, 'target_kind': rflags & 3,
                            'target1': target1, 'target2': target2, 'raw_hex': raw.hex()})
                    end += 2 + fixups * 8
                self.protected.append((offset, end))
                item['payload_sha256'] = sha(self.data[offset:offset + size])
            result.append(item)
        return result

    def _resources(self):
        rel = self.header['resource_table_offset']
        if not rel or rel == self.header['resident_names_offset']:
            self.resource_shift = 0
            return []
        start = self.relative(rel, 2)
        limit = self.table_limit(start)
        shift = u16(self.data, start)
        if shift > 16:
            raise NEError('unsupported resource alignment')
        self.resource_shift = shift
        pos = start + 2
        result = []
        while True:
            type_id = struct.unpack('<H', span(self.data, pos, 2, limit))[0]
            pos += 2
            if not type_id:
                break
            count, reserved = struct.unpack('<HI', span(self.data, pos, 6, limit))
            pos += 6
            span(self.data, pos, count * 12, limit)
            for _ in range(count):
                off, length, flags, rid, handle, usage = struct.unpack('<6H', self.data[pos:pos + 12])
                size, absolute = length << shift, off << shift
                payload = span(self.data, absolute, size)
                result.append({'key': f'entry-{pos:08x}', 'entry_file_offset': pos,
                    'type_raw': type_id, 'id_raw': rid, 'flags': flags,
                    'handle': handle, 'usage': usage, 'type_reserved': reserved,
                    'file_offset': absolute, 'bytes': size, 'sha256': sha(payload)})
                pos += 12
        names_start = pos
        def identifier(value):
            nonlocal pos
            if value & 0x8000:
                return value & 0x7FFF
            at = start + value
            if at < names_start:
                raise NEError('named resource points into structural records')
            raw, end = self.pascal(at, limit)
            pos = max(pos, end)
            return name_value(raw)
        for r in result:
            r['type'] = identifier(r['type_raw'])
            r['id'] = identifier(r['id_raw'])
        self.protected.append((start, pos))
        for i, r in enumerate(result):
            a, b = r['file_offset'], r['file_offset'] + r['bytes']
            r['overlapping_resources'] = [x['key'] for j, x in enumerate(result) if j != i
                and max(a, x['file_offset']) < min(b, x['file_offset'] + x['bytes'])]
        return result

    def _modules(self):
        count = self.header['module_count']
        if not count:
            return []
        start = self.relative(self.header['module_table_offset'], 2 * count)
        names = self.relative(self.header['import_names_offset'])
        limit = self.table_limit(names)
        self.protected.extend([(start, start + 2 * count), (names, limit)])
        result = []
        for i in range(count):
            offset = u16(self.data, start + 2 * i)
            raw, _ = self.pascal(names + offset, limit)
            result.append({'module_index': i + 1, 'name_offset': offset, **name_value(raw)})
        return result

    def _entries(self):
        size = self.header['entry_bytes']
        if not size:
            return []
        start = self.relative(self.header['entry_offset'], size)
        end = start + size
        self.protected.append((start, end))
        result: list[dict[str, Any]] = []
        pos, ordinal = start, 1
        while pos < end:
            count = self.data[pos]
            pos += 1
            if not count:
                return result
            segment = span(self.data, pos, 1, end)[0]
            pos += 1
            if not segment:
                ordinal += count
                continue
            for _ in range(count):
                raw = span(self.data, pos, 6 if segment == 255 else 3, end)
                if segment == 255:
                    actual, offset = raw[3], u16(raw, 4)
                else:
                    actual, offset = segment, u16(raw, 1)
                if not 1 <= actual <= self.header['segment_count']:
                    raise NEError('entry refers to an absent segment')
                result.append({'ordinal': ordinal, 'segment': actual, 'offset': offset,
                               'flags': raw[0], 'movable': segment == 255, 'raw_hex': raw.hex()})
                pos += len(raw)
                ordinal += 1
        raise NEError('entry table has no terminator')

    def _names(self, value, absolute):
        if not value:
            return []
        start = value if absolute else self.relative(value)
        limit = start + self.header['nonresident_bytes'] if absolute else self.table_limit(start)
        span(self.data, start, max(1, limit - start))
        result: list[dict[str, Any]] = []
        pos = start
        while pos < limit:
            raw, pos = self.pascal(pos, limit)
            if not raw:
                self.protected.append((start, pos))
                return result
            ordinal = struct.unpack('<H', span(self.data, pos, 2, limit))[0]
            pos += 2
            result.append({'ordinal': ordinal, **name_value(raw)})
        raise NEError('name table has no terminator')

    def payload(self, resource):
        return span(self.data, resource['file_offset'], resource['bytes'])

    def info(self):
        return {**self.identity, 'header': self.header, 'windows_resource_layout': self.windows,
            'resource_alignment_shift': getattr(self, 'resource_shift', None),
            'segments': self.segments, 'resources': self.resources, 'modules': self.modules,
            'entries': self.entries, 'resident_names': self.resident_names,
            'nonresident_names': self.nonresident_names, 'warnings': self.warnings,
            'runtime_verified': False, 'platform_confirmed_by_header': False}


def string_block(payload):
    strings, pos = [], 0
    for _ in range(16):
        n = span(payload, pos, 1)[0]
        pos += 1
        strings.append(span(payload, pos, n))
        pos += n
    return strings, pos


def export_strings(image, encoding):
    if not image.windows:
        raise NEError('Windows RT_STRING requires target OS 2 or 4')
    if not encoding:
        raise NEError('source encoding must be explicitly selected')
    codecs.lookup(encoding)
    rows = []
    for r in image.resources:
        if r['type'] != 6:
            continue
        if isinstance(r['id'], int) and not 1 <= r['id'] <= 4096:
            raise NEError('STRINGTABLE block ID outside 16-bit string-ID domain')
        strings, _ = string_block(image.payload(r))
        for slot, raw in enumerate(strings):
            rows.append({'id': f'{r["key"]}:slot-{slot:02d}', 'resource_key': r['key'], 'slot': slot,
                'string_id': (r['id'] - 1) * 16 + slot if isinstance(r['id'], int) else None,
                'raw_hex': raw.hex(), 'source_sha256': sha(raw),
                'original_text': raw.decode(encoding, 'strict'), 'translation': None, 'clear': False})
    result = {'format': 'pc98-ne-strings-v1', 'source_sha256': image.identity['sha256'],
              'source_bytes': len(image.data), 'source_encoding': encoding, 'rows': rows}
    result['source_view_sha256'] = sha(json.dumps(result, ensure_ascii=False, sort_keys=True,
                                                separators=(',', ':')).encode('utf-8'))
    return result


def rebuild_strings(image, manifest, target_encoding=None, allocation='in-place'):
    if not isinstance(manifest, dict) or manifest.get('format') != 'pc98-ne-strings-v1':
        raise NEError('unsupported string manifest')
    if manifest.get('source_sha256') != image.identity['sha256'] or manifest.get('source_bytes') != len(image.data):
        raise NEError('source file identity mismatch')
    original = export_strings(image, manifest.get('source_encoding'))
    if manifest.get('source_view_sha256') != original['source_view_sha256']:
        raise NEError('source encoding/view fingerprint changed; re-export from the original')
    expected = {r['id']: r for r in original['rows']}
    supplied = manifest.get('rows')
    if not isinstance(supplied, list) or len(supplied) != len(expected):
        raise NEError('complete string row set is required')
    edits: dict[str, dict[int, bytes]] = {}
    seen: set[str] = set()
    target_encoding = target_encoding or manifest['source_encoding']
    codecs.lookup(target_encoding)
    for row in supplied:
        if not isinstance(row, dict) or row.get('id') not in expected or row['id'] in seen:
            raise NEError('unknown/duplicate string row')
        rid = row['id']; seen.add(rid); base = expected[rid]
        for key in ('resource_key', 'slot', 'string_id', 'raw_hex', 'source_sha256', 'original_text'):
            if row.get(key) != base[key]:
                raise NEError(f'changed immutable source field: {rid}/{key}')
        value = row.get('translation')
        clear = row.get('clear', False)
        if type(clear) is not bool or value is not None and not isinstance(value, str):
            raise NEError('translation must be text/null; clear must be boolean')
        if clear and value not in ('', None):
            raise NEError('clear conflicts with a nonempty translation')
        if clear:
            encoded = b''
        elif value in ('', None):
            encoded = bytes.fromhex(base['raw_hex'])
        else:
            encoded = value.encode(target_encoding, 'strict')
        if len(encoded) > 255:
            raise NEError(f'encoded string exceeds 255 bytes: {rid}')
        if encoded != bytes.fromhex(base['raw_hex']):
            edits.setdefault(base['resource_key'], {})[base['slot']] = encoded
    if allocation not in ('in-place', 'append'):
        raise NEError('unknown allocation policy')
    if not edits:
        return image.data, {'ok': True, 'no_edit_identity': True, 'changed_resources': [], 'growth': 0, 'runtime_verified': False}
    if image.header['checksum']:
        raise NEError('nonzero NE checksum requires a verified checksum adapter')
    if any(s['iterated'] for s in image.segments):
        raise NEError('iterated segment extents require a project adapter before rebuilding')
    result = bytearray(image.data); changes = []; expected_payloads = {}
    unit = 1 << image.resource_shift
    for resource in image.resources:
        key = resource['key']
        if key not in edits:
            continue
        if resource['overlapping_resources']:
            raise NEError('editing aliased/overlapping resources requires a project adapter')
        start, size = resource['file_offset'], resource['bytes']
        if any(max(start, a) < min(start + size, b) for a, b in image.protected):
            raise NEError('resource overlaps segment, fixups or executable metadata')
        old = image.payload(resource); strings, parsed = string_block(old)
        for slot, encoded in edits[key].items():
            strings[slot] = encoded
        packed = b''.join(bytes([len(s)]) + s for s in strings)
        capacity = parsed
        while capacity < len(old) and old[capacity] == 0:
            capacity += 1
        if len(packed) <= capacity:
            new = packed + bytes(capacity - len(packed)) + old[capacity:]
            result[start:start + size] = new
            new_start = start
        else:
            if allocation != 'append':
                raise NEError(f'resource {key} exceeds verified original capacity; append was not selected')
            if capacity != len(old):
                raise NEError('nonzero trailing resource data prevents relocation')
            new_start = (len(result) + unit - 1) // unit * unit
            new_size = (len(packed) + unit - 1) // unit * unit
            if new_start // unit > 65535 or new_size // unit > 65535:
                raise NEError('resource offset/length cannot fit NE u16 alignment units')
            new = packed + bytes(new_size - len(packed))
            result.extend(bytes(new_start - len(result))); result.extend(new)
            struct.pack_into('<HH', result, resource['entry_file_offset'], new_start // unit, new_size // unit)
        expected_payloads[key] = new
        changes.append({'resource_key': key, 'old_offset': start, 'new_offset': new_start,
                        'old_bytes': size, 'new_bytes': len(new), 'strings_changed': sorted(edits[key])})
    output = bytes(result); verified = NEImage(output)
    if verified.header != image.header or verified.segments != image.segments or verified.entries != image.entries or verified.modules != image.modules:
        raise NEError('segment/entry/import metadata changed')
    if len(verified.resources) != len(image.resources):
        raise NEError('resource set changed')
    for old, new in zip(image.resources, verified.resources):
        for field in ('key', 'type_raw', 'id_raw', 'flags', 'handle', 'usage', 'type_reserved'):
            if old[field] != new[field]:
                raise NEError('resource identity/flags changed')
        wanted = expected_payloads.get(old['key'], image.payload(old))
        if verified.payload(new) != wanted:
            raise NEError('rebuilt resource readback differs')
    allowed = bytearray(len(image.data))
    for change in changes:
        if change['old_offset'] == change['new_offset']:
            start = change['old_offset']; allowed[start:start + change['old_bytes']] = b'\1' * change['old_bytes']
        else:
            r = next(x for x in image.resources if x['key'] == change['resource_key'])
            at = r['entry_file_offset']; allowed[at:at + 4] = b'\1' * 4
    if any(a != b and not allowed[i] for i, (a, b) in enumerate(zip(image.data, output))):
        raise NEError('undeclared original byte changed')
    return output, {'ok': True, 'no_edit_identity': False, 'changed_resources': changes,
        'growth': len(output) - len(image.data), 'unrelated_bytes_preserved': True,
        'segment_and_fixup_bytes_preserved': True, 'source_sha256': image.identity['sha256'],
        'output_sha256': sha(output), 'runtime_verified': False}
