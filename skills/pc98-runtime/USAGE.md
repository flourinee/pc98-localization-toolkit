# PC-98 运行配置与首步确认

十个 PC-98 技能分别维护 `config/defaults.json`（可复制的配置）、`config/options.json`（类型、范围、默认值、消费位置）和 `references/options.md`（选择依据）。`pc98-runtime` 只是共同运行库，没有 SKILL.md，不增加额外的技能入口。

## 技能的第一步

1. 读取当前技能的选项说明、用户任务和已有项目配置。先确定本次 `actions`，再汇总这些动作会用到的参数和项目 plan/profile 明确覆盖值。可以读取输入、检查路径和生成预览；业务执行等到相应选项明确之后。
2. 当前会话已经明确的选择直接复用，包括用户说“按这份配置执行”的完整配置。默认模板、文件存在、旧确认记录或等待超时本身不代表本次用户已经选择。对其余选项集中展示“当前值／影响／建议值”，一次询问；不要逐个参数反复提问，也不要询问未启用功能的参数。
3. 保存实际选择，运行 `show` 核对有效配置。确认记录引用实际用户回复或先前会话指令；不得凭空写“用户已确认”。只有参数、启用动作或绑定的计划发生变化时，才补问受影响的未确认内容。记录只是选择的可追溯快照，不是权限令牌，也不证明用户真的回复过。
4. 按 `actions` 执行，对项目实现的操作传入相应配置和上下文。内置工具用 `--config` 和 `--confirmation`。调用共享技能时传递 `inherit` 的结果，复用确认；新问题才补充询问。发现源身份不匹配、缺少适配器或实际工具不支持所选模式时说明限制，不擅自换模式。

配置选择不扩大任务授权：例如启用 IDB 标注、外部交接或发行操作，仍须有当前任务的相应授权。哈希、无损写回、未知记录、控制语义和许可检查没有关闭开关。跳过语义校对或动态原生验证时如实记录覆盖范围。

全游戏原文必须全部提取并通过来源／覆盖核验，之后才可开展翻译。未满足时，所有术语译名、初翻、复译、校对、补译、交接和回写活动标记 blocked（full-source-extraction-incomplete），禁止翻译子代理及本地模型请求。它是[固定前置条件](../build-pc98-text-toolchain/references/full-extraction-gate.md)，不新增开关，也不能由 skip_second_pass_and_review、translation_backend、translation_subagents 或 allow_runtime_checks 豁免。现有配置的执行计划只说明选定角色和动作，不证明提取已完成。

## 八项首步运行开关

项目索引现在支持 `run_options`，首步优先确认与本次任务相关的开关。用户任务已明确的值直接复用，例如“只做初翻，不调用子代理”已经确定两个翻译开关。以下是模板默认值，不代表本次已获得用户选择或执行授权：

```json
"run_options": {
  "font_deployment": "emulator",
  "build_both_emulator_fonts": false,
  "translation_subagents": true,
  "skip_second_pass_and_review": false,
  "allow_runtime_checks": true,
  "build_music": false,
  "extract_cg": false,
  "build_hdi_image": false,
  "enable_project_vcs": false
}
```

除下面八项布尔开关外，`run_options.font_deployment` 接受 `emulator`（默认）或 `embedded`，统一覆盖字库和发行模块。`embedded` 选择游戏自带字库及项目加载／取字适配，执行计划的 `emulator_font_targets` 为空；它不能与 `build_both_emulator_fonts=true` 同时使用。缺省字段保持旧模拟器字体流程，不改变字形来源或运行检查开关。详见[内置字库](../build-pc98-fonts/references/embedded-fonts.md)。

