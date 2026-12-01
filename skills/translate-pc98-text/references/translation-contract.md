# Translation contracts

Tools share the validated text master and effective-value resolver. One translation meets all four quality requirements; proofreading verifies them and corrects identified problems. PC-98 stores the submitted text in translation_draft and the accepted text in translation_final. translation_second remains a legacy field for an actually performed extra translation; do not fill it with proofreading corrections. Preserve historical values. Auditing uses the actual effective final text; populated columns do not prove review.

Before translation, separate known inline structure according to [the plain-text roundtrip contract](../../localize-game-text-two-pass/references/text-structure-roundtrip.md). Model candidates and linguistic review use plain prose; the master fields and normal import/audit inputs use structure-restored text. Keep reviewed plain-text hashes and structure-map hashes as linked evidence, then bind the final ledger to the restored text. Restore at saved plain-source code-point offsets clamped to the reviewed sentence length, preserving original order for ties and overflow.

PC-98 translation consumes the extraction owner's current whole-game completion handoff. Reuse accepted source/version and coverage conclusions; missing, changed or contradictory inputs return to the owner for reconciliation. See the [extraction contract](../../build-pc98-text-toolchain/references/full-extraction-gate.md). A context snapshot describes the supplied corpus, not additional extraction work.

## Localized adaptation

Before producing translations, ask the developer: 是否允许在准确反映原意、保持翻译忠实可靠的基础上，为本地化调整文本出现顺序、语序，补充符合语境的俚语、短注释等，并相应调整控制符，即使原文与译文不再逐条对应？ Reuse the current explicit answer within its agreed project/scope; a copied template or task start is not an answer.

`allow_localized_adaptation` is a nullable boolean shared by translation, text and release configuration. null means the question is unresolved; false preserves source-unit correspondence, presentation order and control semantics while allowing ordinary linguistic conversion; true permits faithful localization through reordered wording/presentation, split or merged text, contextual slang, short translator notes and corresponding control adjustments. Notes are identified as translator additions; facts, negation, quantities, relationships and intended ambiguity remain accurate.

Both modes require [prose/control separation](../../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation) before translation. Reconstruction merges the structural data at build time. Control effects may be read as context; controls themselves are not translated prose.

For actual structural adaptation, the project-specific handoff records:

- immutable source IDs/spans and hashes, source text units, separate controls and attachment points;
- target unit IDs, target prose and presentation order, with explicit source-to-target mappings (including one-to-many and many-to-one);
- translator additions with kind, context and rationale, distinguishable from source content;
- every intended control edit with original/new identity, parameters, placement and semantic effect;
- adapter/plan versions and static evidence for meaning coverage, final text consumption, planned controls, pointers, capacity and unchanged regions.

Reordering preserves speaker, branch, variable and event meaning as specified by the task. Source IDs and fingerprints remain immutable; they identify provenance rather than forcing target row counts. Coverage is assessed through the mapping and complete semantic units, not equal row counts. A changed plan invalidates affected review/build evidence.

This release adds the policy and handoff contract, not a universal structural editor. Built-in CSV import and local-model candidates remain fixed-ID operations. They may produce wording changes within their existing representation; cross-row changes and control rewrites use the project adapter's separate output and build entry point. Existing OP audit/report validation still requires source control correspondence and counts. A project adopting structural changes must implement its corresponding static validator and release integration; do not fabricate an old-format passing report or disable checks to claim support.

Configured draft/polish requires a non-null choice. Read-only preparation, audit and export can run while the question is pending. The local model also requires a choice from the batch or its explicit --allow-localized-adaptation / --no-allow-localized-adaptation argument. A supplied choice conflicting with the exported batch requires a new batch. The option is permission to consider adaptation, not a requirement to alter every unit.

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

translation_subagents=true permits delegation; false keeps the work with the primary agent. It does not require independent review. The current workflow uses require_two_pass=false and skip_second_pass_and_review=false: translate once, then proofread all four requirements and any claimed tradeoff against the strict inability threshold and 4→3→2→1 order. The legacy require_two_pass option is only for a separately requested extra translation, not proofreading. require_independent_review and require_full_read remain optional method records. An explicit skip_second_pass_and_review=true skips proofreading but not translation quality or static checks. Record actual identities, findings and current fingerprints; compromises are not full compliance.

When full reading is selected, record full_text_read=true, terminology_read=true and full_read_context={path,sha256} after doing the work. Paths are relative to the ledger and the snapshot binds the reviewed candidate. Existing records without method evidence retain their actual quality coverage; require_full_read explicitly requires this additional evidence. See the [snapshot example](gap-exchange-and-local-model.md#全文阅读与校对证据).

## Gap exchange and local drafting

translation_gaps.py separates missing finals/draft-only rows from same-as-source/kana suspects, exports a fingerprinted batch, and merges only accept rows. Source, glossary, override or accepted-row baseline conflicts stop the whole import; unrelated mainline edits remain. --check is read-only. The default target is translation_final (build text, not review approval); translation_draft and translation_second are also supported. text_csv_layout=minimal selects exactly five columns and a separate decisions.json; see [the minimal exchange contract](../../build-pc98-text-toolchain/references/minimal-csv.md). Re-register changed master artifacts and reassess current reviews and downstream outputs after merging.

translation_backend=local-openai uses an explicitly selected local model to generate plain candidates. Requests include the complete corpus as a structure-separated prose projection and the glossary, with targets grouped by scene; raw source identity and structure remain in local sidecars. Budget limits never silently truncate context. It rejects truncated, refused, incomplete or marker-containing model output and leaves candidates pending. After plain-text review, restore_text_structure.py emits restored CSV and placement evidence into a new directory, without changing the master or inventing review status. Actor selection and review/skip switches still apply. Commands are in [gap exchange and local models](gap-exchange-and-local-model.md).

## Unified audit

`audit_translation.py` accepts `--manifest`, `--terminology` and `--report`, plus `--ledger` unless review is skipped. Existing encoding, map, override and byte-budget options retain their meanings. `--require-two-pass`, `--require-independent-review` and `--require-full-read` select additional checks. A current [OP report](../../build-pc98-text-toolchain/references/op-static-audit.md) remains part of static completion.

Reports distinguish quality coverage, optional method evidence, mechanical results and native execution. review_complete depends on current coverage and selected methods, not populated phase columns. Missing methods remain unperformed; actual tool checks establish consistency of the supplied records, while the executor owns semantic judgment.

When review is skipped, completion_scope is mechanical-only, review_evidence.status is skipped_by_request and review_complete is false. ok requires mechanical and mandatory OP checks, not full review. Non-skipped main-agent review still checks current fingerprints and coverage; independent_review_complete is reported separately.

Audit reports retain exact target encoding, placeholder expression, byte budget and ordered overrides. Derived effective text is described by its deterministic fingerprint rather than a temporary CSV path.
