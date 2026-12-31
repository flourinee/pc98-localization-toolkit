---
name: build-pc98-release
description: "统筹 PC-98 汉化或资源重建工程，管理阶段依赖清单、文件容量、多目标构建、最终包检查及开源字体源码包整理；支持新建项目与中途续做。"
---

# PC-98 工程统筹与发行打包

## 使用前准备

按[协作流程说明](../pc98-runtime/USAGE.md#agent-首读范围)沿用已确认的项目配置，具体参数见[选项说明](references/options.md)。动手前先查看交付目标、原盘基线与尚未通过的检查项；改稿后可先用 `impact` 预览哪些目标受影响，但预览不能代替正式重建与最终校验。

整个工程用一份项目清单（`project.json`）串联各个阶段。接手已有工程续做时，先核对原文件哈希、现有配置、适配器脚本、文本主清单、目标覆盖层和上一次的构建报告，没有过期的成果直接复用。

根据负责人意愿设置 `enable_project_vcs` 与 `project_vcs_backend=auto|git|svn`：开启后通过 `project_manifest.py init --project-root ...` 或 `project_vcs.py init` 初始化或接入版本库，修改工程文件前后提交具体变更文件，不再手动留存 `.bak` 等旧副本（详见[工程版本管理](references/project-version-control.md)；`verify` 命令始终只读，不会改动或提交任何文件）。

在推进到正式翻译阶段前，先核对文本提取模块提交的[全游戏提取核查结果](../build-pc98-text-toolchain/references/full-extraction-gate.md)；如果还有未解析的剧本或漏提的界面文本，先退回提取环节补齐。

将负责人对 `allow_localized_adaptation` 的决定同步给文本和翻译模块；若项目确实采用了跨句重排、拆合条目或控制指令改写，按项目适配器的[映射与变更说明](../translate-pc98-text/references/translation-contract.md#localized-adaptation)验收。

将 `translation_options` 里选定的翻译后端、本地模型参数、目标语言、审校方式（默认 `require_independent_review=true` 要求独立审阅）和补译目标列统一传给翻译模块，并在收稿时核对[翻译质量检查结论](../localize-game-text-two-pass/references/translation-quality.md)。

资源打包一律采用[已还原内嵌控制符的终稿文本](../localize-game-text-two-pass/references/text-structure-roundtrip.md)，并把纯文本校对账本、控制符还原报告和重建脚本的 [OP 静态校验报告](../build-pc98-text-toolchain/references/op-static-audit.md)关联登记在一起。

开工时统一确定项目级 `run_options` 的[八项运行开关](../pc98-runtime/USAGE.md#run-options)与 `font_deployment=emulator|embedded` 字库部署模式：默认走模拟器外挂字库流程；选 `embedded` 时会在字形生成与打包阶段之间插入 `font_embedded` 阶段，跟踪游戏内置字库资源及加载／取字补丁（详见[游戏内置字库说明](../build-pc98-fonts/references/embedded-fonts.md)，离线生成了点阵交换文件不等于内置字库已通过实机验证）。

## 标准工程顺序

PC-98 上的 Windows 3.x（Win16）游戏走 NE 分支：检查 MZ 二级签名确认为 NE 后，先用 [`build-pc98-ne-toolchain`](../build-pc98-ne-toolchain/SKILL.md) 处理资源、字符串表和段重定位，再衔接下面的翻译、字库与发行环节（注意 Windows GDI 字体与保护模式 `selector` 不能套用 DOS CGROM 和实模式段地址规则；若遇到 Win32 PE 或 DOS4GW LE/LX 则需另选对应工具）。

1. 明确原始文件基线、最终交付形式（覆盖补丁、重建镜像或双平台包）及本次修改范围；新建工程用项目清单命令生成阶段依赖图。
2. 需要补充逆向分析时，先用 `$ida-mcp-reverse` 确认连接与数据库对应关系，再由 `$reverse-pc98-ida` 梳理脚本指令规格与事件行为。
3. 用 `$build-pc98-text-toolchain` 建立源文件清单，提取全部剧本对白、EXE 内嵌字串和角色姓名路径，记录控制指令参数与未识别字节区间。
4. 用 `$translate-pc98-text` 整理场景上下文与术语表，完成一遍纯文本翻译、独立校对（或用户指定的审校模式）与内嵌控制符还原，使审校记录与终稿哈希一一对应。
5. 用 `$build-pc98-fonts` 核对引擎取字逻辑，增量扩展无冲突码表，生成字模并写入目标字库容器。
6. 重建目标游戏资源、差分补丁或磁盘镜像，重新解析输出文件并登记产物哈希与校验报告，依赖全部就绪后再推进阶段状态。

进入字库构建和正式打包前，先跑一遍 `translation_gaps` 扫描：把漏翻行补齐或写明不翻理由，对与原文完全相同的可疑行逐条确认；导回补译结果后更新 `text_manifest` 哈希，并重新运行受影响的字库、打包与审计检查。

导出待补译批次时，通过 `gap_project_name` 传入当前项目名，附上自动生成的 `HANDOFF.md`（项目特殊要求可通过 `context.handoff_notes` 或 `--handoff-notes` 注入），写清本批范围、前置阻塞项与导回命令，详见[单项目补译交接](../translate-pc98-text/references/project-gap-handoff.md)。

遇到受限内容、历史成批排除行或用户要求重审翻译范围时，按[分支范围审核说明](../localize-game-text-two-pass/references/restricted-content-scope-review.md)顺着实际剧情分支和完整语义单元逐条核对，不要简单按整页脚本、同一场景或角色年龄一刀切排除。范围核查属于原文梳理工作，即使尚未进入正式翻译也可先行开展，但恢复纳入翻译范围的条目在补齐终稿前仍应如实保持“待翻译”状态，旧译文、历史发布包与本轮新补译进度分开统计。

## 最终包检查清单

- 原始输入文件保持只读；核对脚本解析覆盖率、未知字节区间以及不改译文重打包时的字节一致性，按稳定记录 ID 对比控制指令与事件序列。
- 在项目清单中登记 `text_manifest`、`op_static_report` 以及报告所覆盖的每一份重建脚本流（自定义阶段依赖图同样不能省去 [OP 静态校验](../build-pc98-text-toolchain/references/op-static-audit.md)）。
- 针对即将发布的实际候选文件核查术语一致性、标点与占位符、字节容量上限、码位冲突、字库缺字和第三方字体许可证；按选定的审校范围核对角色语气与前后文衔接。
- 允许动态测试（`allow_runtime_checks=true`）时，在模拟器或目标环境中实测计时演出、剧情分支跳转、存读档和代表性长句排版，记清所用模拟器版本、启动入口与跑通的路线。
- 记录最终发布包哈希，在干净的原版和受支持的旧版基线上实测补丁安装、升级、重复执行幂等性以及还原卸载；只把确认拥有合法分发权的文件打进发布包（例如不擅自打包受版权保护的原盘商业文件或 DOS 系统引导文件）。

## 中途续做与阶段依赖管理

注意区分原始游戏文件、当前文本主清单、按目标生效的覆盖译文、临时实验构建、主线构建和已对外发布的版本。做局部修补时尽量沿用已发布的稳定字库码表，列清字节增减与重定位影响，详见[续做与更新说明](references/resume-and-release.md)、[阶段交接说明](references/handoff-contract.md)及[项目清单 Schema](assets/project-manifest.schema.json)。

阶段依赖图的管理见 [项目清单 v2 说明](references/project-v2.md)：`project_manifest.py init --workflow localization|music|images|font|disk` 可按任务类型初始化标准阶段（自定义阶段可传 `--stages-file`）。任一上游输入或报告哈希变化都会自动把下游阶段标为过期（`stale`）；`verify` 只做只读检查，发版前可加 `--require-complete` 确认所选阶段全部完成。注意 `ready` 仅代表当前启用范围内的阶段已完成，因配置开关跳过的步骤会记在 `omitted_checks` 中，不会被伪造为“已通过”。

`translation_options.text_csv_layout` 支持 `full`（完整列）或 `minimal`（五列精简视图，搭配旁路指纹文件与 `decisions.json`，见[五列精简 CSV](../build-pc98-text-toolchain/references/minimal-csv.md)）。目录级总容量对比使用 `scripts/audit_capacity.py`；音乐、图像与 FAT 磁盘镜像分别调用 [`rebuild-pc98-music`](../rebuild-pc98-music/SKILL.md)、[`rebuild-pc98-images`](../rebuild-pc98-images/SKILL.md) 和 [`build-pc98-disk-toolchain`](../build-pc98-disk-toolchain/SKILL.md)。开源字体源码包整理见[字体来源与许可](references/font-source-and-release.md)及[多来源打包说明](references/source-packaging.md)，使用 `scripts/package_gpl_release.py` 生成。工具自身回归检查见 [verification.md](references/verification.md)。

## 可选 HDI 镜像构建

开启 `build_hdi_image=true` 后，项目清单会依次走 `hdi_template`、`hdi_build` 和 `hdi_verify` 三个阶段：先在未改动的模板镜像上验证无修改重打包一致，再把重建好的游戏文件写入目标 FAT 分区。缺少合法 HDI 模板或文件映射表时先向负责人索取，不要自行格式化空白盘并塞入 DOS 系统文件。`hdi_verify` 会固定检查 FAT 结构、剩余容量、逐文件读回哈希和无关扇区保持不变；若允许动态测试，`playtest` 阶段需基于 `hdi_verify` 通过后的最终 HDI 镜像实测启动。需要动态扩簇和自动扩大末尾 FAT 分区时，配合磁盘模块的 `allocation_policy=resize-chain`、`capacity_policy=grow-hdi` 与 `max_image_bytes`（详见[动态扩容说明](../build-pc98-disk-toolchain/references/hdi-growth.md)）。

## 多目标生产工具

跨平台多目标脚本构建、玩家存档迁移、光盘镜像检查、二进制差分补丁、语音核对与路线攻略生成统一通过 `scripts/production.py TASK --plan PLAN --out OUTPUT` 调用，参数格式见[多目标构建说明](references/production.md)。[批量产物登记](references/batch-registration.md)和[改稿影响预览](references/build-impact.md)能加快日常迭代，但发布前仍必须以独立重跑的最终静态校验报告为准。
