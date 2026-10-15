---
name: build-pc98-release
description: "协调 PC-98 汉化或资源重建项目，管理依赖清单、容量、最终包验收及多来源字体源码发行；支持完整和续做工作。"
---

# PC-98 构建发行版


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。选项不允许关闭原有数据保真和证据要求。

Use a single project manifest as the handoff contract between phases. On a resumed project, reconcile it with current inputs, accepted revisions, and release evidence before advancing a stage.

## Workflow

1. Inspect the existing manifest, tools, tests, masters, overrides, and release lineage. Initialize `localization-project.json` with `scripts/project_manifest.py init` only for a new project. Register immutable originals and hashes; preserve the user's current edits.
2. Use `$ida-mcp-reverse` when new binary analysis is needed. Reuse matching unpack/analysis evidence, or unpack remaining layers and record the analyzed binary/IDB revision. Do not restart completed analysis solely because the task resumed.
3. Use `$reverse-pc98-ida` to produce the interpreter specification and event-trace model.
4. Use `$build-pc98-text-toolchain` to create the canonical text manifest and derive `text.csv` and controls; prove byte-identical no-edit rebuilding.
5. Use `$translate-pc98-text` to prepare context, apply the reviewed terminology, translate, polish, and technically audit final text.
6. Use `$build-pc98-fonts` to reverse the target font format, extend the project map, implement the native adapter, build/verify the local font, then pass its source profile to this release module.
7. Rebuild the requested deliverable: resource directory, overlay patch, or disk image. Reparse rebuilt scripts, compare semantic controls and relocated targets, enforce actual format/storage limits, and play-test affected scenes. Use `$debug-pc98-dosbox-x` for isolated PC-98 runtime evidence; route image text or compressed assets to the applicable asset/codec skills only when needed.
8. Register every final artifact and report. Mark a stage complete only with registered evidence and completed dependencies.

## Release Gates

- Preserve original hashes and never overwrite originals.
- Require complete parser coverage and explicit unknown records.
- Require blank-translation byte identity.
- Require stable control/event traces except reviewed intentional changes.
- Require terminology, character voice, punctuation, placeholder, and byte-budget audits.
- Require stable font codes, collision-free parsing, and glyph coverage.
- Require emulator regression results for timed scenes, branches, save/load, names, UI, endings, and credits.
- Keep mixed original-game assets local; distribute only assets with established rights.

## Resumed Work and Final Delivery

- Track original inputs, current masters, effective overrides, experimental builds, mainline builds, and final delivered archives separately. Choose the baseline from the user's scope and hashes, not the newest folder name.
- A local title/voice/layout fix does not imply a full retranslation, a new feature, a font renumbering, or adoption of experimental save-system changes.
- Bind validation to the final artifact hash. A test of an intermediate EXE does not cover a later byte patch automatically. Reopen only the downstream checks affected by changed inputs or unresolved concerns.
- Distinguish translated, semantically reviewed, packed, consumer-executed, emulator-tested, and naturally reachable. Preserve unresolved work even when every row has a status.
- For overlays/installers, validate the extracted final ZIP against supported original and previous-release inputs, repeat application, rejection of unknown inputs, and restoration. Preserve saves and user configuration; record exactly which files change.
- A directory with disk-label marker files is not a floppy image. Report byte growth and addressing limits without claiming filesystem capacity that was never measured.

Read [references/resume-and-release.md](references/resume-and-release.md) when continuing a mature project or producing an update package. The existing manifest tool verifies registered hashes/dependencies; use linked project reports for finer review/consumer/runtime coverage rather than pretending its stage flags prove those checks.

Read [references/handoff-contract.md](references/handoff-contract.md) for artifact roles and stage evidence. The JSON schema is [assets/project-manifest.schema.json](assets/project-manifest.schema.json).

## 依赖驱动的构建与发行

读 [项目清单 v2](references/project-v2.md)。`project_manifest.py init --workflow localization|music|images|font` 为不同任务建立依赖；自定义阶段使用 `--stages-file`。输入或证据变化使受影响的下游失效，`verify` 只读，最终完成使用 `--require-complete` 核验。

文本整体容量检查迁到 `scripts/audit_capacity.py`。音乐重建与图像重建分别路由到 [音乐](../rebuild-pc98-music/SKILL.md) 和 [图像](../rebuild-pc98-images/SKILL.md)。具体构建器、安装器和磁盘适配器继续由项目提供。

字体源码发行读 [来源与许可](references/font-source-and-release.md) 及 [多来源打包](references/source-packaging.md)。`scripts/package_gpl_release.py` 保留 WQY 预设，并通过 `--profile` 打包各自许可、来源和构建配置；稳定码表与本地字库构建由字体模块负责。

工具回归与独立验证环境见 [verification.md](references/verification.md)。
