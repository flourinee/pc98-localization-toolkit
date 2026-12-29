# PC-98 执行契约与配置

十个 PC-98 技能维护独立的配置和参数表，四个共享技能复用调用者的相关设置。执行者根据用户目标、当前项目和有效上游交接完成工作，自主安排常规参数、工具、阅读、批次与工作顺序。

## Agent 首读范围

先核对已确认的配置、当前主清单版本与交接中的未决 ID。已有有效证据时仅取本次任务相关项，按需展开关联文档。原始文件和完整报告留在本地。不能用浏览摘要代替规定的独立验收、逐句审校或全文阅读。

| 任务 | 先看 | 何时扩大读取 |
|---|---|---|
| 补译与称谓 | CSV 目标 ID、同路径前后文、角色对象和命中术语 | 先行词缺失、跨页、身份不明或规则冲突 |
| 排版 | 窗口规格、变量样本、第一处越界 | 跨块持续输出、未知清屏、实际绘字不一致 |
| 语音 | 片号、场景、待办状态 | 有争议时交人工核听，默认不向 Agent 发送媒体 |
| 存档 | 版本、槽位、返回位置及映射 | 版本未知、栈残留或校验冲突 |
| 构建 | 目标依赖、变更原因、失败 ID | 依赖不完整、影响不明或需要最终验收 |

对支持分类日志的命令默认用 `--log-dir` 指向新的运行目录；仅看已有结果时使用 [report_view.py](report-views.md) 的默认摘要，再按 ID、文件、页号和类型取详情。检查失败时回到相应完整证据，不能只看首屏条数。Agent 不主动粘贴整表、完整运行历史或二进制内容。交接时记录版本、当前选择、变化、未决事项、报告位置和下一条命令，避免再次询问已解决的问题。

## 技能的第一步

1. 读取任务、当前项目配置和上游交接，核对游戏版本、原始输入及交付目标。
2. 复用本次会话中作者已经明确的选择。对影响本次构建且尚未确定的项，一次列出当前值、影响和建议值，请作者选择。模板默认值用于说明选项。
3. 将实际选择写入项目配置，用 `pc98_options.py show --config ...` 核对生效值。记录临时的命令行覆盖。
4. 向下游传递同一组选择。只有范围、输入或构建方式变化时才补问受影响项。

### 开工前询问作者的问题

从下表选出本次工作涉及的问题。对应配置键和默认值见[八项运行开关](#run-options)。

复杂项目可将[完整开工问卷（35 项，5 列精简 CSV）](assets/build-questions.template.csv)复制到工程目录，用表格软件按 UTF-8 打开并启用自动换行；也可搭配[开工问卷 GPT 提示词](assets/build-questions-gpt-prompt.md)引导填写或把已填表格转为项目配置。

1. 先按 `分类与时机` 筛选本次范围：命中的 `【必答】` 项须在开工前确定，`【按需】` 项在启用对应功能时确定，`【可选】` 项按项目需要补充；未涉及的行可留空或在 `开发者回答与备注` 填 `N/A`。
2. 在 `开发者回答与备注` 一栏直接写决定，并顺手附原件哈希、报告路径、证据或待查项。编码、保留码、分区尾界和调色板格式优先从项目证据取得；模型鉴权只记环境变量名，不写明文密钥。
3. “采用默认”可以写在单行回答里，也可以口头回复一组已展示的选项。协调员按编号回报已确认的具体值，再集中追问剩余问题。多键行可写 `键=值` 并注明“其余采用默认”。例如 `FONT-01` 选模拟器字库且只交付一套时，还需写明具体目标。见[默认回复与冲突追问示例](assets/build-questions-gpt-prompt.md#采用默认的回复示例)。
4. `run_options.*` 与 `translation_options.*` 写入项目索引，`<技能名>.options.*` 与 `<技能名>.context.*` 写入对应技能配置，“未绑定”表示默认未指定上下文文件，标为“项目约定”的行记入项目说明。落地后用 `pc98_options.py show --config ...` 核对生效值。

例如整包汉化采用默认方式后，仍需由 PROJ-01 确定原件、由 PROJ-04 确定验收环境。TRANS-06 的默认值 `null` 表示作者尚未决定，可先做提取，生成新译文前须取得明确回答。其余证据和互斥项按[协调提示词](assets/build-questions-gpt-prompt.md)逐项核对。

| 何时询问 | 向作者确认 |
|---|---|
| 开始或续做项目 | 以哪个版本、哪些原件或已有验收记录为基线？本次要交付哪些产物？ |
| 构建字库 | 用游戏内置资源还是模拟器字库？选择模拟器字库时，要单一目标还是同时交付 NP2 和 DOSBox-X 两份？ |
| 翻译或补译 | 目标语言和后端是什么？允许子代理吗？默认一遍翻译后校对，本次是否另选跳过校对、额外翻译、独立审阅或全文阅读取证？同时确认[本地化调整选择](#正文分离与开发者选择)。 |
| 选择构建内容 | 是否重建音乐、提取 CG 或构建 HDI？只对选择的产物确认模板及适配器。 |
| 验收和工程历史 | 可否运行游戏、原驱动或模拟器验证？工程使用现有历史、Git 还是本地 SVN？ |

## 核心工作流要求

1. 按[技能的第一步](#技能的第一步)确认影响交付的选择。
2. 翻译与校对执行共享的[质量与取舍契约](../localize-game-text-two-pass/references/translation-quality.md)。
3. **打包前静态通过。** 正式打包采用已通过适用静态检查的候选产物（文本编码／OP／控制和指针语义，以及磁盘、图像、字库和源码包各自的格式、容量、覆盖与来源检查）。

全游戏原文完整提取是翻译的输入契约，文本模块负责源清单、原文索引和覆盖结论；见[完整提取契约](../build-pc98-text-toolchain/references/full-extraction-gate.md)。

旧 v1 技能配置可以直接读取。`options.actions` 已停用，读取时会向标准错误提示；其他设置继续生效。再次运行 `init` 时，已有配置会受到保护。显式传入的列表参数替换配置列表，重复的命令行参数按输入顺序保留。

<a id="八项首步运行开关"></a>

<a id="run-options"></a>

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

翻译按[结构分离与回插契约](../localize-game-text-two-pass/references/text-structure-roundtrip.md)准备纯正文及结构数据。

翻译前向开发者询问：是否允许在准确反映原意的基础上调整文本出现顺序、语序，补充符合语境的俚语或短注释，并相应调整控制符，即使原文与译文不再逐条对应？

`translation_options.allow_localized_adaptation` 采用 null / false / true（默认 null 表示待确认）。重排、拆分合并和控制改写由项目适配器按源／目标映射及控制变更计划实现；通用 CSV 和 OP 工具执行固定对应契约。见[分离接口](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)和[调整交接](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 可选审校方法

`translation_options` 可统一设置以下布尔项（默认均为 false，与 `skip_second_pass_and_review=true` 互斥）：

| 配置键 | 启用后的要求 |
|---|---|
| `require_two_pass` | 旧兼容选项；仅在用户另行明确要求额外翻译时记录实际工作，校对不算第二遍 |
| `require_independent_review` | 实际审阅者与翻译者不同 |
| `require_full_read` | 完整源文与术语表的阅读记录绑定当前上下文 |

默认 `require_two_pass=false`、`skip_second_pass_and_review=false`。用户明确要求额外翻译时，配置化项目才启用 `polish` 阶段。旧项目图按实际选择协调，保留历史记录。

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