| 开关 | 启用后的行为 | 关闭后的行为 |
|---|---|---|
| `build_both_emulator_fonts` | 分别构建 NP2、DOSBox-X 字库，分别记录格式和产物证据 | 只保留项目原定目标；未指定时确认单个目标 |
| `translation_subagents` | 初翻用子代理；需要校对时用不同的独立子代理 | 初翻及需要的复译／校对全部由主执行者完成 |
| `skip_second_pass_and_review` | 跳过二次翻译、润色与语义校对，保留初翻和静态检查 | 按范围执行复译、润色和校对 |
| `allow_runtime_checks` | 允许任务范围内的游戏、原驱动、原生消费者或模拟器验证 | 不启动动态检查，保留静态检查与可复用的既有证据 |
| `build_music` | 项目加入音乐重建及音频验收 | 不额外构建音乐；仍可检查已有音频 |
| `extract_cg` | 项目加入 CG 提取及图像验收 | 不额外导出 CG；仍可比较或按任务回插已有素材 |
| `build_hdi_image` | 发行流程加入 HDI 模板核验、构建与静态验收 | 不额外构建 HDI；独立磁盘操作和 FDI 构建不受此开关限制 |
| `enable_project_vcs` | 为工程复用／建立 Git 或本地 SVN，所有工程文件更新使用版本库且不备份旧文件 | 不自动建库，沿用项目原有版本／恢复策略 |

这些键也在对应技能的独立配置中提供。优先级为：参数表默认值 → 技能配置 `options` → 项目索引中明确写出的 `run_options`。项目索引未写的键仍用本模块配置；写出的键统一覆盖对应模块，`show` 在 `project_overrides` 中列明来源，并用 `execution_plan` 列出实际启用／禁用的动作。修改项目级开关会使受影响模块的确认失效，其他模块仍可复用。

`init` 只把已选模块支持的设置放入项目索引；包含字库或发行模块时同时写入 `font_deployment`。旧项目索引不含 `run_options` 或新字段时仍可读取。请在一个位置修改本次选择，避免在项目层和模块层设置相反值。

翻译两个开关的组合如下：

| 子代理 | 跳过复译／校对 | 执行范围 |
|---|---|---|
| true | false | 初翻子代理、第二遍及独立校对子代理 |
| false | false | 主执行者完成初翻、第二遍与校对；不宣称独立审校 |
| true | true | 只委派初翻，主执行者进行静态检查 |
| false | true | 主执行者初翻并做静态检查 |

跳过校对时，审计允许不提供 ledger，返回 `completion_scope=mechanical-only` 和 `review_complete=false`；退出成功只说明所选静态检查通过。非跳过模式仍核验真实审校记录与当前文本指纹。`translation_final` 是实际采用的构建文本，不是审校完成证明；工具不自动复制初稿或补填审校身份。

固定 OP 校验读取最终编码消费者流，逐项检查文本解析边界和源控制符、参数、顺序、目标。翻译统一审计的 ok 和 static_checks_complete 只有在当前 --op-report／op_report 有效时才可通过；null 或过期报告均为未验证。旧 CLI、最小 CSV 和跳过校对模式都不豁免。见[OP 校验用法](../build-pc98-text-toolchain/references/op-static-audit.md)。

动态检查关闭后，Python 数据校验、离线编解码、Pillow 像素检查、FFmpeg 音频文件验收、容量和哈希检查照常执行；它们不运行目标游戏。需要启动目标程序的构建步骤不能借“构建”绕过限制，应列为受阻。不要把未运行的原生验证标记为通过。

配置化的 `run_probe.py` 会在启动之前执行动态开关检查，`--check` 仍只读。自定义项目执行器使用同一确认结果检查动作，检查命令本身不执行项目程序：

```sh
python skills/pc98-runtime/pc98_options.py check-action --config work/options/project.json --confirmation work/options/confirmed.json --skill debug-pc98-dosbox-x --action runtime-check
python skills/pc98-runtime/pc98_options.py check-action --config work/options/project.json --confirmation work/options/confirmed.json --skill rebuild-pc98-music --action reconstruct
python skills/pc98-runtime/pc98_options.py check-action --config work/options/project.json --confirmation work/options/confirmed.json --skill rebuild-pc98-images --action export
```

开启一个功能不会替代 `actions` 的具体范围选择；两者都必须允许对应动作。双字库输出仍由项目适配器实现；项目清单用两个独立阶段要求两套产物。内置工具不会把中性字形冒充 NP2/DOSBox-X 格式，也不会因为开关为 true 就发明游戏音乐或 CG 的编码器。

