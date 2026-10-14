# Translation contracts

Tools share the validated text master and effective-value resolver. Generic tools retain their default columns; PC-98 auditing explicitly projects translation_draft/final.

## Terminology JSON

```json
{"format":"pc98-terminology-v1","version":"1","terms":[
  {"id":"person-short","source":"佐藤","aliases":[],"approved_translation":"佐藤",
   "status":"approved","form":"short","scope":{"scenes":["scene-1"],"speakers":[],"ids":[]},
   "exceptions":[{"id":"scene-1:quote","reason":"Deliberate quotation"}]}
]}
```

Statuses: approved/pending/retired. Forms: any/full/short; a form-specific term requires confirmed record.name_form, otherwise a review candidate remains. Scope dimensions intersect; an empty dimension is unrestricted. Exceptions require row ID and reason; approved_translation optionally supplies a local target, otherwise that term is exempted for the row.

Overlapping approved source/alias, scope and form with different targets is a conflict. Missing target substrings and unapproved terms are review candidates, never automatic replacements. Literal aliases do not prove speaker identity. Longer-name overlaps still need bilingual context.

## Batches and independent review

prepare_context.py emits complete scenes (or files when no scene exists), current values and fingerprints, confirmed branch target context, unresolved edges and speaker flags. It neither invents execution order nor splits scenes by fixed row counts.

Read the [generic rubric](../../localize-game-text-two-pass/references/two-pass-localization-rubric.md) and [review/handoff](../../localize-game-text-two-pass/references/review-and-handoff.md) for accuracy, frozen reviews, source-span alignment and reversible exchange.

The primary agent translates. A separate subagent reviews source, draft, terminology, context and constraints without a supplied expected verdict. Record actual translation_agent/review_agent identities, batch references and review artifacts. Reconcile findings; changed final text needs source-checked review and a new fingerprint. Do not invent agent IDs to promote historical coverage.

## Unified audit

audit_translation.py requires --manifest, --terminology, --ledger, --report; optional repeated --overrides, --map, --encoding (default shift_jis), --placeholder-regex and --max-total-bytes. It invokes existing read-only mechanical and ledger checks on explicit views and uses the new contextual term checker.

Reports separate term candidates, mechanical results, ledger integrity/coverage and independent-review gaps. Blank final remains incomplete; reasoned non-editable records are excluded from dialogue coverage. Tool success proves supplied evidence consistency, not semantic truth or native execution.

Audit reports retain exact target encoding, placeholder expression, byte budget, ordered overrides and tool hashes. The temporary normalized CSV is described by its deterministic projection/hash rather than a deleted path. Context separately fingerprints draft, stored final and effective fallback; translation_sha256 remains the effective-value alias.
