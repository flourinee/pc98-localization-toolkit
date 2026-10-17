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

translation_subagents=true delegates drafting and uses a different independent agent for review. When false, the primary agent performs both stages and records its real identity without claiming independence. skip_second_pass_and_review=true performs only the draft and static checks. Never invent agent identities or completed review records for skipped work. When review is performed, retain batch references and artifacts; changed final text needs source-checked review and a new fingerprint.

## Unified audit

audit_translation.py requires --manifest, --terminology and --report. --ledger is required unless --skip-second-pass-and-review is set. Optional repeated --overrides, --map, --encoding (default shift_jis), --placeholder-regex and --max-total-bytes retain their meanings. --no-translation-subagents permits actual main-agent review with the same actor identity; it does not waive review coverage. Configured runs bind both switches to confirmed settings. Static mechanical checks always run; ledger checks run unless explicitly skipped.

Reports separate term candidates, mechanical results, ledger integrity/coverage and independent-review gaps. Blank final remains incomplete; reasoned non-editable records are excluded from dialogue coverage. Tool success proves supplied evidence consistency, not semantic truth or native execution.

When review is skipped, completion_scope is mechanical-only, review_evidence.status is skipped_by_request and review_complete is false. ok reflects the selected static checks, not full review. Non-skipped main-agent review still checks current fingerprints and coverage; independent_review_complete is reported separately.

Audit reports retain exact target encoding, placeholder expression, byte budget, ordered overrides and tool hashes. The temporary normalized CSV is described by its deterministic projection/hash rather than a deleted path. Context separately fingerprints draft, stored final and effective fallback; translation_sha256 remains the effective-value alias.
