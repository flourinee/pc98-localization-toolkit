# PC-98 协作流程与配置说明

十个 PC-98 专用技能各自维护带类型校验的配置和参数表，四个通用支撑技能自动继承调用方的对应设置。Agent 在执行任务时，先核对用户目标、当前工程配置和上游交接结果，常规工具调用、文件阅读顺序和分批处理直接自主完成，不需要每一步反复询问。

## 一句话选工作方式

第一次开工，在仓库根目录运行 `python skills/pc98-runtime/pc98_options.py init --preset standard --out-dir work/options`。将 standard 换成需要的档位。已有配置就接着用，重新初始化不会覆盖它。

| 预设 | 适合什么时候用 | 和常规流程有什么区别 |
|---|---|---|
| poc | 先提取和静态试跑 | 不启动游戏，本地模型按窗口读上下文 |
| standard | 日常翻译和校对 | 默认严格核验证据并独立审校 |
| release | 准备交付 | 还要核对全文阅读记录，严格检查回插位置，项目验证要求所有选定阶段完成 |
| trust-ai | 希望沿用原来的验收方式 | 只跳过新增的阶段检查，原有证据登记、哈希、OP 和冲突检查都保留 |

四档都保留独立审校。允许译者自校时加 `--review self`，自校也要有审校记录。单独切换项目验收用 `--evidence-policy strict` 或 `--evidence-policy trust-ai`，可与任意档位组合。预设不会替作者同意改写、代填原件或决定发布范围。

下一步用 `python skills/build-pc98-release/scripts/project_manifest.py init --name GAME --manifest work/build.json --config work/options/project.json` 建立项目。后续工具继续传同一个 `--config`。项目验收方式保存在构建清单里，后续换配置不会默默改掉它。详见[各步交什么](../build-pc98-release/references/stage-checks.md)。

## Agent 首读范围

动手前先看已确认的项目配置、当前主清单版本和交接单里的待办记录 ID。只要已有检查报告仍然有效（输入哈希未变），优先读取与当前任务直接相关的条目，遇到疑问再按需展开关联文件。原始二进制和完整大日志留在本地按需查询，不要直接整表贴进对话；但按需查阅不能替代规定的独立校对、逐句核对或全文通读。

| 任务 | 先看什么 | 什么时候扩大读取范围 |
|---|---|---|
| 补译与称谓核对 | 目标行的 CSV ID、同路线前后文、说话人与听话人、命中的术语 | 指代不明、跨文件跳转、角色身份不清或术语规则冲突 |
| 文本框排版 | 窗口宽高、动态变量样本、第一处越界位置 | 跨段落不翻页连续输出、清屏指令未确认、实机绘字宽度不一致 |
| 语音匹配 | 语音片号、所属场景、待处理状态 | 存在歧义时交给人工试听确认，默认不把音频发给模型 |
| 存档迁移 | 游戏版本、存档槽位、返回地址与偏移映射表 | 版本号不明、调用栈有残留数据或校验和不一致 |
| 目标构建 | 目标依赖关系、变更原因、报错的记录 ID | 依赖链不完整、影响范围不清或准备做最终打包验收 |

支持分类日志的命令建议带上 `--log-dir` 输出到新的运行目录；查看已有结果时先跑 [report_view.py](report-views.md) 看默认摘要，再按记录 ID、文件名、页号或问题类型筛选明细。遇到检查不通过时必须回到对应的完整数据进行排查，不能只看摘要里的前几条就下结论。阶段交接时记清楚当前版本、已确认配置、本次改动、未决问题、报告路径和下一步命令，避免下游重复询问。

## 技能的第一步

1. 阅读当前任务、项目配置和上游交接记录，确认游戏版本、原始输入文件及本次要交付的内容。
2. 同一会话里负责人已经定好的选项直接沿用；对影响本次构建但尚未敲定的关键问题，一次性列出当前值、影响和建议值请负责人确认。配置模板里的默认值仅代表常见初值。
3. 把确认好的选择写入项目配置文件，运行 `pc98_options.py show --config ...` 核对最终生效值；临时通过命令行参数覆盖的项也顺手记明。
4. 向后续模块传递同一套配置；只有当任务范围、原始输入或交付形态发生变化时，才补充确认受影响的选项。

### 开工前询问作者的问题

