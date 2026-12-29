---
name: build-pc98-release
description: "协调 PC-98 汉化或资源重建项目，管理依赖清单、容量、最终包验收及多来源字体源码发行；支持完整和续做工作。"
---

# PC-98 构建发行版

## 执行契约

按[首读范围](../pc98-runtime/USAGE.md#agent-首读范围)复用已确认项，按需查[选项](references/options.md)。先看目标、基线与未决检查。用 `impact` 预览影响，不能用预览代替构建和终检。

使用一份项目清单连接各阶段。续做时先核对已有输入哈希、项目配置、构建脚本、主清单、覆盖层与发行记录，沿用仍适用的成果。

按任务选择 `enable_project_vcs` 和适用的 `project_vcs_backend=auto|git|svn`。启用时通过 `project_manifest.py init --project-root ...` 或 `project_vcs.py init` 为工程复用／建立版本库；所有工程文件更新前后提交明确文件，不建立旧文件备份。按[版本管理用法](references/project-version-control.md)处理已有仓库、不可用环境及本地 SVN；`verify` 不初始化、不提交、不改文件。

总控在进入翻译阶段前复用文本模块的[完整提取交接](../build-pc98-text-toolchain/references/full-extraction-gate.md)，将缺口退回负责提取的模块。

把作者的 `allow_localized_adaptation` 选择随项目交接传给文本与翻译模块。实际调整条目或控制时，接收项目适配器的[映射与验收计划](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

总控向翻译技能传递 `translation_options` 中选定的后端、模型、预算、目标语言、审校方法和补译字段。核对交付中的[翻译质量结论](../localize-game-text-two-pass/references/translation-quality.md)。

打包使用[回插后的文本](../localize-game-text-two-pass/references/text-structure-roundtrip.md)，关联纯文本校对记录、回插报告和[最终 OP 验收](../build-pc98-text-toolchain/references/op-static-audit.md)。

按本次任务选择项目索引 `run_options` 中的八项开关，并将有效值传给各模块，见[八项运行开关](../pc98-runtime/USAGE.md#run-options)。它们决定双模拟器字库、翻译代理、校对及显式额外翻译、动态检查、音乐、CG、HDI 及工程版本管理的范围。

含字库工作时同步 `run_options.font_deployment=emulator|embedded`，默认保持模拟器字体流程。`embedded` 将 `font_embedded` 加入字体构建与后续打包／验收之间，登记游戏自带资源、目录及必要的加载／取字补丁；具体构建由项目适配器实现。按[内置字库契约](../build-pc98-fonts/references/embedded-fonts.md)交接，不把中性点阵或组件测试当成完整运行验收。

## 构建顺序

PC-98 上的 Windows 3.x／Win16 游戏属于本工具链的 NE 分支。识别 MZ 的二级签名后，NE 程序先交给 [NE 工具链](../build-pc98-ne-toolchain/SKILL.md)，再衔接本文的文本、翻译与发行阶段。Windows GDI 字库和保护模式 selector 不套用 DOS CGROM 与实模式地址规则；PE/LE/LX 另选匹配适配器，不能只按文件后缀或 Windows 年代判断。

1. 在现有工程中确认基线、交付形式和受影响范围。新工程使用下文的清单命令初始化依赖图。
2. 需要补充二进制分析时由 `$ida-mcp-reverse` 核对文件和数据库，再由 `$reverse-pc98-ida` 恢复解释器规格和事件模型。
3. 由 `$build-pc98-text-toolchain` 建立源清单，提取所有原文、内嵌文本和动态姓名路径，记录控制参数、未知跨度和可见输出。
4. 由 `$translate-pc98-text` 保存完整来源与术语，按选定模式获取语境，完成正文翻译、所选校对及结构回插。审校记录绑定最终采用文本。
5. 由 `$build-pc98-fonts` 核对取字方式，增量扩展稳定码表，完成字形、容器及实际消费者验证。
6. 重建目标资源目录、覆盖补丁或磁盘映像。重新解析成品，登记产物、报告和依赖哈希，在依赖满足时更新阶段状态。

字库和打包前运行 `translation_gaps`。对缺失终稿的行补译或记录排除依据，逐条核对与原文相同的疑似项。回写后更新 `text_manifest` 哈希，按依赖重验字体、打包和相关审校记录。

导出未翻译项时，把当前项目名称传入 gap_project_name，沿用已确认运行设置，并交付自动生成的 HANDOFF.md。项目补充要求通过翻译模块的 context.handoff_notes／--handoff-notes 绑定；交接说明仅对应当前主清单和批次，写明范围、阻塞项及回写步骤。参见[单项目补译交接](../translate-pc98-text/references/project-gap-handoff.md)。

遇到受限内容、成批排除或用户要求重审范围时，先执行[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)。按实际分支和完整语义单元逐条判定，不以整页/整路线或人物年龄统一排除。范围分类是源文取证，允许在翻译前置条件未满足时继续；它不生成译文、不解除翻译阻塞，也不自动启用被关闭的代理或动态检查。将最终范围、未决项和源指纹登记到当前主线，恢复项保留真实待译状态；旧译文、历史发行包和新补译进度分别核算。

## 发行验收

- 保持原件只读，核对解析覆盖、未知记录和空译文的字节一致性。用稳定 ID 比较控制与事件轨迹，列出经审核的预期变更。
- 注册 `text_manifest`、`op_static_report` 及报告覆盖的每条重建流。自定义阶段图同样执行[最终 OP 验收](../build-pc98-text-toolchain/references/op-static-audit.md)。
- 对实际候选文件检查术语、标点、占位符、字节预算、码位碰撞、字形覆盖和来源许可。按所选审校范围检查角色口吻与上下文。
- 动态验证启用时，覆盖计时场景、分支、存读档与代表性文本显示。记录执行环境、入口及已验证路线。
- 以最终包哈希登记证据。将覆盖包解压到支持的原版与旧版基线，验证安装、更新、重复应用和恢复。仅将已确认具备分发权的内容纳入发行物。

## 续做与交接

区分原件、主清单、有效覆盖层、实验版、主线版和最终发行版。局部修正沿用既有字码和功能范围，列出增长字节数与寻址影响。按[续做与更新说明](references/resume-and-release.md)记录翻译、校对、打包、消费者执行和模拟器结果。产物角色与阶段证据见[交接契约](references/handoff-contract.md)及[项目 Schema](assets/project-manifest.schema.json)。

## 依赖驱动的构建与发行

读 [项目清单 v2](references/project-v2.md)。`project_manifest.py init --workflow localization|music|images|font|disk` 为不同任务建立依赖；自定义阶段使用 `--stages-file`。输入或证据变化使受影响的下游失效，`verify` 只读，最终完成使用 `--require-complete` 核验。

配置初始化会根据开关加入双字库、音乐、CG 分支，按现行一遍翻译流程省去独立 polish 阶段，并按用户选择保留或跳过校对与动态检查；`project.run_options` 和 `omitted_checks` 保存实际范围。`ready` / `--require-complete` 只表示所选阶段完成，不把跳过的检查当作通过。原有项目保留既有图和历史证据，修改范围时明确更新项目计划，不能用一份新配置把旧清单的范围悄悄改掉。自定义图保留未知阶段，需要对这些阶段逐项确认是否涉及被禁用的动态执行。

`translation_options.text_csv_layout` 可选 `full` 或 `minimal`。后者用五列保存 ID、偏移、初稿、历史二次译文及采用文本。身份指纹与 `decisions.json` 随批次交付，见[五列 CSV](../build-pc98-text-toolchain/references/minimal-csv.md)。

文本整体容量检查迁到 `scripts/audit_capacity.py`。音乐重建与图像重建分别路由到 [音乐](../rebuild-pc98-music/SKILL.md) 和 [图像](../rebuild-pc98-images/SKILL.md)。HDI/FDI 容器和常见 FAT 文件提取／回插交给 [磁盘工具链](../build-pc98-disk-toolchain/SKILL.md)；未知磁盘格式、游戏资源构建器和安装器继续由项目提供。

字体源码发行读 [来源与许可](references/font-source-and-release.md) 及 [多来源打包](references/source-packaging.md)。`scripts/package_gpl_release.py` 保留 WQY 预设，并通过 `--profile` 打包各自许可、来源和构建配置；稳定码表与本地字库构建由字体模块负责。

工具回归与独立验证环境见 [verification.md](references/verification.md)。

## 可选 HDI 发行镜像

`build_hdi_image=true` 时登记目标 HDI 模板、卷、文件映射及源哈希。依次完成 `hdi_template`、`hdi_build` 和 `hdi_verify`。先验证模板无编辑往返，再在文件系统中安装项目产物。

模板或映射未提供时先补齐实际输入，不擅自格式化新盘或分发 DOS 系统文件。hdi_verify 始终执行静态 FAT、容量、文件读回和无关区保持检查。允许动态检查时，playtest 等待 hdi_verify，并使用最终 HDI 的哈希；关闭时只报告静态通过、启动未验证。恢复原始目录/FDI、正常文件补丁或单独磁盘任务时不自动启用 HDI 发行分支。

需要自动分配并按需扩大 HDI 时，复用磁盘模块的 allocation_policy=resize-chain、capacity_policy=grow-hdi 和 max_image_bytes。hdi_build 接收[动态扩容](../build-pc98-disk-toolchain/references/hdi-growth.md)的容量／布局报告，hdi_verify 按实际输出分区模式与新几何复核，不能套用模板的旧容量。原 FAT 类型上限或非末尾卷阻止直接扩容时，使用项目已验证模板迁移，不能默默转换格式。

## 相关工具

跨目标构建、存档迁移、光盘、差分、语音和攻略工具通过 `scripts/production.py TASK --plan PLAN --out OUTPUT` 调用。[计划与验证说明](references/production.md) 列出参数和输入边界。

[批量登记](references/batch-registration.md)按同一候选图核对依赖，发布前再独立复核。[改稿影响预览](references/build-impact.md)只标出需要重建或复查的目标，旧流须通过当前输入的独立字节审计才能复用。预览、批量登记和日志摘要都不能代替最终 OP 报告。
