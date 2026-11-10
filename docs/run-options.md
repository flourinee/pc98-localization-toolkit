# 运行选项

翻译前新增开发者选择 `allow_localized_adaptation=null|false|true`（默认未回答），确定是否允许准确反映原意的本地化重排、俚语／短注释和相应控制调整。正文与控制符先分离，仅翻译正文，构建时合并。具体多对多映射与控制回写由项目适配器实现；[契约说明](../skills/translate-pc98-text/references/translation-contract.md#localized-adaptation)说明通用工具的适用范围。

开工前集中询问主要关键契约项，复用当前会话已有确认；常规参数与实现方法由执行者自主决定。共享技能继承有效交接。翻译忠实可靠，正式打包前通过适用静态校验；确认文件是可选的选择快照。

翻译还有不可关闭的前置条件：[游戏原文必须全部提取](../skills/build-pc98-text-toolchain/references/full-extraction-gate.md)。提取证据缺失、过期或有遗漏时，全部翻译活动标记 blocked；本地模型、子代理和跳过校对选项都不例外。

完整的格式、优先级、执行契约、plan/profile 绑定、命令示例和兼容说明见 [配置用法](../skills/pc98-runtime/USAGE.md)。该说明也会随技能安装。

按任务相关性选择八项开关：[同时构建 NP2/DOSBox-X 字库、翻译子代理、跳过复译与校对、允许动态检查、构建音乐、提取 CG、构建 HDI 映像、工程 Git/SVN 版本管理](../skills/pc98-runtime/USAGE.md#八项运行开关)。它们位于[项目配置示例](../run-options.example.json)的 `run_options`，并覆盖各技能的同名设置；动态检查开关不影响静态验证。

同组另有枚举 `font_deployment=emulator|embedded`，只统一字体与发行模块；省略时使用 emulator。embedded 必须搭配 build_both_emulator_fonts=false，使用游戏资源与项目加载／取字适配；需要两种部署成品时分别构建。实际模拟器兼容性仍按运行范围验证，不能从目标列表为空推断已经通过。配置与接口细节见[内置字库](../skills/build-pc98-fonts/references/embedded-fonts.md)。

翻译和构建总控还共用 `translation_options`：选择 agent 或本机 OpenAI 兼容模型，配置模型、地址、调用预算及补译回写字段。使用本地模型时，每次提供全文和完整术语，结果保留为待审候选。执行者自主安排上下文阅读与复核，初翻和校对均以忠实、可靠、准确为首要标准。见[补译导出／主线回写与本地模型详细用法](../skills/translate-pc98-text/references/gap-exchange-and-local-model.md)。

| 模块 | 可复制配置 | 参数与启用条件 |
|---|---|---|
| HDI/FDI 磁盘 | [defaults.json](../skills/build-pc98-disk-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-disk-toolchain/references/options.md) |
| Win16 NE | [defaults.json](../skills/build-pc98-ne-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-ne-toolchain/references/options.md) |
| IDA 逆向 | [defaults.json](../skills/reverse-pc98-ida/config/defaults.json) | [选项说明](../skills/reverse-pc98-ida/references/options.md) |
| 文本提取 | [defaults.json](../skills/build-pc98-text-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-text-toolchain/references/options.md) |
| 音乐重建 | [defaults.json](../skills/rebuild-pc98-music/config/defaults.json) | [选项说明](../skills/rebuild-pc98-music/references/options.md) |
| 图像重建 | [defaults.json](../skills/rebuild-pc98-images/config/defaults.json) | [选项说明](../skills/rebuild-pc98-images/references/options.md) |
| 翻译 | [defaults.json](../skills/translate-pc98-text/config/defaults.json) | [选项说明](../skills/translate-pc98-text/references/options.md) |
| 字库构建 | [defaults.json](../skills/build-pc98-fonts/config/defaults.json) | [选项说明](../skills/build-pc98-fonts/references/options.md) |
| 调试 | [defaults.json](../skills/debug-pc98-dosbox-x/config/defaults.json) | [选项说明](../skills/debug-pc98-dosbox-x/references/options.md) |
| 构建发行版 | [defaults.json](../skills/build-pc98-release/config/defaults.json) | [选项说明](../skills/build-pc98-release/references/options.md) |

HDI 自动扩容在磁盘配置中设 allocation_policy=resize-chain、capacity_policy=grow-hdi，并以 max_image_bytes 限制输出大小。它先复用空闲／释放簇，不足时扩大末尾卷和镜像；总控沿用该配置。见[HDI 动态容量](../skills/build-pc98-disk-toolchain/references/hdi-growth.md)。

补译导出会自动生成项目专用 HANDOFF.md。项目名可在 translation_options.gap_project_name 统一配置，补充说明在翻译模块 context.handoff_notes 绑定；详见[单项目交接](../skills/translate-pc98-text/references/project-gap-handoff.md)。

首次复制：

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
python skills/pc98-runtime/pc98_options.py show --config work/options/project.json
```

然后按当前任务选择 actions 和参数，完成用户确认再执行。上述命令不自动确认或启动业务。

## English usage summary

Each skill owns defaults, typed options and references. The executor selects task-relevant settings using user intent, project configuration and defaults. Ask the user about the key task contract before work, reusing choices already confirmed in this session. Translation remains faithful and reliable; packaging requires passing static validation of current inputs.

The runtime show command previews effective settings. --config runs without a receipt; explicitly supplied --confirmation is verified and rejects stale settings. confirm and verify remain available for real user-choice snapshots. inherit and check-action also accept receipt-free execution. Existing CLI bindings still reject conflicting values.

Paths inside a skill config are relative to that config, while CLI artifact paths remain relative to the working directory. Explicit per-track, source-profile or probe-plan values override corresponding defaults; their JSON files are registered in `context` and fingerprinted in the effective configuration and any optional receipt. Changing one skill does not invalidate an unrelated skill's confirmed settings. Shared skills receive the matching `inherit` output and do not repeat the same questions; their non-PC-98 use remains unchanged.

The machine configuration checked by `doctor.py` remains separate. Game codecs, native renderers, driver execution, chip synthesis and release installers remain project-provided. Correctness constraints are not optional toggles.

The optional project-level `translation_options` group shares typed backend, model-budget and gap-exchange settings between translation and release coordination. `local-openai` calls an explicitly selected loopback OpenAI-compatible service; it generates pending candidates and never approves or merges them automatically. Reviewers choose sufficient context and methods for current delivery coverage. require_two_pass, require_independent_review and require_full_read explicitly select extra method checks; all default to false. Both translation and review prioritize faithful, reliable and accurate meaning. Gap CSV import verifies source, glossary and row baselines before atomically merging accepted rows into the designated master. See the [detailed workflow](../skills/translate-pc98-text/references/gap-exchange-and-local-model.md).

启用 run_options.enable_project_vcs 后，总控检测／建立 Git 或本地 SVN（options.project_vcs_backend=auto|git|svn），工程文件更新只留版本库历史，不备份旧文件。初始化后须提交修改前基线，详见[用法](../skills/build-pc98-release/references/project-version-control.md)。

translation_options.text_csv_layout=minimal 提供 ID、原始偏移、初翻、二次翻译、最终文本五列视图，完整身份在配套文件中，详见[格式与回导](../skills/build-pc98-text-toolchain/references/minimal-csv.md)。translation_options 与文本模块也共享此布局。

[OP 静态校验](../skills/build-pc98-text-toolchain/references/op-static-audit.md)是固定验收要求：必须解析最终编码流并比较源控制符。翻译配置 op_report 为空、过期或不完整时不能报告静态完成；允许动态检查和跳过校对的开关都不豁免。
