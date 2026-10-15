# PC-98 运行配置与首步确认

八个 PC-98 技能分别维护 `config/defaults.json`（可复制的配置）、`config/options.json`（类型、范围、默认值、消费位置）和 `references/options.md`（选择依据）。`pc98-runtime` 只是共同运行库，没有 SKILL.md，不增加第九个技能入口。

## 技能的第一步

1. 读取当前技能的选项说明、用户任务和已有项目配置。先确定本次 `actions`，再汇总这些动作会用到的参数和项目 plan/profile 明确覆盖值。可以读取输入、检查路径和生成预览；业务执行等到相应选项明确之后。
2. 当前会话已经明确的选择直接复用，包括用户说“按这份配置执行”的完整配置。默认模板、文件存在、旧确认记录或等待超时本身不代表本次用户已经选择。对其余选项集中展示“当前值／影响／建议值”，一次询问；不要逐个参数反复提问，也不要询问未启用功能的参数。
3. 保存实际选择，运行 `show` 核对有效配置。确认记录引用实际用户回复或先前会话指令；不得凭空写“用户已确认”。只有参数、启用动作或绑定的计划发生变化时，才补问受影响的未确认内容。记录只是选择的可追溯快照，不是权限令牌，也不证明用户真的回复过。
4. 按 `actions` 执行，对项目实现的操作传入相应配置和上下文。内置工具用 `--config` 和 `--confirmation`。调用共享技能时传递 `inherit` 的结果，复用确认；新问题才补充询问。发现源身份不匹配、缺少适配器或实际工具不支持所选模式时说明限制，不擅自换模式。

配置选择不扩大任务授权：例如启用 IDB 标注、外部交接或发行操作，仍须有当前任务的相应授权。校验哈希、无损写回、未知记录、控制语义、许可和原生验证等要求没有关闭开关。

## 创建八份独立配置

以下命令在仓库根目录运行，Windows PowerShell 与 Linux 均可使用。安装后将 `skills` 换成安装目录。目录须为新目录；工具不会覆盖已有配置。

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
```

得到 `work/options/project.json` 和八个独立的 `技能名.json`。只需要一个模块时：

```sh
python skills/pc98-runtime/pc98_options.py init --skill rebuild-pc98-images --out-dir work/image-options
```

项目索引只引用配置文件，不合并不同技能的同名键；修改一个模块不改变其他模块。仓库根目录的 `run-options.example.json` 展示完整索引，但它引用仓库默认模板，仅用于查看，不要直接改已安装模板。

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

有效配置先取该技能参数表默认值，再应用 `options`。文件可以只写需要修改的键；推荐保留完整模板便于阅读。实际项目计划或来源 profile 中的明确值优先于对应的默认参数，且必须通过工具本来的语义校验。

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

## 四个共享技能继承

| 共享技能 | 确认来源 | 继承内容 |
|---|---|---|
| ida-mcp-reverse | reverse-pc98-ida | 连接方式、证据复用、分析范围和地址展示 |
| localize-game-text-two-pass | translate-pc98-text | 当前阶段、编码、覆盖层、占位符、预算及交接方式 |
| game-compression-codecs | rebuild-pc98-music / rebuild-pc98-images | 原压缩字节保留或重压选择；真实格式参数依项目证据 |
| compose-native-font-canvas | build-pc98-fonts | 画板是否启用、原生渲染选择、偏移及 recipe |

```sh
python skills/pc98-runtime/pc98_options.py inherit --config work/options/project.json --confirmation work/options/confirmed.json --skill reverse-pc98-ida --shared ida-mcp-reverse
```

输出已确认值、原始决策引用与 context，供代理传入共享技能；它不会连接 IDA 或发送消息。多个调用者对同一共享操作给出相互矛盾的选择时报告冲突，先核实具体操作的归属，不自动以后一个覆盖前一个。共享技能独立用于其他平台时不要求 PC-98 配置。

## 按技能查阅

- [IDA 逆向](../reverse-pc98-ida/references/options.md)
- [文本提取](../build-pc98-text-toolchain/references/options.md)
- [音乐重建](../rebuild-pc98-music/references/options.md)
- [图像重建](../rebuild-pc98-images/references/options.md)
- [翻译](../translate-pc98-text/references/options.md)
- [字库构建](../build-pc98-fonts/references/options.md)
- [调试](../debug-pc98-dosbox-x/references/options.md)
- [构建发行版](../build-pc98-release/references/options.md)
