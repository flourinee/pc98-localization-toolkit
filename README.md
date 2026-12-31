# PC-98 Localization Toolkit

[合成性能基准与后端选择](docs/performance-b8-b15.md)

[![CI](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/flourinee/pc98-localization-toolkit)](https://github.com/flourinee/pc98-localization-toolkit/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](requirements.txt)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)

[English](README.en.md) · [快速开始](#快速开始) · [小项目快速流程](docs/workflows-0.5.md#小项目快速流程) · [按任务选技能与精简下载](docs/skill-selection.md) · [安装与更新技能](#安装与更新技能) · [GARbro](#garbro) · [功能索引](#十个专用模块) · [更新日志](CHANGELOG.md)

面向 **PC-98 DOS 与 Windows 3.x（Win16）游戏汉化**的 14 个 Agent 技能与一套 Python 命令行工具。你可以提取游戏剧本、翻译并校对文本、在窗口中预览排版，再用同一份译文终稿分别生成 DOS 和 Win16 资源。重新打包后，工具会再次解析输出文件，检查控制指令、跳转地址和容量是否正常。

**[v0.5.3 发布页](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.3)** · [下载 cpp20 源码 ZIP](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.3/pc98-localization-toolkit-0.5.3.zip) · [SHA256SUMS](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.3/SHA256SUMS) · [从旧版迁移](docs/migration.md)

## 0.5.3 新功能

Windows 安装图像技能时会自动编译 [GARbro](#garbro)，不用再单独下载 DLL。安装器优先使用本地子模块，首次构建时可能联网补齐源码和依赖。再次安装时，校验通过的同版本文件可以离线复用。

编译失败会说明原因并继续安装基础技能。必须用到 GARbro 时加 `--garbro required`，只想离线安装基础功能时加 `--garbro off`。[从 0.5.2 升级](docs/migration.md#updating-to-053)

## 开始汉化

新项目用 `python skills/pc98-runtime/pc98_options.py init --preset standard --out-dir work/options` 起步。想沿用以前的项目验收方式就把 `standard` 换成 `trust-ai`。允许译者自校时另加 `--review self`。这些选项只影响新配置。

[四档预设](skills/pc98-runtime/USAGE.md#一句话选工作方式) · [每步要交哪些文件](skills/build-pc98-release/references/stage-checks.md) · [按目录查未知指令](skills/build-pc98-text-toolchain/references/static-interpreter.md#先查哪些指令) · [多人分片翻译](skills/translate-pc98-text/references/parallel-translation.md)

用 `static_interpreter.py triage` 一次查出各个脚本最先读不下去的位置。多人翻译时可按场景分工，汇总时统一检查负责人、术语和审校记录，全部通过后再一次写回。旧工程升级前先看[验收方式的变化](docs/migration.md#updating-to-051)。

## 离线示例

仓库附带[九条离线示例命令](docs/workflows-0.5.md)：支持在现有 CSV 上按滑动窗口读取上下文、调用本地模型前预估开销、按分类查看精简日志，以及在正式构建前预览改稿影响范围。静态脚本执行器可按需显示原句、偏移地址或占位符；语音核听默认交由人工完成。标准 FAT 镜像项目也可以直接参考[小项目快速流程](docs/workflows-0.5.md#小项目快速流程)。

[分类日志](skills/pc98-runtime/report-views.md) · [CSV 窗口](skills/translate-pc98-text/references/csv-window.md) · [批量登记](skills/build-pc98-release/references/batch-registration.md) · [增量构建](skills/build-pc98-release/references/build-impact.md) · [人工核听](skills/rebuild-pc98-music/references/human-listening.md)

[多页脚本构建](skills/build-pc98-release/references/production.md#从主清单联合构建多页)直接读取文本主清单、按目标生效的覆盖译文和自定义中文字库码位，跨页调用会跟随目标页上的新记录位置更新地址，并为每个目标单独生成静态校验报告。

## 快速开始

准备 Python 3.11 或更高版本。下面的示例全部使用仓库自带的合成脚本、译文和字体，装好依赖后即可离线运行，不需要游戏原盘、IDA、模拟器或 C++ 编译器。

当前分支 **main**。要构建 C++26 反射扩展，请克隆本分支。发布页的 v0.5.3 源码包来自 `cpp20`，也可直接用 Python 运行。

```sh
git clone --branch main https://github.com/flourinee/pc98-localization-toolkit.git
cd pc98-localization-toolkit
```

在仓库根目录创建并激活虚拟环境：

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
```

安装[运行依赖](requirements.txt)，检查本机环境，然后运行[最小汉化示例](examples/minimal-project/README.md)：

```sh
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/run_example.py --out .artifacts/example
```

打开 `.artifacts/example/example-report.json`，以下三个字段都为 `true` 即表示运行成功：

| 字段 | 检查内容 |
|---|---|
| `ok` | 脚本重建、翻译检查和字形生成全部通过 |
| `no_edit_identity` | 不修改译文直接重新打包时，输出与原文件逐字节完全一致 |
| `semantic_reference_preserved` | 译文长度变化后，跳转与引用依然指向原来的目标记录 |

## 构建与排版示例

```mermaid
flowchart LR
    A["提取剧本"] --> B["译校与排版"]
    B --> C["DOS 构建"]
    B --> D["Win16 构建"]
    C --> E["回读与路线验证"]
    D --> E
    E --> F["差分发布"]
```

### 验证变长译文和分支路线

[双目标示例](examples/production/plan.json)把 `NO` 改成更长的 `LONG`：脚本从 26 字节增长到 28 字节，分支跳转地址从 12 移到 14，子程序调用地址从 23 移到 25。下面先同时构建 DOS 和 Win16 两个目标，再对新生成的 DOS 脚本跑完两条分支路线：

```sh
python skills/build-pc98-release/scripts/production.py build --plan examples/production/plan.json --out .artifacts/targets
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input .artifacts/targets/dos/stream.bin --file-name SCENE.BIN --plan examples/production/routes.json --output .artifacts/routes.json
```

- 打开 `.artifacts/targets/targets.json` 查看两份输出文件的长度与哈希；各目标目录下的 `relocation.json` 列出了每条记录的新旧偏移和地址修正明细。
- 打开 `.artifacts/routes.json` 查看分支变量 `choice` 取 `true` 和 `false` 时的显示文本、状态变化与绘制坐标：`true` 显示 `YES`，`false` 显示 `LONG`，两条路线都以 `halted` 正常结束，`unobserved` 为空。
- 示例里的两个目标共用同一段合成脚本，分别设了 28 字节和 32 字节上限。用于真实游戏时，需要先根据逆向结果整理好操作码规格、文件布局和文本框尺寸。详见[重定位规则](skills/build-pc98-text-toolchain/references/static-interpreter.md)与[路径与状态分析](skills/build-pc98-text-toolchain/references/state-exploration.md)。

### 打开排版编辑器

可以用快速开始生成的文本主清单试排三条中文译文。先把下面的窗口配置保存为 `.artifacts/windows.json`（宽高单位为像素）：

```json
{"initial": "body", "windows": {"body": {"width": 416, "height": 64}}}
```

```sh
python skills/build-pc98-text-toolchain/scripts/layout_editor.py --manifest .artifacts/example/text-manifest.json --profile .artifacts/windows.json --out .artifacts/edition
```

编辑器基于 Tk：按 `Ctrl+Enter` 确认当前行，按 `Ctrl+S` 导出到新目录；在无图形界面的环境下可加上 `--export` 直接导出。生成的 `reviewed.json` 可直接填入对应项目的构建计划。注意上面两个示例的记录 ID 不同，不要混用译文表。

[编辑器操作与姓名样本](skills/build-pc98-text-toolchain/references/layout-editor.md) · [整屏检查、存档迁移、差分补丁与光盘工具](skills/build-pc98-release/references/production.md)

## 选择分支

| 分支 | 适用场景 |
|---|---|
| [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20) | 默认分支，适合日常使用。v0.5.3 源码包由此分支打包，可按需编译 C++20 加速扩展。 |
| [`python`](https://github.com/flourinee/pc98-localization-toolkit/tree/python) | 纯 Python 分支，提供相同的汉化命令，不包含 C++ 源码或编译步骤。 |
| [`main`](https://github.com/flourinee/pc98-localization-toolkit/tree/main) | C++26 试验分支，在支持 `<meta>` 静态反射的编译器上自动生成结构体字段读写代码。 |

## 安装与更新技能

在 Windows 上，包含图像技能的安装可能访问 GitHub 和 NuGet。可用 [GARbro 安装选项](#garbro) 控制这一步。预览命令不会联网。

如果只做脚本提取和排版，可以只装 `--skill build-pc98-text-toolchain`；只做翻译与校对可选 `--skill translate-pc98-text`，安装器会自动带上所需依赖。想按需组合或减少下载体积，请看[按任务选择技能与精简下载](docs/skill-selection.md)。

仅在仓库里跑示例不需要安装技能。默认安装会把全部 14 个技能和共享运行库 `pc98-runtime` 部署到 `$CODEX_HOME/skills`（未设置 `CODEX_HOME` 时为 `~/.codex/skills`）。每次运行只更新一个目标目录；如果同时使用 `~/.agents/skills`，请在每条 `scripts/install.py` 命令后加上 `--target "$HOME/.agents/skills"` 再执行一遍。

### 纯 Python 安装

以下命令适合首次安装，或从已有安装中移除原生扩展。**如果你之前装过 C++26 扩展并希望保留加速，请改用下一节的[原生扩展更新步骤](#安装或更新-c26-扩展)。** 预览输出里的 `remove_native` 字段会提示本次安装是否会移除现有扩展。

```sh
python scripts/install.py install --dry-run
python scripts/install.py install
python scripts/install.py verify
```

### 安装或更新 C++26 扩展

请在工作区干净、变更已提交的 Git 仓库中构建，准备好 CMake 3.25+、Ninja、支持 C++26 的编译器，以及与当前 Python 版本匹配的开发头文件（CI 目前在 Linux x64 GCC 14 和 Windows x64 MSYS2 UCRT64 GCC 14 上测试 CPython 3.11 与 3.13；如果本机只有标准 C++20 编译器，可改用默认分支 `cpp20`）。Windows 下使用 MinGW-w64 时，请把所用编译器的 `bin` 目录放到当前终端 `PATH` 最前面，确保测试进程加载匹配的运行库。

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json --dry-run
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json
python scripts/install.py verify
```

编译生成的原生清单会记录对应的 Git 提交、平台和 Python ABI。切换编译器或 Python 版本时，可参考[构建与性能说明](docs/cpp-migration.md)指定独立的构建目录。

0.5.3 继续沿用原生接口版本 2。升级代码后请重新编译扩展，并在新进程中运行**安装目录**下的脚本。可通过环境变量 `PC98_BACKEND` 切换后端：

| 值 | 行为 |
|---|---|
| `auto`（默认） | 检测到兼容扩展时，自动加速 LZSS 压缩、四平面显存解码、索引图比较、PCM 统计、MODE1/2352 扇区校验与提取、QNT、四平面 VSP 和 PMS16；PMS8 默认仍走 Python。 |
| `python` | 不加载原生扩展，全部使用 Python 实现。 |
| `native` | 强制使用原生扩展（除上述功能外还包括 LZSS 解压、位图校验、二进制差异区间比较和批量重定位），缺少扩展或能力不匹配时直接报错。 |

[PC-98 引擎边界解析](docs/reflected-engines.md)提供 23 个只读解析配置，覆盖五作 BASIC、MES、A4E、TDH，以及 CMF 事件、MDR、MSD、SC、INS、EDT 指令和 CINEMA 文本表。

如需强制验证 C++26 静态反射，可在 CMake 配置时传入 `-DPC98_REQUIRE_REFLECTION=ON`（编译器不支持静态反射时会在配置阶段直接报错），详见[反射构建与测试说明](docs/cpp-migration.md)。

### 核对安装状态

`verify` 输出 `"ok": true` 且 `"changed_skills": []`，说明已部署文件与安装回执完全一致；如果安装了原生扩展，还会同时校验二进制哈希并运行自检。用相同参数再跑一次 `--dry-run`，若 `"updated_components": []`，说明目标目录已经是当前版本。

安装器通过临时目录完成原子替换与失败回滚，并在回执中记录源码提交号和文件哈希。日常修改与版本回退请直接使用 Git；传入 `--replace` 覆盖非受管目录前，请先把需要保留的本地改动提交进仓库。自定义安装路径、测试已安装副本和卸载方法见[安装指南](docs/installation.md)。

## 十个专用模块

| 技能 | 主要用途 |
|---|---|
| [build-pc98-disk-toolchain](skills/build-pc98-disk-toolchain/SKILL.md) | 提取和重打包 HDI/FDI 镜像，按需扩容 HDI 末尾的 FAT12/16 分区，[迁移镜像内的存档](skills/build-pc98-disk-toolchain/references/commands.md) |
| [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md) | 分析 Win16 NE 资源、字符串与重定位表，按计划[扩展段并检查代码补丁](skills/build-pc98-ne-toolchain/references/extend.md) |
| [reverse-pc98-ida](skills/reverse-pc98-ida/SKILL.md) | 逆向分析加载器、脚本解释器和资源读取逻辑，整理带地址证据的指令规格 |
| [build-pc98-text-toolchain](skills/build-pc98-text-toolchain/SKILL.md) | 生成文本主清单、可视化编辑排版、重定位跳转地址并[追踪分支路径与变量状态](skills/build-pc98-text-toolchain/references/state-exploration.md) |
| [rebuild-pc98-music](skills/rebuild-pc98-music/SKILL.md) | 核查音乐驱动寄存器事件、音量包络、循环接缝与音频成品 |
| [rebuild-pc98-images](skills/rebuild-pc98-images/SKILL.md) | 解码与写回 [DRI、ALD、VSP、PMS、QNT 与 ZL](skills/rebuild-pc98-images/references/alicesoft-formats.md) 图像，逐像素比对调色板和透明色。可选用 [GARbro](#garbro) 读取封包 |
| [translate-pc98-text](skills/translate-pc98-text/SKILL.md) | 维护术语表与场景上下文，执行一遍翻译和独立校对，按偏移或[句内锚点还原控制符](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md) |
| [build-pc98-fonts](skills/build-pc98-fonts/SKILL.md) | 分配无冲突的自定义码表，构建多来源点阵字库，并用同一套字模生成 [Win16 双码表 TTF](skills/build-pc98-fonts/scripts/build_win16_ttf.py) |
| [debug-pc98-dosbox-x](skills/debug-pc98-dosbox-x/SKILL.md) | 用 [Unicorn](skills/debug-pc98-dosbox-x/references/x86-probe.md) 离线模拟 16 位代码片段，并在隔离环境中对比 DOSBox-X 与 NP21/W 的画面和事件 |
| [build-pc98-release](skills/build-pc98-release/SKILL.md) | 统筹[多目标构建](skills/build-pc98-release/references/production.md)、存档迁移、差分补丁安装与还原、光盘镜像、语音核对及路线攻略 |

另外四个通用支撑技能分别是 [`ida-mcp-reverse`](skills/ida-mcp-reverse/SKILL.md)、[`localize-game-text-two-pass`](skills/localize-game-text-two-pass/SKILL.md)、[`game-compression-codecs`](skills/game-compression-codecs/SKILL.md) 和 [`compose-native-font-canvas`](skills/compose-native-font-canvas/SKILL.md)。共享运行库 `pc98-runtime` 提供 `pc98_toolkit` Python 包，同时兼容各技能原有的独立脚本入口。

在浏览器中直接打开本地 [FontCanvas 离线画板](skills/compose-native-font-canvas/assets/canvas-board.html)，无需联网即可手绘像素、导入图片、调整透明度并导出 PNG 或字块。配合 [v2 合成配方](skills/compose-native-font-canvas/references/recipe-and-output.md)，还能把像素画与原生点阵文字分层叠合，再按引擎字格切出 RGBA 或 1bpp 字块。

## 工作流程与常用配置

正式开翻前，应先由文本提取模块完成[全游戏原文提取核查](skills/build-pc98-text-toolchain/references/full-extraction-gate.md)，避免边翻边漏。

开始新项目时先和项目负责人确认构建范围与运行开关（同一会话里已经定好的选项直接沿用），详见[开工前确认问题与配置说明](skills/pc98-runtime/USAGE.md#技能的第一步)以及[运行选项总表](docs/run-options.md)。

日常翻译采用“分离控制符 → 一遍纯文本翻译 → 独立校对（默认 `require_independent_review=true`） → 还原内嵌控制符 → 重建脚本并做静态校验”的流程：

- 译者与校对者共用同一套[翻译质量与取舍标准](skills/localize-game-text-two-pass/references/translation-quality.md)。日译中常见语序和句式处理见[中日语言差异说明](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md)，按需启用的段内重排见[段落排版约定](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md)。
- 校对定稿后，用 `restore_text_structure.py` 把停顿、换行、姓名宏等内嵌控制符放回译文；需要把句尾等待或标签挂在特定词句旁时，可启用 `--anchors`。字段格式与校验条件见[控制符分离与还原说明](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md)。
- `allow_localized_adaptation` 用来记录负责人是否允许跨句调整语序、拆合句子或改动控制指令；若涉及跨条目改动，由项目适配器按[映射与变更说明](skills/translate-pc98-text/references/translation-contract.md#localized-adaptation)处理。
- 忠实翻译与后续内容删改分开进行，项目说明需标清来源，疑问单独记账，见[忠实翻译与后续复核](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md)；遇到受限内容或排除范围争议时，按实际剧情分支和完整语义单元逐条核对，见[分支范围审核](skills/localize-game-text-two-pass/references/restricted-content-scope-review.md)。

### 本地模型与漏译补译

翻译和发行模块共用 `translation_options`，支持由 Agent 直接翻译（`agent`）或调用兼容 OpenAI 接口的本地模型服务（`local-openai`）：

1. 扫描未完成或疑似漏译的行，导出带原文哈希的补译批次。自动生成的 `HANDOFF.md` 会写明本批范围、审校要求和导回步骤，详见[单项目补译交接](skills/translate-pc98-text/references/project-gap-handoff.md)。
2. 使用[本地模型](skills/translate-pc98-text/references/gap-exchange-and-local-model.md)时，`local_model.py` 会生成候选译文 CSV、`structures.json` 和 `plain-review.json`。模型新生成的候选行默认保持 `pending`，重跑时若请求与响应指纹未变，可直接复用已完成批次。
3. 完成校对并还原控制符后，先检查基线冲突，再把标为 `accept` 的行写回主清单。若选用 `text_csv_layout=minimal`，请把配套指纹文件与 `decisions.json` 随[五列精简 CSV](skills/build-pc98-text-toolchain/references/minimal-csv.md) 一起保存。
4. 对重建出的最终脚本运行 [OP 静态校验](skills/build-pc98-text-toolchain/references/op-static-audit.md)，让翻译审计、资源打包和发行检查共用同一份校验报告。

### 按项目特点选用工具

- [字库部署方式](skills/build-pc98-fonts/references/embedded-fonts.md)通过 `run_options.font_deployment` 切换：默认 `emulator` 生成模拟器外挂字库；设为 `embedded` 时改由项目适配器把点阵写进游戏自带字库并接入取字代码，此时不再同时生成双模拟器外部字库。
- [Win16 NE 工具链](skills/build-pc98-ne-toolchain/SKILL.md)针对 Windows 3.x 可执行文件处理段表、远指针、GDI 字体和字符串资源，可用 `ne_tool.py` 扫描内嵌字符串候选、核查重定位表并[检查二进制补丁](skills/build-pc98-ne-toolchain/references/ne-code-patch-audit.md)。
- [HDI 动态扩容](skills/build-pc98-disk-toolchain/references/hdi-growth.md)可根据文件变更计划自动分配簇，并在空间不足时扩大 HDI 镜像末尾的 FAT12/16 分区，同时保持原有簇号不变。
- [工程版本管理](skills/build-pc98-release/references/project-version-control.md)默认关闭；设置 `enable_project_vcs=true` 后，可通过 `project_vcs_backend` 选择 `auto`、`git` 或 `svn`，用版本提交替代零散的旧文件备份。

## 配置外部工具

把 [config.example.json](config.example.json) 复制为已被 Git 忽略的 `config.local.json`，填入本机工具路径后运行检查：

```sh
python scripts/doctor.py --config config.local.json
```

`doctor.py` 会核对 Python 依赖、配置文件中的路径以及 `PATH` 里的可执行程序。

逆向分析与模拟器实测按项目需要自备 IDA、DOSBox-X、原始游戏文件和项目适配器。可选的[上游 IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) 通过 Git 子模块固定在 [v5.2.0](https://github.com/Captain-AI-Hub/IDA-MCP/releases/tag/v5.2.0)，支持按 `instance_id` 同时连接多个数据库。日常安装技能不必拉取该子模块，源码发行包也不会打包上游子模块代码。运行 `python scripts/doctor.py --check-ida` 可查看当前连接状态，配置细节见[子模块与多实例说明](docs/ida-mcp.md)。

仓库自带的合成测试用于保证工具本身工作正常；真实游戏的解码准确性、时序表现、全流程通关验证和分发授权仍需在具体项目中实测确认。

## GARbro

**可选，限 Windows。** 已知格式可以直接使用[内置图像工具](skills/rebuild-pc98-images/references/alicesoft-formats.md)。需要查看陌生封包、导出图片或交叉核对 ALD 时，可以使用 GARbro。原件保持只读。

**1. 安装并自检。** 全量安装和单独安装图像技能都会触发自动构建。安装器优先读已检出的子模块，缺少源码时从 GitHub 获取固定提交，缺少的依赖从 NuGet 获取。自动编译需要 Visual Studio 生成工具中的 MSBuild 和 .NET Framework 4.7 至 4.8.1 的目标包。使用时由 .NET Framework 自带的 csc.exe 临时编译读取程序，无需编译 C++ 扩展。

下面用独立目录试装。编译失败会提示原因，基础技能仍可使用。希望失败就停止时加 `--garbro required`。离线安装基础功能时加 `--garbro off`。详见[安装说明](docs/installation.md#garbro)。

```powershell
$skills = Join-Path $PWD '.artifacts/garbro-skills'
python scripts/install.py install --target $skills --skill rebuild-pc98-images
python scripts/check_garbro.py --skills-dir $skills
$tool = Join-Path $skills 'rebuild-pc98-images/scripts/garbro.py'
```

查看安装结果中的 `garbro.status`。`built` 表示新编译成功，`reused` 表示沿用已验证的文件，`unavailable` 会附上失败原因。要使用自动安装的 DLL，请省略 `--garbro-dir`，并清除旧的 `garbro_directory` 设置。

**2. 再读自己的文件。** 替换示例路径，先运行 `list`，打开 `work/catalog/manifest.json` 查看条目编号。下面假设第 0 项是图片，每次运行都要用新的输出目录。

```powershell
$archive = 'game/GA.ALD'
python $tool list $archive --out-dir work/catalog
python $tool extract $archive --index 0 --out-dir work/entry
python $tool extract $archive --index 0 --png --out-dir work/preview
python $tool verify-ald $archive --out-dir work/check
```

`extract` 把插件读到的内容保存为 `000000.bin`，加 `--png` 则生成图片。可以重复传入 `--index`。编号从 0 开始，原文件名只记在清单里。单独的图片可用 `image` 转换。

`verify-ald` 仅用于 ALD，逐项比对名称、偏移、长度和内容哈希。原封包保持只读。查看 [GARbro 使用说明](skills/rebuild-pc98-images/references/garbro.md)了解整包导出、输出上限及配置方法。

**验证 C++26 静态反射。** 先[构建并安装 main 扩展](#安装或更新-c26-扩展)，确认 `native-manifest.json` 中的 `reflection` 为 true。在新 PowerShell 窗口设置 `$env:PC98_BACKEND = "native"`，使用**安装目录**下的 `garbro.py` 执行 `verify-ald`。报告中 `verification.directory_validator` 为 `cpp26-reflection` 才表示用了反射，默认的 Python 核对方式会显示 `python`。

## 开发与测试

测试与合成夹具都在 `tests/` 目录下。先运行 `python -m pip install -r requirements-dev.txt` 安装[开发依赖](requirements-dev.txt)，再按需要选择检查级别：

| 级别 | 命令 | 检查范围 |
|---|---|---|
| 快速 | `python scripts/check.py --tier fast` | 进程内解析器、配置校验、编解码与小型夹具单元测试 |
| 集成 | `python scripts/check.py --tier integration` | 全量单元测试、仓库结构校验、工具自检、临时安装与卸载、合成示例 |
| 完整验收 | `python scripts/check.py --tier full` | 集成检查 + 分支覆盖率、Ruff、mypy、依赖锁检查、独立示例、C++26 扩展编译与一致性比对、临时源码包构建校验 |

集成和完整验收默认最多并发 4 个测试进程，排查问题时可加 `--jobs 1` 串行运行。各级别报告保存在 `.artifacts/checks/<级别>/report.json` 中并记录耗时。运行 `full` 需要工作区变更已提交且配好 [C++26 编译环境](docs/cpp-migration.md)，测试过程中生成的临时扩展和压缩包会在校验后自动清理。原有的 `python scripts/check.py` 与 `--coverage` 参数继续可用。

[main 持续集成工作流](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml?query=branch%3Amain) 会在 Windows 和 Linux 上分别测试 Python 3.11 与 3.13。发版前可加 `--require-full` 检查是否还有未覆盖的 Python 代码行或分支；跨平台产生的 SVN 与原生扩展覆盖率可通过 `--merge-coverage` 合并，详见[开发与覆盖率说明](docs/development.md)。

## 版本与发行

[v0.5.3](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.3) 基于 `cpp20` 分支打标签，发布说明与压缩包内的 `SOURCE_MANIFEST.json` 都记录了对应的源码提交。把发布页附件里的 ZIP 和 `SHA256SUMS` 放进同一目录（如 `dist/`），即可在仓库根目录校验完整性：

```sh
python scripts/build_release.py --verify-dir dist
```

发布页附件自带逐文件哈希清单 `SOURCE_MANIFEST.json`；GitHub 自动生成的源码包不含该清单，解压后可运行 `python scripts/validate.py` 校验目录结构。

[架构与数据流](docs/architecture.md) · [安装与卸载](docs/installation.md) · [构建与发行流程](docs/releasing.md) · [许可证与分发说明](NOTICE.md)

## 开源致谢

感谢以下开源项目的作者与维护者提供源码、字体、格式参考和测试工具支持：

| 项目 | 在本工具集中的用途 |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | 为逆向技能提供可选的 stdio 服务、命令行工具与多数据库实例管理。 |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) 与文泉驿原作者 | 提供转换后的点阵宋体 TTF、对应 PCF 与转换说明，用于字库构建及测试；原作者名单见 [WQY_AUTHORS.txt](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt)。 |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | 提供未修改的 1.93 版字体，作为多来源字库回归测试素材；同时感谢其上游 M+、BestTen-DOT 和 Fusion Pixel 的贡献者，完整署名与许可见 [上游声明](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt)。 |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | 可选的 PC-98 实机模拟验证环境，也是 HDI/FDI、IPL1 与 FAT 字段定义的源码参考；所依据的版本见 [格式说明](skills/build-pc98-disk-toolchain/references/formats.md)。 |
| [morkt/GARbro](https://github.com/morkt/GARbro) | 可选的 Windows 封包与图像读取工具，安装时可从固定版本的上游源码编译。 |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow)、[fonttools/fonttools](https://github.com/fonttools/fonttools) | 图像读写、字体解析、点阵画布合成与字形生成。 |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | 技能元数据与 YAML 配置解析校验。 |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)、[FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | 音频解码与成品检查；测试环境通过 imageio-ffmpeg 获取独立 FFmpeg 可执行文件。 |
| [Unicorn](https://github.com/unicorn-engine/unicorn) | COM、MZ 和 Win16 NE 代码片段的离线 x86 模拟执行与端口读写追踪。 |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | 在磁盘扩容回归测试中作为独立 FAT 实现读回文件，交叉核对打包结果。 |
| [pybind11](https://github.com/pybind/pybind11) | 连接 Python 与可选的 C++26 原生加速扩展。 |
| [astral-sh/ruff](https://github.com/astral-sh/ruff)、[python/mypy](https://github.com/python/mypy)、[coveragepy/coveragepy](https://github.com/coveragepy/coveragepy)、[python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema)、[astral-sh/uv](https://github.com/astral-sh/uv) | 代码格式与静态检查、类型检查、分支覆盖率统计、JSON Schema 校验与跨平台依赖锁定。 |

文泉驿转换项目也在其[上游说明](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md)中致谢了字体转换流程用到的 [pcf2bdf](https://github.com/ganaware/pcf2bdf) 和 [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas)。

以上项目均保留各自的署名与许可证。随仓库分发的第三方文件及哈希清单见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [third_party.json](third_party.json)；Python 依赖版本见 [运行依赖](requirements.txt)和[开发依赖](requirements-dev.txt)。

## 许可

仓库原创代码、技能说明、文档与合成示例采用 **GPL-2.0-only** 许可，详见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)。

可选的 IDA-MCP 子模块沿用其[上游许可](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/LICENSE)。

文泉驿字体采用 `GPL-2.0-only WITH Font-exception-2.0`；第二测试字体保留完整的上游复合许可声明（含 OFL-1.1 来源），详见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [third_party.json](third_party.json)。仓库根目录的许可证不覆盖第三方字体自带的许可条款。