HDI 自动分配／扩容由磁盘模块的 allocation_policy=resize-chain、capacity_policy=grow-hdi 控制，max_image_bytes 约束完整输出大小。build_hdi_image 选择是否构建 HDI，容量策略决定如何使用目标模板。总控复用磁盘模块的已确认值，按输出报告的新容量与分区模式验收。见[动态扩容用法](../build-pc98-disk-toolchain/references/hdi-growth.md)。

启用工程版本管理时，总控选择 project_vcs_backend=auto|git|svn，显式指定 --project-root，并在每次更新前后提交本次明确文件。auto 优先复用已有仓库，新工程优先 Git；SVN 新建需要 svn 与 svnadmin。初始化不是基线提交，缺少环境或提交失败必须如实报告。配置、脚本、文本、字库、报告和构建产物都遵守不备份旧文件的策略；不可变原始输入与必要的临时事务暂存继续保留。详见[工程版本管理](../build-pc98-release/references/project-version-control.md)。建议把工程运行配置放在工程自己的 options/ 内并纳入该工程的版本库。

## 创建十份独立配置

以下命令在仓库根目录运行，Windows PowerShell 与 Linux 均可使用。安装后将 `skills` 换成安装目录。目录须为新目录；工具不会覆盖已有配置。

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
```

得到 `work/options/project.json` 和十个独立的 `技能名.json`。只需要一个模块时：

```sh
python skills/pc98-runtime/pc98_options.py init --skill rebuild-pc98-images --out-dir work/image-options
```

项目索引引用独立配置文件，用 run_options 统一指定八项开关，用 translation_options 统一指定翻译后端和补译参数；模块自己的其他参数仍相互独立。仓库根目录的 `run-options.example.json` 展示完整索引，但它引用仓库默认模板，仅用于查看，不要直接改已安装模板。

例如 `work/image-options/rebuild-pc98-images.json`：

```json
{
  "format": "pc98-skill-options-v1",
  "skill": "rebuild-pc98-images",
  "options": {
    "actions": ["compare"],
    "compression": "preserve",
    "previews": false,
    "png_compress_level": 6
  },
  "context": {}
}
```

所有路径相对**各技能配置文件所在目录**解析，含覆盖层数组；CLI 输入／输出路径仍相对当前工作目录。支持 UTF-8 BOM，拒绝重复 JSON 键、未知键、错误类型、枚举外值、重复列表项和越界数值。配置中的布尔值是 `true/false`，空值是 `null`；不会执行 shell、环境变量或字符串插值。

## 查看、确认、执行

```sh
python skills/pc98-runtime/pc98_options.py show --config work/image-options/project.json
```

先向用户汇总本次比较、是否预览等相关设置。获得回复后，或当前会话已明确这些设置时，记录真实指令；下面的 decision 文字仅是命令示例，不是预先存在的用户确认：

```sh
python skills/pc98-runtime/pc98_options.py confirm --config work/image-options/project.json --confirmation work/image-options/confirmed.json --decision "引用本次用户对比较范围和预览选项的实际选择"
python skills/pc98-runtime/pc98_options.py verify --config work/image-options/project.json --confirmation work/image-options/confirmed.json
python skills/rebuild-pc98-images/scripts/indexed_compare.py before.png after.png --out-dir work/comparison --config work/image-options/project.json --confirmation work/image-options/confirmed.json
```

`confirm` 只写新文件；变更后的确认用新文件名，保留旧记录。不修改业务输入。`verify` 和 `show` 只读。参数变化使本模块的旧记录失效；项目中其他模块的匹配记录可继续使用：

```sh
python skills/pc98-runtime/pc98_options.py verify --config work/options/project.json --skill build-pc98-text-toolchain --confirmation work/options/confirmed.json
```

工具的 `--show-options` 解析实际命令并显示设置后退出，不创建业务输出，不启动模拟器，也不需要确认记录。工具所需的输入／输出参数仍需提供；只看配置用上面的 `show`。

```sh
python skills/rebuild-pc98-images/scripts/indexed_compare.py before.png after.png --out-dir work/comparison --config work/image-options/project.json --show-options
```

## 优先级、计划与兼容

有效配置先取该技能参数表默认值，再应用 `options`，最后应用项目索引明确写出的 `run_options` 和 `translation_options`。文件可以只写需要修改的键；推荐保留完整模板便于阅读。实际项目计划或来源 profile 中的明确值优先于对应的默认参数，且必须通过工具本来的语义校验。

在配置执行模式下，绑定到配置的 CLI 参数只能重复同一个值，不能临时偷偷覆盖。例如已确认 `encoding=shift_jis` 时再传 `--encoding gbk` 会拒绝；先改配置、展示变化并复用或补充确认。可重复 CLI 列表参数会按原 argparse 语义追加；配置已经列出的数组无需再次传入，重复造成不同值会拒绝。

plan/profile 通过 `context` 绑定，记录路径、文件哈希和 JSON 内容。例如音频配置：

```json
{
  "format": "pc98-skill-options-v1",
  "skill": "rebuild-pc98-music",
  "options": {"actions": ["audit"], "decode_timeout_seconds": 180},
  "context": {"audio_plan": "../audio-validation.json"}
}
```

仍在 CLI 提供 `--plan work/audio-validation.json`。它必须指向 `context.audio_plan` 的同一文件，不能仅传一个同名计划。音频每轨的 `decode_timeout_seconds`、时长容差、尾音、淡出和满幅阈值覆盖默认值。多来源字体的每个 source 覆盖缺省索引、渲染模式、阈值和偏移。调试 plan 的 timeout/cycles/font 设置同样覆盖配置默认值。首步确认须包含这些覆盖值；文件变化后旧记录失效。

逆向范围、图像/音乐适配器和画布 recipe 属于工作流参数：内置工具保存并核验选择，代理和项目适配器负责使用它们。驱动、芯片合成、原生重插、发行构建器不是此配置库新增的执行功能。目录、几何、格式魔数、源哈希、字号证据或分支关系不能由默认配置猜测。

**不传 `--config` 的旧 CLI 和 Python API 保持兼容**，供原有项目脚本与独立字体源码包使用；这条路径不产生确认记录。运行技能时仍须执行首步选项确认，不能把旧 CLI 当作跳过用户选择的办法。独立字体源码包保留直接 CLI 和已解析的来源参数，完整技能配置入口随整个工具集发行。

根目录 `config.example.json` / `config.local.json` 继续用于机器环境检查（IDA、DOSBox-X、FFmpeg），与运行选项分开。`doctor.py` 不自动读取运行选项，运行工具也不隐式导入机器配置；将实际要使用的值显式写进运行配置或相应 CLI。不要把本地路径、项目数据及确认记录提交到公开仓库；示例使用的 `work/` 已被忽略。

## 翻译后端与补译配置

`translation_options` 是可选的具名参数组，不是布尔开关组。它覆盖 `translate-pc98-text` 和 `build-pc98-release` 支持的同名设置；text_csv_layout 还覆盖文本模块，不向字体等无关模块注入参数。旧项目索引没有该组仍可读取。`init` 选到翻译或发行模块时生成该组；修改后端或模型等参数会使这两个消费模块的旧确认失效，无关模块可以复用。

```json
"translation_options": {
  "translation_backend": "local-openai",
  "target_language": "简体中文",
  "local_api_base": "http://127.0.0.1:1234/v1",
  "local_model": "填写本地服务实际提供的模型 ID",
  "gap_include_suspects": false,
  "gap_target_field": "translation_final",
  "text_csv_layout": "minimal"
}
```

text_csv_layout 默认 full；minimal 的 CSV 恰好五列：id、offset、translation_draft、translation_second、translation_final。主清单视图附 CSV.identity.json；补译使用 batch.json 保存冻结身份，decisions.json 保存采用决定。最小格式不替代全文与术语表；详见[导出／回导说明](../build-pc98-text-toolchain/references/minimal-csv.md)。gap_target_field 可选三个阶段，本地模型只填写选定阶段的候选，不制造其他阶段成果。

默认后端是 agent。local-openai 使用本机 OpenAI 兼容 `/chat/completions`，支持 LM Studio、vLLM 和 Ollama 的兼容接口。仅选择本地后端时才需确认 API 基址、模型 ID、可选密钥环境变量和调用预算。温度、超时和重试是数值参数，JSON 模式是布尔值，模型 ID 与地址是字符串；类型和范围见[翻译参数表](../translate-pc98-text/references/options.md)。不会自动下载模型、启动服务或切换到云端。

本地后端只改变初翻候选的生成方式。前面的子代理组合表仍决定协调者和校对者：`execution_plan.translation.draft` 为 local-model，draft_coordinator 为主执行者或初翻子代理。校对启用时，校对子代理须先阅读全文和完整术语表，再逐句对照原文；所有翻译与校对以忠实、可靠、准确为首要要求。本地候选保持 pending，不自动写回或声明审校通过。每次请求发送完整上下文；超出预算即停止，不裁剪全文。

补译流程提供 scan、export、review-context 和 import。它用源身份、术语版本和逐行基线将导出的 CSV 与主清单绑定，只有 accept 行回写；冲突整批拒绝，其他主线修改保留。构建总控的配置化汉化流程在字库前安排 translation_gaps 静态关卡。完整命令、全部配置及全文审校证据格式见[漏译、回写与本地模型用法](../translate-pc98-text/references/gap-exchange-and-local-model.md)。

补译导出自动附当前项目的 HANDOFF.md。translation_options.gap_project_name 供总控与翻译共用；可选 context.handoff_notes 在翻译模块绑定项目补充说明，CLI 仍传 --handoff-notes 同一文件。交接说明使用实际来源与统计，继承所选审校设置，不复制模型端点或 API 密钥。见[单项目交接](../translate-pc98-text/references/project-gap-handoff.md)。

## 四个共享技能继承

以下共享技能都继承调用方的 enable_project_vcs，无需另行询问；启用时工程文件更新只留 Git／SVN 历史，不生成旧文件副本。共享翻译还继承 text_csv_layout；其他平台独立使用时保留原有字段和版本管理规则。

| 共享技能 | 确认来源 | 继承内容 |
|---|---|---|
| ida-mcp-reverse | reverse-pc98-ida | 连接方式、证据复用、分析范围和地址展示 |
| localize-game-text-two-pass | translate-pc98-text | 当前阶段、翻译角色／后端、目标语言、补译字段、编码、覆盖层、占位符、预算及交接方式 |
| game-compression-codecs | rebuild-pc98-music / rebuild-pc98-images | 原压缩字节保留或重压选择；真实格式参数依项目证据 |
| compose-native-font-canvas | build-pc98-fonts | 画板是否启用、原生渲染选择、偏移及 recipe |

```sh
python skills/pc98-runtime/pc98_options.py inherit --config work/options/project.json --confirmation work/options/confirmed.json --skill reverse-pc98-ida --shared ida-mcp-reverse
```

输出已确认值、原始决策引用与 context，供代理传入共享技能；它不会连接 IDA 或发送消息。多个调用者对同一共享操作给出相互矛盾的选择时报告冲突，先核实具体操作的归属，不自动以后一个覆盖前一个。共享技能独立用于其他平台时不要求 PC-98 配置。

## 按技能查阅

- [HDI/FDI 磁盘](../build-pc98-disk-toolchain/references/options.md)
- [NE 工具链](../build-pc98-ne-toolchain/references/options.md)
- [IDA 逆向](../reverse-pc98-ida/references/options.md)
- [文本提取](../build-pc98-text-toolchain/references/options.md)
- [音乐重建](../rebuild-pc98-music/references/options.md)
- [图像重建](../rebuild-pc98-images/references/options.md)
- [翻译](../translate-pc98-text/references/options.md)
- [字库构建](../build-pc98-fonts/references/options.md)
- [调试](../debug-pc98-dosbox-x/references/options.md)
- [构建发行版](../build-pc98-release/references/options.md)
