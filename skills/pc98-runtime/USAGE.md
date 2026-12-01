# PC-98 执行契约与配置

十个 PC-98 技能维护独立的配置和参数表，四个共享技能复用调用者的相关设置。执行者根据用户目标、当前项目和有效上游交接完成工作，自主安排常规参数、工具、阅读、批次与工作顺序。

## 核心工作流要求

1. **开工询问关键契约。** 新任务开始业务工作前，集中询问用户关键契约项：目标交付、工作范围与输入基线，以及会影响结果的翻译／审校和运行方式。当前会话已明确确认的项直接沿用，常规实现参数由执行者决定。
2. **翻译忠实可靠。** 保持源文事实、否定、数量、人物关系、语气和歧义，使用适用术语并覆盖约定范围。
3. **打包前静态通过。** 正式打包采用已通过适用静态检查的候选产物（文本编码／OP／控制和指针语义，以及磁盘、图像、字库和源码包各自的格式、容量、覆盖与来源检查）。

全游戏原文完整提取是翻译的输入契约，文本模块负责源清单、原文索引和覆盖结论；见[完整提取契约](../build-pc98-text-toolchain/references/full-extraction-gate.md)。

旧 v1 技能配置可以直接读取。`options.actions` 已停用，读取时会向标准错误提示；其他设置继续生效。再次运行 `init` 时，已有配置会受到保护。显式传入的列表参数替换配置列表，重复的命令行参数按输入顺序保留。

## 八项运行开关

`run_options` 中的八项布尔开关与一个字库模式枚举如下：

| 配置键 | 默认值 | 含义 |
|---|---|---|
| `build_both_emulator_fonts` | false | 构建 NP2 与 DOSBox-X 两份字库；否则使用项目目标 |
| `translation_subagents` | true | 允许按需使用翻译／校对子代理；false 由主执行者工作 |
| `skip_second_pass_and_review` | false | true 只交付初翻与静态检查，跳过复译与语义审校 |
| `allow_runtime_checks` | true | 允许任务范围内的动态验证；false 仅做静态检查 |
| `build_music` | false | 将音乐重建纳入任务 |
| `extract_cg` | false | 将 CG 导出纳入任务 |
| `build_hdi_image` | false | 将 HDI 模板、构建及读回验证纳入发行 |
| `enable_project_vcs` | false | 使用项目 Git/SVN 管理文件版本 |
| `font_deployment` | emulator | emulator 或 embedded；embedded 与双模拟器字库互斥 |

`embedded` 的资源、加载和取字接口见[内置字库契约](../build-pc98-fonts/references/embedded-fonts.md)。工程版本管理见[项目 VCS](../build-pc98-release/references/project-version-control.md)。

## 正文分离与开发者选择

翻译前由项目适配器分离正文与控制符，仅将正文交给翻译；控制字节、参数、位置和变量绑定留在结构层，构建时依据映射合并。

翻译前向开发者询问：是否允许在准确反映原意的基础上调整文本出现顺序、语序，补充符合语境的俚语或短注释，并相应调整控制符，即使原文与译文不再逐条对应？

`translation_options.allow_localized_adaptation` 采用 null / false / true（默认 null 表示待确认）。重排、拆分合并和控制改写由项目适配器按源／目标映射及控制变更计划实现；通用 CSV 和 OP 工具执行固定对应契约。见[分离接口](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)和[调整交接](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 可选审校方法

`translation_options` 可统一设置以下布尔项（默认均为 false，与 `skip_second_pass_and_review=true` 互斥）：

| 配置键 | 启用后的要求 |
|---|---|
| `require_two_pass` | 旧兼容选项；仅在用户另行明确要求额外翻译时记录实际工作，校对不算第二遍 |
| `require_independent_review` | 实际审阅者与翻译者不同 |
| `require_full_read` | 完整源文与术语表的阅读记录绑定当前上下文 |

现行流程一次翻译完成全部四项质量要求，再由校对逐项验收并作必要修正；按[质量契约](../localize-game-text-two-pass/SKILL.md#翻译质量与取舍优先级)核验严格退让门槛与 4→3→2→1 顺序。保持 require_two_pass=false、skip_second_pass_and_review=false。用户另行明确要求额外翻译时才启用旧 require_two_pass；配置化项目的 polish 阶段也仅在此时启用。其他方法选项不免除质量目标，且均与显式跳过校对冲突。旧项目图需按本次实际选择显式协调，不能伪造历史记录。

## 创建、优先级与 CLI 覆盖

以下命令在仓库根目录运行（部署后将 `skills` 替换为安装目录）：

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
python skills/pc98-runtime/pc98_options.py init --skill rebuild-pc98-images --out-dir work/image-options
python skills/pc98-runtime/pc98_options.py show --config work/options/project.json
python skills/rebuild-pc98-images/scripts/indexed_compare.py before.png after.png --out-dir work/comparison --config work/image-options/project.json
```

优先级由低到高为：**参数表默认值 → 技能配置 `options` → 项目索引 `run_options`／`translation_options` → 命令行显式参数**。`--config` 提供默认参数与 `context` 路径绑定，命令行显式传入的参数直接覆盖同名配置项。`--show-options` 预览有效参数后退出。

## 翻译后端与补译配置

`translation_options` 同时配置 `translation_backend`（`agent` 或 `local-openai`）、目标语言、OpenAI 兼容接口地址与预算、补译目标字段和 `text_csv_layout`（`full` 或 `minimal`）。本地模型请求与补译回写详见[本地模型用法](../translate-pc98-text/references/gap-exchange-and-local-model.md)。

## 四个共享技能继承

```sh
python skills/pc98-runtime/pc98_options.py inherit --config work/options/project.json --skill translate-pc98-text --shared localize-game-text-two-pass
```

`inherit`（或 Python 接口 `inherit(entries, skill, shared)`）输出调用方与共享技能共用的有效配置和上下文路径。

## 按技能查阅

- [build-pc98-disk-toolchain](../build-pc98-disk-toolchain/references/options.md)
- [build-pc98-fonts](../build-pc98-fonts/references/options.md)
- [build-pc98-ne-toolchain](../build-pc98-ne-toolchain/references/options.md)
- [build-pc98-release](../build-pc98-release/references/options.md)
- [build-pc98-text-toolchain](../build-pc98-text-toolchain/references/options.md)
- [debug-pc98-dosbox-x](../debug-pc98-dosbox-x/references/options.md)
- [rebuild-pc98-images](../rebuild-pc98-images/references/options.md)
- [rebuild-pc98-music](../rebuild-pc98-music/references/options.md)
- [reverse-pc98-ida](../reverse-pc98-ida/references/options.md)
- [translate-pc98-text](../translate-pc98-text/references/options.md)
