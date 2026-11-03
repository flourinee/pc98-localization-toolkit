#!/usr/bin/env python3
"""Run terminology, mechanical and review-evidence checks without approving translations."""
import argparse
from typing import Any
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
SIBLINGS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SIBLINGS / 'build-pc98-text-toolchain' / 'scripts'))
from text_manifest import load, read_json, effective_records, atomic_json, digest
from terminology import audit_terms
from translation_context import audit_full_read
from audit_ops import validate_report as validate_op_report

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args, validate_review_options

def run_check(script, args):
    process = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(script), *map(str, args)], capture_output=True, text=True, encoding='utf-8')
    try:
        result = json.loads(process.stdout)
    except ValueError:
        result = {'ok': False, 'error': process.stderr.strip() or process.stdout.strip()}
    result['exit_code'] = process.returncode
    return result

def audit(manifest, terminology, ledger=None, *, overrides=(), font_map=None, placeholder_regex=None, max_total_bytes=None, encoding="shift_jis", translation_subagents=True, skip_second_pass_and_review=False, require_full_read=False, op_report=None, require_two_pass=False, require_independent_review=False):
    """Audit current delivery coverage; method evidence is required only by policy."""
    validate_review_options({'skip_second_pass_and_review': skip_second_pass_and_review,
                             'require_two_pass': require_two_pass, 'require_independent_review': require_independent_review,
                             'require_full_read': require_full_read})
    if not skip_second_pass_and_review and ledger is None:
        raise ValueError('review mode requires --ledger; select skip_second_pass_and_review for a mechanical-only audit')
    data = load(manifest)
    rows = effective_records(data, overrides)
    terms = audit_terms(read_json(terminology), rows)
    generic = SIBLINGS / 'localize-game-text-two-pass' / 'scripts'
    if placeholder_regex is None:
        sys.path.insert(0, str(generic))
        from audit_localization import DEFAULT_PLACEHOLDERS
        placeholder_regex = DEFAULT_PLACEHOLDERS
    with tempfile.TemporaryDirectory(prefix='pc98-audit-') as temp:
        root = Path(temp)
        fields = ('id','file','offset','length','original_text','translation_draft','translation_final','scope','scope_reason','byte_limit')
        for filename, selected in [('all.csv', rows), ('editable.csv', [r for r in rows if r['scope'] == 'editable'])]:
            with (root / filename).open('w', encoding='utf-8-sig', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                for row in selected:
                    projected = {key: row.get(key, '') for key in fields}
                    # An empty final cell must remain incomplete; a verified overlay is an explicit final value.
                    projected['translation_final'] = row['translation_final']
                    writer.writerow(projected)
        controls = {'files': [{'file': f['file'], 'records': [r for r in f['records'] if r['kind'] != 'text']} for f in data['files']]}
        atomic_json(root / 'controls.json', controls)
        args = ['--csv', root / 'editable.csv', '--controls', root / 'controls.json', '--first-field', 'translation_draft', '--final-field', 'translation_final', '--encoding', encoding]
        if font_map:
            args += ['--map', font_map]
        if placeholder_regex is not None:
            args += ['--placeholder-regex', placeholder_regex]
        if max_total_bytes is not None:
            args += ['--max-total-bytes', str(max_total_bytes)]
        if require_two_pass:
            args += ['--require-two-pass']
        mechanical = run_check(generic / 'audit_localization.py', args)
        review: dict[str, Any] = ({'status': 'skipped_by_request', 'coverage_complete': False, 'ok': False}
                  if skip_second_pass_and_review else
                  run_check(generic / 'audit_review_ledger.py', ['--csv', root / 'all.csv', '--ledger', ledger, '--require-complete'] + (['--require-two-pass'] if require_two_pass else [])))
        if 'inputs' in review and 'csv' in review['inputs']:
            projection = review['inputs']['csv']
            review['inputs']['csv'] = {'role': 'derived_effective_text', 'sha256': projection['sha256'],
                                      'source': 'manifest plus ordered overrides', 'fields': list(fields), 'rows': len(rows)}
        records = []
        if not skip_second_pass_and_review:
            raw_ledger = Path(ledger).read_text(encoding='utf-8-sig')
            try:
                records = json.loads(raw_ledger)
                records = records.get('reviews', []) if isinstance(records, dict) else records
            except ValueError:
                records = [json.loads(line) for line in raw_ledger.splitlines() if line.strip()]
        independent = {r.get('id'): bool(r.get('translation_agent') and r.get('review_agent') and r['translation_agent'] != r['review_agent']) for r in records}
        missing = [r['id'] for r in rows if r['scope'] == 'editable' and not independent.get(r['id'])]
    paths = [manifest, terminology, *overrides] + ([ledger] if not skip_second_pass_and_review else []) + ([font_map] if font_map else []) + ([op_report] if op_report else [])
    reviewed = not skip_second_pass_and_review and review.get('coverage_complete', False)
    full_read: dict[str, Any] = ({'ok': False, 'status': 'skipped_by_request', 'missing': [], 'invalid': []} if skip_second_pass_and_review else
                 audit_full_read(data, read_json(terminology), records, ledger))
    mechanical_ok = terms['ok'] and mechanical.get('ok', False)
    ops = validate_op_report(op_report, data, overrides, encoding=encoding, font_map=font_map)
    selected_review_ok = skip_second_pass_and_review or (reviewed and (not require_independent_review or not missing) and (not require_full_read or full_read['ok']))
    return {'format': 'pc98-translation-audit-v1', 'inputs': [{'path': str(Path(p).resolve()), 'sha256': digest(Path(p).read_bytes())} for p in paths] + full_read.get('inputs', []) + ops.get('inputs', []),
            'settings': {'target_encoding': encoding, 'placeholder_regex': placeholder_regex, 'max_total_bytes': max_total_bytes, 'override_order': [str(Path(p).resolve()) for p in overrides], 'translation_subagents': translation_subagents, 'skip_second_pass_and_review': skip_second_pass_and_review, 'require_full_read': require_full_read, 'require_two_pass': require_two_pass, 'require_independent_review': require_independent_review},
            'tools': [{'name': p.name, 'sha256': digest(p.read_bytes())} for p in [Path(__file__), Path(__file__).with_name('terminology.py'), Path(__file__).with_name('translation_context.py'), generic / 'audit_localization.py'] + ([] if skip_second_pass_and_review else [generic / 'audit_review_ledger.py'])],
            'terminology': terms, 'mechanical': mechanical, 'review_evidence': review, 'independent_review_missing': missing,
            'review_complete': reviewed and selected_review_ok,
            'independent_review_complete': reviewed and not missing and (not require_full_read or full_read['ok']),
            'full_read_evidence': full_read, 'full_read_required': require_full_read and not skip_second_pass_and_review,
            'independent_review_required': require_independent_review,
            'two_pass_required': require_two_pass,
            'completion_scope': 'mechanical-only' if skip_second_pass_and_review else 'independent-review' if require_independent_review else 'quality-review',
            'op_static': ops, 'static_checks_complete': mechanical_ok and ops['ok'],
            'ok': mechanical_ok and selected_review_ok and ops['ok'], 'scope_note': 'OP replay and source-control preservation are mandatory static checks. Skipped review is never review completion; semantic approval and runtime validation remain separate.'}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ('manifest', 'terminology', 'report'):
        p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--ledger', type=Path)
    p.add_argument('--op-report', type=Path)
    p.add_argument('--overrides', type=Path, action='append', default=[])
    p.add_argument('--map', type=Path)
    p.add_argument('--encoding', default='shift_jis')
    p.add_argument('--placeholder-regex')
    p.add_argument('--max-total-bytes', type=int)
    p.add_argument('--translation-subagents', action=argparse.BooleanOptionalAction, default=True)
    p.add_argument('--skip-second-pass-and-review', action=argparse.BooleanOptionalAction, default=False)
    for method in ('two-pass', 'independent-review', 'full-read'):
        p.add_argument('--require-' + method, action=argparse.BooleanOptionalAction, default=False)
    a = configured_args(p, "translate-pc98-text", "audit_translation.py")
    try:
        inputs = [a.manifest, a.terminology, *a.overrides] + ([a.ledger] if a.ledger else []) + ([a.map] if a.map else []) + ([a.op_report] if a.op_report else [])
        if a.report.resolve() in {x.resolve() for x in inputs}:
            raise ValueError('report must differ from inputs')
        report = audit(a.manifest, a.terminology, a.ledger, overrides=a.overrides, font_map=a.map, placeholder_regex=a.placeholder_regex, max_total_bytes=a.max_total_bytes, encoding=a.encoding, translation_subagents=a.translation_subagents, skip_second_pass_and_review=a.skip_second_pass_and_review, require_full_read=a.require_full_read, require_two_pass=a.require_two_pass, require_independent_review=a.require_independent_review, op_report=a.op_report)
        if a.report.resolve() in {Path(item['path']).resolve() for item in report['inputs']}:
            raise ValueError('report must differ from inputs, including full-read context files')
        atomic_json(a.report, report)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report['ok'] else 1
    except Exception as e:
        p.error(str(e))
if __name__ == '__main__':
    raise SystemExit(main())