从下表挑出与当前任务相关的问题即可，对应的配置键名和默认值见下方[八项运行开关](#run-options)。

如果项目涉及模块较多，可以把[完整开工问卷（35 项，5 列 CSV）](assets/build-questions.template.csv)复制到工程目录，用表格软件以 UTF-8 打开并开启自动换行；也可以配合[开工问卷辅助提示词](assets/build-questions-gpt-prompt.md)引导填写，或将填好的表格转换成配置文件：

1. 先按 `分类与时机` 筛出本次涉及的条目：命中的 `【必答】` 项在开工前确认，`【按需】` 项在启用对应功能时确认，`【可选】` 项按需补充，无关行留空或填 `N/A`。
2. 在 `开发者回答与备注` 列直接写决定，可顺带附上原文件哈希、报告路径或待查线索。字符编码、保留字节、分区结尾规则和调色板格式应以逆向或实测结果为准；本地模型鉴权只填环境变量名，不要写入明文密钥。
3. 回复“采用默认”既可以填在单行里，也可以针对一组已列出的选项一次性确认；协调者按编号回显具体生效值后，再集中追问未决项。同一行包含多个键时可写 `键=值` 并注明“其余默认”（例如 `FONT-01` 选模拟器外挂字库且只出一套时，还需指明目标模拟器）。详见[默认回复与追问示例](assets/build-questions-gpt-prompt.md#采用默认的回复示例)。
4. `run_options.*` 与 `translation_options.*` 写入项目总配置 `project.json`，`<技能名>.options.*` 与 `<技能名>.context.*` 写入对应技能配置文件（“未绑定”表示暂未指定上下文路径，“项目约定”记入项目说明文档），写完后用 `pc98_options.py show --config ...` 复核。

举个例子：即使整包汉化大部分采用默认开关，仍需先通过 `PROJ-01` 明确原盘基线、通过 `PROJ-04` 明确测试环境；`TRANS-06`（`allow_localized_adaptation`）默认为 `null`，表示负责人尚未表态——此时可以先做脚本提取和上下文准备，但在正式生成译文前必须拿到明确答复。

| 什么时候问 | 需要向负责人确认的问题 |
|---|---|
| 启动新项目或接手旧项目 | 以哪个游戏版本、哪份原盘文件或哪次已有记录为准？这次准备交付哪些文件？ |
| 制作中文字库 | 改游戏内置字库还是用模拟器外挂字库？如果用外挂字库，只出单一模拟器格式还是同时生成 NP2 和 DOSBox-X 两套？ |
| 翻译或补译剧本 | 目标语言和翻译后端选什么？是否允许派发子代理？默认走“一遍翻译 + 独立校对”，本次是否改为跳过校对、额外加一轮润色翻译，或要求全文通读留证？同时确认下方的[本地化调整选项](#正文分离与开发者选择)。 |
| 附加资源处理 | 本次是否需要重建音乐、导出 CG 或直接生成新 HDI 镜像？只对勾选的内容确认模板与适配器。 |
| 实机测试与版本管理 | 是否允许启动模拟器或原程序做动态验证？工程文件用现有仓库、Git 还是本地 SVN 管理？ |

## 基本质量要求

1. 开工时按[技能的第一步](#技能的第一步)落实影响交付范围的关键选项。
2. 翻译和校对统一遵循[翻译质量与取舍标准](../localize-game-text-two-pass/references/translation-quality.md)。
3. **先过静态检查，再正式打包。** 无论是文本编码、操作码回读、跳转地址重定位，还是磁盘分区、索引图像、字库覆盖率与开源字体署名，都应先通过对应的离线校验工具，再进入最终打包和发布。

正式翻译前需要先完成全游戏原文提取核查，由文本模块确认文件清单、原文索引和覆盖范围没有遗漏；详见[全游戏提取核查说明](../build-pc98-text-toolchain/references/full-extraction-gate.md)。

旧版 v1 技能配置文件仍可直接读取：已废弃的 `options.actions` 会在标准错误输出一条提示并自动忽略，其余字段照常生效。重复运行 `init` 不会覆盖已有配置文件。命令行里显式传入的列表参数会替换配置文件中的同名列表，多次重复传入同一参数时按输入顺序保留。

<a id="八项首步运行开关"></a>

<a id="run-options"></a>

## 八项运行开关

项目级 `run_options` 包含八个布尔开关和一个字库部署模式：

| 配置键 | 默认值 | 说明 |
|---|---|---|
| `build_both_emulator_fonts` | `false` | 为 `true` 时同时生成 NP2 与 DOSBox-X 两套模拟器字库；否则只按项目选定的单个目标生成 |
| `translation_subagents` | `true` | 允许按需委派翻译与校对子代理；设为 `false` 时由当前主 Agent 自行完成 |
| `skip_second_pass_and_review` | `false` | 设为 `true` 时只做初稿翻译和静态技术检查，跳过校对（同时自动关闭默认审校要求） |
| `allow_runtime_checks` | `true` | 允许在任务范围内启动模拟器或离线 CPU 探针做动态验证；`false` 时只做静态文件检查 |
| `build_music` | `false` | 将音乐重建与音频成品核查纳入本次任务 |
| `extract_cg` | `false` | 将游戏 CG 批量导出纳入本次任务 |
| `build_hdi_image` | `false` | 按 HDI 模板直接构建并校验可运行的发行镜像 |
| `enable_project_vcs` | `false` | 启用工程目录的 Git 或本地 SVN 提交管理 |
| `font_deployment` | `emulator` | 可选 `emulator`（模拟器外挂字库）或 `embedded`（游戏内置字库，不能与双模拟器字库同时开启） |

`embedded` 模式的资源接入与取字补丁要求见[内置字库说明](../build-pc98-fonts/references/embedded-fonts.md)，工程版本提交规范见[工程版本管理](../build-pc98-release/references/project-version-control.md)。

## 正文分离与开发者选择

翻译前会先按[控制符分离与还原说明](../localize-game-text-two-pass/references/text-structure-roundtrip.md)把内嵌控制符拆到结构文件中，只把纯文本交给译者和校对者。

开始翻译前需向负责人确认：在忠实传达原意的前提下，是否允许调整台词先后顺序或语序、拆分或合并相邻条目、补充贴合语境的口语或简短注释，并相应改动控制指令（即使原文与译文不再严格一一对应）？

这项决定记录在 `translation_options.allow_localized_adaptation` 中，取值为 `null`（默认，表示待确认）、`false` 或 `true`。常规 CSV 与静态校验工具处理一一对应的条目；一旦启用跨条目拆合或控制指令改写，需由项目适配器按源到目标的映射表和控制变更计划来重建脚本。详见[正文与控制分离说明](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)与[本地化调整说明](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 审校方式选项

`translation_options` 提供三项审校要求开关（均与显式传入的 `skip_second_pass_and_review=true` 互斥；当仅开启 `skip_second_pass_and_review=true` 时，继承的默认审校要求会自动关闭）：

| 配置键 | 默认值 | 启用后的要求 |
|---|---|---|
| `require_independent_review` | `true` | 审阅者与译者必须为不同执行者（`review_agent != translation_agent`）；若关闭子代理导致同一执行者自校，需显式设为 `false`，否则审计会单独提示独立审阅缺口 |
| `require_full_read` | `false` | 要求在账本中登记绑定当前上下文哈希的全文与术语表通读记录 |
| `require_two_pass` | `false` | 旧版兼容开关；仅在用户明确要求额外做第二遍翻译润色时启用，常规校对不计为第二遍翻译 |

默认流程保持 `require_two_pass=false`、`skip_second_pass_and_review=false`、`require_independent_review=true`，即“一遍翻译 + 独立校对”。只有用户明确要求两遍翻译时，新建工程才会加入独立的 `polish` 阶段；已有老工程保持原有的阶段图与历史记录不变。

## 初始化配置、优先级与命令行覆盖

以下命令在仓库根目录执行（安装到技能目录后，把 `skills` 换成实际安装路径）：

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
python skills/pc98-runtime/pc98_options.py init --skill rebuild-pc98-images --out-dir work/image-options
python skills/pc98-runtime/pc98_options.py show --config work/options/project.json
python skills/rebuild-pc98-images/scripts/indexed_compare.py before.png after.png --out-dir work/comparison --config work/image-options/project.json
```

参数生效优先级从低到高依次为：**内置参数默认值 → 单个技能配置 `options` → 项目总配置 `run_options` / `translation_options` → 命令行显式传入的参数**。`--config` 同时提供默认选项和 `context` 文件路径绑定；加上 `--show-options` 可以只打印最终生效参数而不实际执行任务。

## 翻译后端与补译设置

`translation_options` 还负责配置 `translation_backend`（`agent` 或 `local-openai`）、目标语言、OpenAI 兼容接口地址与请求预算、补译目标列以及 `text_csv_layout`（`full` 或 `minimal`）。本地模型调用与补译导回步骤详见[补译与本地模型说明](../translate-pc98-text/references/gap-exchange-and-local-model.md)。

## 通用支撑技能的参数继承

```sh
python skills/pc98-runtime/pc98_options.py inherit --config work/options/project.json --skill translate-pc98-text --shared localize-game-text-two-pass
```

`inherit` 子命令（或 Python 接口 `inherit(entries, skill, shared)`）会提取调用方技能与通用支撑技能共用的生效选项及上下文文件路径。

## 各技能参数文档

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
