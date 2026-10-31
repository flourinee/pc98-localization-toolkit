---
name: build-pc98-release
description: "协调 PC-98 汉化或资源重建项目，管理依赖清单、容量、最终包验收及多来源字体源码发行；支持完整和续做工作。"
---

# PC-98 构建发行版


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

Use a single project manifest as the handoff contract between phases. On a resumed project, reconcile it with current inputs, accepted revisions, and release evidence before advancing a stage.

首步同时确认 `enable_project_vcs` 和适用的 `project_vcs_backend=auto|git|svn`。启用时通过 `project_manifest.py init --project-root ...` 或 `project_vcs.py init` 为工程复用／建立版本库；所有工程文件更新前后提交明确文件，不建立旧文件备份。按[版本管理用法](references/project-version-control.md)处理已有仓库、不可用环境及本地 SVN；`verify` 不初始化、不提交、不改文件。

**翻译前置条件固定为全游戏原文已全部提取并核验。** 初始化或续做时按[完整提取规则](../build-pc98-text-toolchain/references/full-extraction-gate.md)核对 source_inventory、source_text_manifest 和 extraction_coverage。证据缺失、过期或有缺口时，将 terminology、translate、polish、review 及所有补译、交接、回写等翻译任务标记 blocked，原因 full-source-extraction-incomplete；原文盘点归入 extract。主执行者／子代理／本地模型都不能边提取边翻译，任何运行开关都不豁免。extract 只有在全量覆盖证据核实后才能 complete，再按依赖解除阻塞。

翻译后端和补译设置由本技能配置或项目索引 `translation_options` 提供，与翻译技能共用 translation_backend、local_api_base、local_model、请求预算、目标语言和补译字段等选项。选择本地后端不自动跳过校对；译者和校对者都必须忠实、可靠、准确，校对子代理必须先阅读全文和完整术语表。

