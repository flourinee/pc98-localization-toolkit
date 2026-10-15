#!/usr/bin/env python3
"""Validate scoped terminology and report contextual candidates without editing prose."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'build-pc98-text-toolchain' / 'scripts'))
from text_manifest import load, read_json, effective_records, atomic_json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args

def string_list(value, label):
    if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value) or len(value) != len(set(value)):
        raise ValueError(f'{label} must be a unique string list')
    return value

def validate_terms(data):
    if data.get('format') != 'pc98-terminology-v1' or not isinstance(data.get('version'), str) or not data['version']:
        raise ValueError('terminology requires format and nonempty version')
    if not isinstance(data.get('terms'), list):
        raise ValueError('terms must be a list')
    seen = set()
    for term in data['terms']:
        if not term.get('id') or term['id'] in seen:
            raise ValueError('duplicate/missing term ID')
        seen.add(term['id'])
        if not isinstance(term.get('source'), str) or not term['source']:
            raise ValueError('term requires source')
        string_list(term.get('aliases', []), 'aliases')
        if term.get('status') not in ('approved', 'pending', 'retired'):
            raise ValueError('term status must be approved, pending or retired')
        if term.get('form', 'any') not in ('any', 'full', 'short'):
            raise ValueError('form must be any, full or short')
        if not isinstance(term.get('approved_translation', ''), str) or (term['status'] == 'approved' and not term.get('approved_translation')):
            raise ValueError('approved term requires approved_translation')
        scope = term.get('scope', {})
        if not isinstance(scope, dict) or set(scope) - {'scenes', 'speakers', 'ids'}:
            raise ValueError('scope supports scenes, speakers and ids')
        for key, values in scope.items():
            string_list(values, key)
        ids = set()
        for exception in term.get('exceptions', []):
            if not exception.get('id') or exception['id'] in ids or not exception.get('reason'):
                raise ValueError('exception requires unique id and reason')
            if 'approved_translation' in exception and not isinstance(exception['approved_translation'], str):
                raise ValueError('exception translation must be a string')
            ids.add(exception['id'])
    return data

def scope_matches(term, record):
    scope = term.get('scope', {})
    return all(not scope.get(key) or record.get(field) in scope[key] for key, field in (('ids','id'), ('scenes','scene'), ('speakers','speaker')))

def scopes_overlap(a, b):
    return all(not a.get(k) or not b.get(k) or bool(set(a[k]) & set(b[k])) for k in ('ids', 'scenes', 'speakers'))

def audit_terms(data, records):
    validate_terms(data)
    terms = [t for t in data['terms'] if t['status'] != 'retired']
    conflicts, findings = [], []
    for i, left in enumerate(terms):
        for right in terms[i+1:]:
            forms = (left.get('form', 'any'), right.get('form', 'any'))
            aliases = ({left['source']} | set(left.get('aliases', []))) & ({right['source']} | set(right.get('aliases', [])))
            if aliases and left['status'] == right['status'] == 'approved' and left['approved_translation'] != right['approved_translation'] and ('any' in forms or forms[0] == forms[1]) and scopes_overlap(left.get('scope', {}), right.get('scope', {})):
                conflicts.append({'terms': [left['id'], right['id']], 'sources': sorted(aliases), 'kind': 'overlapping_approved_targets'})
    for record in records:
        if record.get('scope', 'editable') != 'editable':
            continue
        for term in terms:
            if not scope_matches(term, record) or not any(x in record['original_text'] for x in [term['source']] + term.get('aliases', [])):
                continue
            form = term.get('form', 'any')
            if form != 'any' and record.get('name_form') != form:
                if not record.get('name_form'):
                    findings.append({'id': record['id'], 'term_id': term['id'], 'kind': 'unresolved_name_form'})
                continue
            exception = next((e for e in term.get('exceptions', []) if e['id'] == record['id']), None)
            if exception is not None and 'approved_translation' not in exception:
                continue
            target = exception.get('approved_translation') if exception is not None else term.get('approved_translation', '')
            kind = 'unapproved_term' if term['status'] != 'approved' else 'missing_approved_term'
            if term['status'] != 'approved' or target not in record['effective_text']:
                findings.append({'id': record['id'], 'term_id': term['id'], 'kind': kind, 'expected': target})
    return {'format': 'pc98-terminology-report-v1', 'version': data['version'], 'integrity_ok': not conflicts, 'conflicts': conflicts, 'review_candidates': findings, 'ok': not conflicts and not findings, 'scope_note': 'Literal matches are contextual review candidates; this does not certify semantic correctness.'}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--terminology', type=Path, required=True)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--overrides', type=Path, action='append', default=[])
    p.add_argument('--report', type=Path, required=True)
    a = configured_args(p, "translate-pc98-text", "terminology.py")
    try:
        if a.report.resolve() in {x.resolve() for x in [a.terminology, a.manifest] + a.overrides}:
            raise ValueError('report must differ from inputs')
        report = audit_terms(read_json(a.terminology), effective_records(load(a.manifest), a.overrides))
        atomic_json(a.report, report)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report['ok'] else 1
    except (ValueError, KeyError, TypeError, OSError) as e:
        p.error(str(e))
if __name__ == '__main__':
    raise SystemExit(main())
