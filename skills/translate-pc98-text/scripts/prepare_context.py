#!/usr/bin/env python3
"""Prepare complete scene batches with only confirmed branch and consumer context."""
import argparse
from typing import Any
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'build-pc98-text-toolchain' / 'scripts'))
from text_manifest import load, effective_records, digest, read_json, atomic_json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args

def prepare(data, overrides=()):
    rows = effective_records(data, overrides)
    by_id = {r['id']: r for r in rows}
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row['scope'] == 'editable':
            group = row.get('scene') or 'file:' + row['file']
            groups.setdefault(group, []).append(row)
    edges = data.get('context', {}).get('edges', [])
    for edge in edges:
        if edge.get('confirmed') is True and (edge.get('from_id') not in by_id or edge.get('to_id') not in by_id):
            raise ValueError('confirmed branch references missing text')
    batches = []
    for group, members in groups.items():
        ids = {r['id'] for r in members}
        confirmed = [e for e in edges if e.get('confirmed') is True and e.get('from_id') in ids]
        targets = {e['to_id'] for e in confirmed} - ids
        rendered = []
        for row in members:
            rendered.append({**row, 'speaker_unresolved': not bool(row.get('speaker')),
                             'source_sha256': digest(row['original_text'].encode('utf-8')),
                             'draft_sha256': digest(row['translation_draft'].encode('utf-8')),
                             'final_sha256': digest(row['translation_final'].encode('utf-8')),
                             'effective_translation_sha256': digest(row['effective_text'].encode('utf-8')),
                             'translation_sha256': digest(row['effective_text'].encode('utf-8')),
                             'translation_fingerprint_scope': 'effective value, including original fallback when final is empty'})
        batches.append({'scene': group, 'rows': rendered, 'confirmed_branches': confirmed, 'branch_target_context': [by_id[k] for k in sorted(targets)], 'unconfirmed_branches': [e for e in edges if e.get('from_id') in ids and e.get('confirmed') is not True]})
    return {'format': 'pc98-context-batches-v1', 'adapter_id': data['adapter_id'], 'batches': batches, 'scope_note': 'Scenes are not split by fixed row counts. Branch targets are context, not an asserted execution order.'}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--overrides', type=Path, action='append', default=[])
    p.add_argument('--out', type=Path, required=True)
    a = configured_args(p, "translate-pc98-text", "prepare_context.py")
    try:
        if a.out.exists():
            raise FileExistsError('use a new context output path')
        report = prepare(load(a.manifest), a.overrides)
        report['manifest_sha256'] = digest(a.manifest.read_bytes())
        atomic_json(a.out, report)
        print(f"prepared {len(report['batches'])} complete scenes")
    except Exception as e:
        p.error(str(e))
if __name__ == '__main__':
    main()