首步集中确认项目索引 `run_options` 中的八项开关，并将有效值传给各模块，见[八项运行开关](../pc98-runtime/USAGE.md#八项首步运行开关)。它们决定双模拟器字库、翻译代理、复译／校对、动态检查、音乐、CG、HDI 及工程版本管理的范围；不因默认 actions 较宽而启用关闭的功能。

含字库工作时同步 `run_options.font_deployment=emulator|embedded`，默认保持模拟器字体流程。`embedded` 将 `font_embedded` 加入字体构建与后续打包／验收之间，登记游戏自带资源、目录及必要的加载／取字补丁；具体构建由项目适配器实现。按[内置字库契约](../build-pc98-fonts/references/embedded-fonts.md)交接，不把中性点阵或组件测试当成完整运行验收。

## Workflow

PC-98 上的 Windows 3.x／Win16 游戏属于本工具链的 NE 分支。识别 MZ 的二级签名后，NE 程序先交给 [NE 工具链](../build-pc98-ne-toolchain/SKILL.md)，再衔接本文的文本、翻译与发行阶段。Windows GDI 字库和保护模式 selector 不套用 DOS CGROM 与实模式地址规则；PE/LE/LX 另选匹配适配器，不能只按文件后缀或 Windows 年代判断。

1. Inspect the existing manifest, tools, tests, masters, overrides, and release lineage. Initialize `localization-project.json` with `scripts/project_manifest.py init` only for a new project. Register immutable originals and hashes; preserve the user's current edits.
2. Use `$ida-mcp-reverse` when new binary analysis is needed. Reuse matching unpack/analysis evidence, or unpack remaining layers and record the analyzed binary/IDB revision. Do not restart completed analysis solely because the task resumed.
3. Use `$reverse-pc98-ida` to produce the interpreter specification and event-trace model.
4. Use `$build-pc98-text-toolchain` to inventory all game sources and extract all original text, including native UI and image text. Verify complete source coverage and byte-identical no-edit rebuilding. Keep every translation activity blocked until this full extraction gate passes.
5. Use `$translate-pc98-text` to prepare full text/glossary context, apply approved terminology, translate with the selected agent/local backend, review as configured, and audit current text. Scan missing translations, export a bound gap batch when needed, and merge accepted results into the designated mainline master with conflict checks.
6. Use `$build-pc98-fonts` to reverse the target font format, extend the project map, implement the native adapter, build/verify the local font, then pass its source profile to this release module.
7. Rebuild the requested deliverable: resource directory, overlay patch, or disk image. Reparse rebuilt scripts, compare semantic controls and relocated targets, enforce actual format/storage limits, and play-test affected scenes. Use `$debug-pc98-dosbox-x` for isolated PC-98 runtime evidence; route image text or compressed assets to the applicable asset/codec skills only when needed.
8. Register every final artifact and report. Mark a stage complete only with registered evidence and completed dependencies.

配置化汉化流程在字库／打包之前增加 translation_gaps 静态关卡。缺少终稿须补译或给出有依据的范围排除；疑似同原文不自动改写。主线回写后更新 text_manifest 产物哈希，已有字体、打包及相关审校证据按依赖失效；导出、本地模型调用成功或两列文本都有值都不代表审校完成。

导出未翻译项时，把当前项目名称传入 gap_project_name，沿用已确认运行设置，并交付自动生成的 HANDOFF.md。项目补充要求通过翻译模块的 context.handoff_notes／--handoff-notes 绑定；交接说明仅对应当前主清单和批次，写明范围、阻塞项及回写步骤。参见[单项目补译交接](../translate-pc98-text/references/project-gap-handoff.md)。

遇到受限内容、成批排除或用户要求重审范围时，先执行[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)。按实际分支和完整语义单元逐条判定，不以整页/整路线或人物年龄统一排除。范围分类是源文取证，允许在翻译前置条件未满足时继续；它不生成译文、不解除翻译阻塞，也不自动启用被关闭的代理或动态检查。将最终范围、未决项和源指纹登记到当前主线，恢复项保留真实待译状态；旧译文、历史发行包和新补译进度分别核算。

## Release Gates

- Preserve original hashes and never overwrite originals.
- Require complete parser coverage and explicit unknown records.
- Require blank-translation byte identity.
- Require stable control/event traces except reviewed intentional changes.
- Require a current [OP static report](../build-pc98-text-toolchain/references/op-static-audit.md) for final consumer streams: text must parse as intended text, and source OPs, operands, order and semantic targets must remain intact except validated structural relocation. Register `text_manifest`, `op_static_report` and every covered rebuilt stream. Missing, failed or stale evidence blocks static completion and localization readiness, including custom graphs and skipped runtime/review modes.
- Require static terminology, punctuation, placeholder, and byte-budget audits. Perform character-voice and bilingual review according to the confirmed review scope; list omitted semantic checks explicitly.
- Require stable font codes, collision-free parsing, and glyph coverage.
- When runtime checks are enabled, require emulator regression results for timed scenes, branches, save/load, names, UI, endings, and credits. Otherwise record them as omitted, and limit completion claims to the selected scope.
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

读 [项目清单 v2](references/project-v2.md)。`project_manifest.py init --workflow localization|music|images|font|disk` 为不同任务建立依赖；自定义阶段使用 `--stages-file`。输入或证据变化使受影响的下游失效，`verify` 只读，最终完成使用 `--require-complete` 核验。

配置初始化会根据开关加入双字库、音乐、CG 分支，或移除不运行的复译／校对与动态检查阶段；`project.run_options` 和 `omitted_checks` 保存实际范围。`ready` / `--require-complete` 只表示所选阶段完成，不把跳过的检查当作通过。原有项目保留既有图和历史证据，修改范围时明确更新项目计划，不能用一份新配置把旧清单的范围悄悄改掉。自定义图保留未知阶段，需要对这些阶段逐项确认是否涉及被禁用的动态执行。

项目索引 `translation_options.text_csv_layout` 可选 full／minimal，并传给文本及翻译模块。minimal 只有 `id,offset,translation_draft,translation_second,translation_final`；源身份由配套文件保留，补译决定放在 decisions.json。总控沿用该布局与三个真实阶段，不把列有值当成完成二次翻译或审校，见[五列 CSV 用法](../build-pc98-text-toolchain/references/minimal-csv.md)。

文本整体容量检查迁到 `scripts/audit_capacity.py`。音乐重建与图像重建分别路由到 [音乐](../rebuild-pc98-music/SKILL.md) 和 [图像](../rebuild-pc98-images/SKILL.md)。HDI/FDI 容器和常见 FAT 文件提取／回插交给 [磁盘工具链](../build-pc98-disk-toolchain/SKILL.md)；未知磁盘格式、游戏资源构建器和安装器继续由项目提供。

字体源码发行读 [来源与许可](references/font-source-and-release.md) 及 [多来源打包](references/source-packaging.md)。`scripts/package_gpl_release.py` 保留 WQY 预设，并通过 `--profile` 打包各自许可、来源和构建配置；稳定码表与本地字库构建由字体模块负责。

工具回归与独立验证环境见 [verification.md](references/verification.md)。

## 可选 HDI 发行镜像

首步确认 build_hdi_image（默认 false）。启用时记录目标 HDI 模板、已确认卷、文件映射及源哈希，依次完成 hdi_template、hdi_build、hdi_verify。模板阶段先用磁盘工具链提取并证明无编辑往返；构建阶段在模板文件系统内替换/添加项目产物，不能通过改 FDI 后缀或复制几个标记文件冒充 HDI。

模板或映射未提供时先补齐实际输入，不擅自格式化新盘或分发 DOS 系统文件。hdi_verify 始终执行静态 FAT、容量、文件读回和无关区保持检查。允许动态检查时，playtest 等待 hdi_verify，并使用最终 HDI 的哈希；关闭时只报告静态通过、启动未验证。恢复原始目录/FDI、正常文件补丁或单独磁盘任务时不自动启用 HDI 发行分支。

需要自动分配并按需扩大 HDI 时，复用磁盘模块的 allocation_policy=resize-chain、capacity_policy=grow-hdi 和 max_image_bytes。hdi_build 接收[动态扩容](../build-pc98-disk-toolchain/references/hdi-growth.md)的容量／布局报告，hdi_verify 按实际输出分区模式与新几何复核，不能套用模板的旧容量。原 FAT 类型上限或非末尾卷阻止直接扩容时，使用项目已验证模板迁移，不能默默转换格式。
