# Translation contracts

Tools share the validated text master and effective-value resolver. Generic tools retain their default columns; PC-98 stores translation_draft, optional legacy-compatible translation_second, and translation_final. Auditing uses the actual effective final text; populated phase columns do not prove review.

All PC-98 translation activities require verified extraction of the entire game's original text. Missing, stale or incomplete extraction evidence means blocked/full-source-extraction-incomplete for terminology decisions, drafting, polishing, semantic review, gap translation, delegation/model calls and translation writeback. Apply the [full-extraction contract](../../build-pc98-text-toolchain/references/full-extraction-gate.md) before using the workflows below. A valid master or full-context snapshot only covers supplied rows and does not itself establish whole-game extraction.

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

prepare_full_context.py prepares the complete source corpus, stored drafts/second-pass text/finals, effective translations, controls, branch context and the complete current terminology table. Translators and review subagents must read that full context before working on target batches; scene summaries, sampled rows and matching terms alone do not satisfy the reading requirement. Read paginated output to completion. Faithful, reliable and accurate meaning takes priority over polish: preserve facts, negation, quantities, relationships, uncertainty and the source's tone; report ambiguity instead of inventing a resolution.

Read the [generic rubric](../../localize-game-text-two-pass/references/two-pass-localization-rubric.md) and [review/handoff](../../localize-game-text-two-pass/references/review-and-handoff.md) for accuracy, frozen reviews, source-span alignment and reversible exchange.

translation_subagents=true delegates drafting and uses a different independent agent for review. When false, the primary agent performs both stages and records its real identity without claiming independence. skip_second_pass_and_review=true performs only the draft and static checks. Never invent agent identities or completed review records for skipped work. When review is performed, retain batch references and artifacts; changed final text needs source-checked review and a new fingerprint.

After actually reading the full text and glossary, each review records full_text_read=true, terminology_read=true and full_read_context={path,sha256}. Paths are relative to the ledger. The referenced snapshot must contain all source rows and the exact reviewed candidate bound to translation_sha256. Preparing the snapshot is not evidence of reading it. Preserve historical coverage rather than inventing these fields for old reviews. See the [snapshot and ledger example](gap-exchange-and-local-model.md#全文阅读与校对证据).

## Gap exchange and local drafting

translation_gaps.py separates missing finals/draft-only rows from same-as-source/kana suspects, exports a fingerprinted batch, and merges only accept rows. Source, glossary, override or accepted-row baseline conflicts stop the whole import; unrelated mainline edits remain. --check is read-only. The default target is translation_final (build text, not review approval); translation_draft and translation_second are also supported. text_csv_layout=minimal selects exactly five columns and a separate decisions.json; see [the minimal exchange contract](../../build-pc98-text-toolchain/references/minimal-csv.md). Re-register changed master artifacts and reassess current reviews and downstream outputs after merging.

translation_backend=local-openai uses an explicitly selected local OpenAI-compatible model to generate candidates. Every request includes the full corpus and glossary, with output targets grouped by scene; budget limits never silently truncate context. It rejects truncated, refused or structurally incomplete output and leaves new candidates pending. Actor selection and review/skip switches still apply. Project translation_options shares settings with the release coordinator. Complete commands and schemas are in [gap exchange and local models](gap-exchange-and-local-model.md).

## Unified audit

audit_translation.py requires --manifest, --terminology and --report. --ledger is required unless --skip-second-pass-and-review is set. Optional repeated --overrides, --map, --encoding (default shift_jis), --placeholder-regex and --max-total-bytes retain their meanings. --no-translation-subagents permits actual main-agent review with the same actor identity; it does not waive review coverage. Configured runs bind both switches to confirmed settings. Static mechanical checks always run; ledger checks run unless explicitly skipped. --op-report must reference a current [final-byte OP report](../../build-pc98-text-toolchain/references/op-static-audit.md) before ok or static_checks_complete can be true. Missing reports remain unverified, including legacy CLI/API calls and skipped-review runs.

Reports separate term candidates, mechanical results, ledger integrity/coverage, full_read_evidence and independent-review gaps. Configured non-skipped review requires matching full-text/glossary reading evidence; legacy unconfigured CLI/API calls report that evidence separately without changing their earlier acceptance contract. Blank final remains incomplete; reasoned non-editable records are excluded from dialogue coverage. Tool success proves supplied evidence consistency, not actual comprehension, linguistic accuracy or native execution.

When review is skipped, completion_scope is mechanical-only, review_evidence.status is skipped_by_request and review_complete is false. ok requires mechanical and mandatory OP checks, not full review. Non-skipped main-agent review still checks current fingerprints and coverage; independent_review_complete is reported separately.

Audit reports retain exact target encoding, placeholder expression, byte budget, ordered overrides and tool hashes. The temporary normalized CSV is described by its deterministic projection/hash rather than a deleted path. Context separately fingerprints draft, stored final and effective fallback; translation_sha256 remains the effective-value alias.
