# 运行选项

十个 PC-98 技能现在以选项确认作为第一步，复用当前会话的明确选择，并为剩余选项集中询问。四个共享技能继承调用方的确认结果。

翻译还有不可关闭的前置条件：[游戏原文必须全部提取](../skills/build-pc98-text-toolchain/references/full-extraction-gate.md)。提取证据缺失、过期或有遗漏时，全部翻译活动标记 blocked；本地模型、子代理和跳过校对选项都不例外。

完整的格式、优先级、首步确认、plan/profile 绑定、命令示例和兼容说明见 [配置用法](../skills/pc98-runtime/USAGE.md)。该说明也会随技能安装。

首步新增八项集中选择：[同时构建 NP2/DOSBox-X 字库、翻译子代理、跳过复译与校对、允许动态检查、构建音乐、提取 CG、构建 HDI 映像、工程 Git/SVN 版本管理](../skills/pc98-runtime/USAGE.md#八项首步运行开关)。它们位于[项目配置示例](../run-options.example.json)的 `run_options`，并覆盖各技能的同名设置；动态检查开关不影响静态验证。

同组另有枚举 `font_deployment=emulator|embedded`，只统一字体与发行模块；省略时使用 emulator。embedded 必须搭配 build_both_emulator_fonts=false，使用游戏资源与项目加载／取字适配；需要两种部署成品时分别构建。实际模拟器兼容性仍按运行范围验证，不能从目标列表为空推断已经通过。配置与接口细节见[内置字库](../skills/build-pc98-fonts/references/embedded-fonts.md)。

翻译和构建总控还共用 `translation_options`：选择 agent 或本机 OpenAI 兼容模型，配置模型、地址、调用预算及补译回写字段。使用本地模型时，每次提供全文和完整术语，结果保留为待审候选。校对子代理必须阅读全文与术语表，初翻和校对均以忠实、可靠、准确为首要标准。见[补译导出／主线回写与本地模型详细用法](../skills/translate-pc98-text/references/gap-exchange-and-local-model.md)。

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

Each PC-98 skill has an independent defaults file, typed option catalog and reference. Start by selecting the actions relevant to the task and presenting their effective settings, including explicit plan/profile overrides. Reuse choices already stated in the current session; ask once for unresolved choices. Templates and elapsed time are not confirmation.

The runtime `show` command is read-only. After the user has chosen settings, `confirm --decision` records the real instruction in a new confirmation file. It is a provenance record, not an authorization token. Configured tools require `--config` and `--confirmation`, reject changed settings and reject conflicting bound CLI values. `--show-options` previews a tool invocation without executing it. Legacy CLI/API calls remain compatible when no config is supplied.

Paths inside a skill config are relative to that config, while CLI artifact paths remain relative to the working directory. Explicit per-track, source-profile or probe-plan values override corresponding defaults; their JSON files must be registered in `context` and are hashed in the confirmation. Changing one skill does not invalidate an unrelated skill's confirmed settings. Shared skills receive the matching `inherit` output and do not repeat the same questions; their non-PC-98 use remains unchanged.

The machine configuration checked by `doctor.py` remains separate. Game codecs, native renderers, driver execution, chip synthesis and release installers remain project-provided. Correctness constraints are not optional toggles.

The optional project-level `translation_options` group shares typed backend, model-budget and gap-exchange settings between translation and release coordination. `local-openai` calls an explicitly selected loopback OpenAI-compatible service; it generates pending candidates and never approves or merges them automatically. Reviewers must read the full source, existing translations and complete glossary before checking the delivery scope. Both translation and review prioritize faithful, reliable and accurate meaning. Gap CSV import verifies source, glossary and row baselines before atomically merging accepted rows into the designated master. See the [detailed workflow](../skills/translate-pc98-text/references/gap-exchange-and-local-model.md).

启用 run_options.enable_project_vcs 后，总控检测／建立 Git 或本地 SVN（options.project_vcs_backend=auto|git|svn），工程文件更新只留版本库历史，不备份旧文件。初始化后须提交修改前基线，详见[用法](../skills/build-pc98-release/references/project-version-control.md)。

translation_options.text_csv_layout=minimal 提供 ID、原始偏移、初翻、二次翻译、最终文本五列视图，完整身份在配套文件中，详见[格式与回导](../skills/build-pc98-text-toolchain/references/minimal-csv.md)。translation_options 与文本模块也共享此布局。

[OP 静态校验](../skills/build-pc98-text-toolchain/references/op-static-audit.md)是固定验收要求：必须解析最终编码流并比较源控制符。翻译配置 op_report 为空、过期或不完整时不能报告静态完成；允许动态检查和跳过校对的开关都不豁免。
