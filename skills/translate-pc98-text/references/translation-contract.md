# Translation contracts

Tools share the validated text master and effective-value resolver. Generic tools retain their default columns; PC-98 stores translation_draft, optional legacy-compatible translation_second, and translation_final. Auditing uses the actual effective final text; populated phase columns do not prove review.

PC-98 translation consumes the extraction owner's current whole-game completion handoff. Reuse accepted source/version and coverage conclusions; missing, changed or contradictory inputs return to the owner for reconciliation. See the [extraction contract](../../build-pc98-text-toolchain/references/full-extraction-gate.md). A context snapshot describes the supplied corpus, not additional extraction work.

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

prepare_full_context.py provides a complete corpus and terminology snapshot when that context is useful or full reading is explicitly selected. The executor chooses context and review methods sufficient for faithful meaning, consistency and delivery coverage. Facts, negation, quantities, relationships and ambiguity remain part of the quality contract.

Read the [generic rubric](../../localize-game-text-two-pass/references/two-pass-localization-rubric.md) and [review/handoff](../../localize-game-text-two-pass/references/review-and-handoff.md) for accuracy, frozen reviews, source-span alignment and reversible exchange.

translation_subagents=true permits delegation; false keeps the work with the primary agent. It does not require independent review. require_two_pass, require_independent_review and require_full_read are optional method requirements, all false by default. skip_second_pass_and_review=true selects draft plus static checks and conflicts with any required review method. Record actual identities, methods and current source/translation fingerprints.

When full reading is selected, record full_text_read=true, terminology_read=true and full_read_context={path,sha256} after doing the work. Paths are relative to the ledger and the snapshot binds the reviewed candidate. Existing records without method evidence retain their actual quality coverage; require_full_read explicitly requires this additional evidence. See the [snapshot example](gap-exchange-and-local-model.md#全文阅读与校对证据).

## Gap exchange and local drafting

translation_gaps.py separates missing finals/draft-only rows from same-as-source/kana suspects, exports a fingerprinted batch, and merges only accept rows. Source, glossary, override or accepted-row baseline conflicts stop the whole import; unrelated mainline edits remain. --check is read-only. The default target is translation_final (build text, not review approval); translation_draft and translation_second are also supported. text_csv_layout=minimal selects exactly five columns and a separate decisions.json; see [the minimal exchange contract](../../build-pc98-text-toolchain/references/minimal-csv.md). Re-register changed master artifacts and reassess current reviews and downstream outputs after merging.

translation_backend=local-openai uses an explicitly selected local OpenAI-compatible model to generate candidates. Every request includes the full corpus and glossary, with output targets grouped by scene; budget limits never silently truncate context. It rejects truncated, refused or structurally incomplete output and leaves new candidates pending. Actor selection and review/skip switches still apply. Project translation_options shares settings with the release coordinator. Complete commands and schemas are in [gap exchange and local models](gap-exchange-and-local-model.md).

## Unified audit

audit_translation.py accepts --manifest, --terminology and --report, plus --ledger unless review is skipped. Existing encoding, map, override and byte-budget options retain their meanings. --require-two-pass, --require-independent-review and --require-full-read select additional checks. Configured and direct calls use the same method defaults; --confirmation is optional. A current [OP report](../../build-pc98-text-toolchain/references/op-static-audit.md) remains part of static completion.

Reports distinguish quality coverage, optional method evidence, mechanical results and native execution. review_complete depends on current coverage and selected methods, not populated phase columns. Missing methods remain unperformed; actual tool checks establish consistency of the supplied records, while the executor owns semantic judgment.

When review is skipped, completion_scope is mechanical-only, review_evidence.status is skipped_by_request and review_complete is false. ok requires mechanical and mandatory OP checks, not full review. Non-skipped main-agent review still checks current fingerprints and coverage; independent_review_complete is reported separately.

Audit reports retain exact target encoding, placeholder expression, byte budget, ordered overrides and tool hashes. The temporary normalized CSV is described by its deterministic projection/hash rather than a deleted path. Context separately fingerprints draft, stored final and effective fallback; translation_sha256 remains the effective-value alias.
