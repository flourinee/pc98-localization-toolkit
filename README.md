# PC-98 Localization Toolkit

[合成性能基准与后端选择](docs/performance-b8-b15.md)

[![CI](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/flourinee/pc98-localization-toolkit)](https://github.com/flourinee/pc98-localization-toolkit/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](requirements.txt)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)

[English](README.en.md) · [快速开始](#快速开始) · [按任务选技能与精简下载](docs/skill-selection.md) · [安装与更新技能](#安装与更新技能) · [功能索引](#十个专用模块) · [更新日志](CHANGELOG.md)

为 **PC-98 DOS 与 Windows 3.x（Win16）游戏汉化**提供 14 个 Agent 技能和一套 Python 命令行工具。你可以提取剧本、校对译文、预览排版，再用同一份终稿分别构建 DOS 和 Win16 资源。工具会重新解析输出，检查控制指令、跳转目标和容量限制。

**[v0.5.0 发布页](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.0)** · [下载源码 ZIP](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.0/pc98-localization-toolkit-0.5.0.zip) · [SHA256SUMS](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.0/SHA256SUMS) · [从旧版迁移](docs/migration.md)

## 0.5.0 新功能

当前源码提供[九条离线示例命令](docs/workflows-0.5.md)。在原 CSV 上滑动读取上下文、预检模型预算、按类型查看日志，或先预览改稿影响再构建。虚拟机可按需显示原句、地址或占位符。核听默认由人完成。

[分类日志](skills/pc98-runtime/report-views.md) · [CSV 窗口](skills/translate-pc98-text/references/csv-window.md) · [批量登记](skills/build-pc98-release/references/batch-registration.md) · [增量构建](skills/build-pc98-release/references/build-impact.md) · [人工核听](skills/rebuild-pc98-music/references/human-listening.md)

[多页脚本构建](skills/build-pc98-release/references/production.md#从主清单联合构建多页)直接使用文本主清单、按目标生效的覆盖译文和中文字槽。构建器按目标页回填调用地址，每个目标单独生成可登记的 OP 审计报告。

## 快速开始

准备 Python 3.11 或更高版本。下面的合成示例使用仓库自带的脚本、译文和字体。装好依赖后可离线运行，无需游戏原盘、IDA、模拟器或 C++ 编译器。

当前分支 **main** · 已解压源码包可跳过克隆步骤，直接进入解压目录。

```sh
git clone --branch main https://github.com/flourinee/pc98-localization-toolkit.git
cd pc98-localization-toolkit
```

在源码根目录创建虚拟环境，按当前系统选择一组命令。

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

安装[运行依赖](requirements.txt)，检查环境，运行[最小汉化项目](examples/minimal-project/README.md)。

```sh
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/run_example.py --out .artifacts/example
```

打开 `.artifacts/example/example-report.json`。以下三项均为 `true` 时，示例通过。

| 字段 | 验证内容 |
|---|---|
| `ok` | 构建、翻译审计和字形生成等步骤通过 |
| `no_edit_identity` | 不改译文时，重建文件与输入逐字节一致 |
| `semantic_reference_preserved` | 文字长度改变后，引用仍指向原来的逻辑目标 |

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

### 验证变长译文和分支

[双目标示例](examples/production/plan.json) 把 `NO` 改成 `LONG`。脚本从 26 字节变为 28 字节，分支目标从 12 移到 14，子程序调用目标从 23 移到 25。下面先构建两个目标，再对刚生成的 DOS 流运行两条路线。

```sh
python skills/build-pc98-release/scripts/production.py build --plan examples/production/plan.json --out .artifacts/targets
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input .artifacts/targets/dos/stream.bin --file-name SCENE.BIN --plan examples/production/routes.json --output .artifacts/routes.json
```

- 打开 `.artifacts/targets/targets.json` 查看两份构建的长度与哈希。各自的 `relocation.json` 列出记录位置和地址修正。
- 打开 `.artifacts/routes.json` 查看 `choice` 为真和假时的文字、状态及绘制位置。取值为 `true` 时显示 `YES`，为 `false` 时显示 `LONG`。两条路线都应以 `halted` 结束，`unobserved` 应为空。
- 示例的两个目标共用同一份合成脚本，分别设置 28 和 32 字节的容量。实际游戏需要提供经过核对的操作码规格、文件布局和窗口参数。[重定位规则](skills/build-pc98-text-toolchain/references/static-interpreter.md) · [路径与状态分析](skills/build-pc98-text-toolchain/references/state-exploration.md)

### 打开排版编辑器

用快速开始生成的主清单试排三条中文译文。将下面的示例窗口保存为 `.artifacts/windows.json`，尺寸单位为像素。

```json
{"initial": "body", "windows": {"body": {"width": 416, "height": 64}}}
```

```sh
python skills/build-pc98-text-toolchain/scripts/layout_editor.py --manifest .artifacts/example/text-manifest.json --profile .artifacts/windows.json --out .artifacts/edition
```

编辑器使用 Tk。按 `Ctrl+Enter` 确认当前条目，按 `Ctrl+S` 导出到独立目录。无图形界面时给命令加上 `--export`。导出的 `reviewed.json` 可供对应项目的构建计划读取。两个示例的记录 ID 不同，请分别使用各自的译表。

[编辑器操作与姓名样本](skills/build-pc98-text-toolchain/references/layout-editor.md) · [整屏审计、存档迁移、差分包和光盘命令](skills/build-pc98-release/references/production.md)

## 选择分支

| 分支 | 用途 |
|---|---|
| [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20) | 默认分支，适合日常使用。v0.5.0 源码包来自此分支，可选装 C++20 扩展。 |
| [`python`](https://github.com/flourinee/pc98-localization-toolkit/tree/python) | 纯 Python 发行分支，共享相同的汉化工作流，无 C++ 构建任务。 |
| [`main`](https://github.com/flourinee/pc98-localization-toolkit/tree/main) | C++26 试验分支。支持 `<meta>` 时，通过静态反射获取字段名并解码参数元组。 |

## 安装与更新技能

只做文本提取或排版可选 `--skill build-pc98-text-toolchain`。翻译校对可选 `--skill translate-pc98-text`，安装器会自动补齐依赖。已有完整安装时，先看[组合、缩减和稀疏下载说明](docs/skill-selection.md)。

只运行上面的示例可以跳过安装。安装器默认部署 14 个技能和共享运行库 `pc98-runtime`，目标为 `$CODEX_HOME/skills`，未设置 `CODEX_HOME` 时使用 `~/.codex/skills`。每次安装只更新一个目录。如果还使用 `~/.agents/skills`，请为该目录单独执行安装和验证，在每条 `scripts/install.py` 命令后加上 `--target "$HOME/.agents/skills"`。

### 纯 Python 安装

以下命令适用于首次安装或移除原生扩展。**要保留加速，请按[原生扩展更新步骤](#安装或更新-c26-扩展)操作。** 预览中的 `remove_native` 表示本次安装是否会移除现有扩展。

```sh
python scripts/install.py install --dry-run
python scripts/install.py install
python scripts/install.py verify
```

### 安装或更新 C++26 扩展

使用已提交且工作区干净的 Git 检出，准备 CMake 3.25+、Ninja、支持 C++26 的编译器和匹配当前 CPython 的开发头文件（CI 当前验证平台为 Linux x64 GCC 14 与 Windows x64 MSYS2 UCRT64 GCC 14，CPython 3.11／3.13；如需更低编译门槛可使用默认分支 `cpp20`）。Windows 上使用 MinGW-w64 时，请把对应编译器的 `bin` 目录放在当前终端的 `PATH` 前端，让 CTest 加载同一套运行库。

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json --dry-run
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json
python scripts/install.py verify
```

原生清单绑定源码提交、平台和 Python ABI。切换编译器或解释器时，可按[构建与性能说明](docs/cpp-migration.md)选择新的构建目录。

0.5.0 继续使用原生 API 2。升级后请重建扩展，在新进程中运行**安装目录**里的工具。通过 `PC98_BACKEND` 选择后端。

| 值 | 行为 |
|---|---|
| `auto`（默认） | 有兼容扩展时加速 LZSS 压缩、四平面显存解码、索引图比较、PCM 统计、MODE1/2352 校验与提取、QNT、四平面 VSP 和 PMS16。PMS8 仍需手动选择原生模式。 |
| `python` | 跳过扩展加载，使用 Python 实现。 |
| `native` | 上述四项以及 LZSS 解压、位图校验、二进制差异区间比较、批量重定位均使用原生实现。缺少所需能力时报错。 |

[PC-98 引擎边界解析](docs/reflected-engines.md)提供 23 个只读入口，包括五作 BASIC、MES、A4E 和 TDH，以及 CMF 事件、MDR、MSD、SC、INS、EDT 指令和 CINEMA 文本表。

验证静态反射时，在 CMake 配置中启用 `-DPC98_REQUIRE_REFLECTION=ON`。缺少反射支持时配置会失败。详见[反射构建与测试](docs/cpp-migration.md)。

### 确认安装结果

`verify` 返回 `"ok": true` 和 `"changed_skills": []` 表示已部署文件与安装回执一致。安装了扩展时，它还会核对二进制哈希、能力清单并执行原生自检。用同一组安装参数再次执行 `--dry-run`，`"updated_components": []` 表示当前目标已是所选版本。

安装器用临时目录完成替换与回滚，回执记录源码提交和文件哈希。开发与版本恢复使用 Git。使用 `--replace` 前先将需要保留的本地修改纳入仓库。指定其他目标、运行已安装副本的示例及卸载步骤见[安装指南](docs/installation.md)。

## 十个专用模块

| 技能 | 主要用途 |
|---|---|
| [build-pc98-disk-toolchain](skills/build-pc98-disk-toolchain/SKILL.md) | 提取和回写 HDI/FDI，按需扩容 HDI 末尾的 FAT12/16 卷，[迁移镜像内存档](skills/build-pc98-disk-toolchain/references/commands.md) |
| [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md) | 检查 Win16 NE 资源、字符串和重定位，按计划[扩展段并验证补丁](skills/build-pc98-ne-toolchain/references/extend.md) |
| [reverse-pc98-ida](skills/reverse-pc98-ida/SKILL.md) | 分析加载器、脚本解释器和资源读取路径，记录操作码证据 |
| [build-pc98-text-toolchain](skills/build-pc98-text-toolchain/SKILL.md) | 建立文本主清单，编辑排版，重定位引用并[检查路径和状态](skills/build-pc98-text-toolchain/references/state-exploration.md) |
| [rebuild-pc98-music](skills/rebuild-pc98-music/SKILL.md) | 核对驱动事件、音量包络、循环与音频文件 |
| [rebuild-pc98-images](skills/rebuild-pc98-images/SKILL.md) | 处理 [DRI、ALD、VSP、PMS、QNT 与 ZL](skills/rebuild-pc98-images/references/alicesoft-formats.md)，比较像素和调色板 |
| [translate-pc98-text](skills/translate-pc98-text/SKILL.md) | 管理术语与上下文，翻译校对，按偏移或[语义锚点回插控制符](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md) |
| [build-pc98-fonts](skills/build-pc98-fonts/SKILL.md) | 分配稳定码位，构建多来源点阵字库，用同一套字模生成 [Win16 双码表 TTF](skills/build-pc98-fonts/scripts/build_win16_ttf.py) |
| [debug-pc98-dosbox-x](skills/debug-pc98-dosbox-x/SKILL.md) | 用 [Unicorn](skills/debug-pc98-dosbox-x/references/x86-probe.md) 执行有界探针，对照 DOSBox-X 与 NP21/W 的事件和画面 |
| [build-pc98-release](skills/build-pc98-release/SKILL.md) | [多目标构建](skills/build-pc98-release/references/production.md)、存档迁移、差分安装与还原、光盘、语音和攻略 |

四个共享技能分别是 [`ida-mcp-reverse`](skills/ida-mcp-reverse/SKILL.md)、[`localize-game-text-two-pass`](skills/localize-game-text-two-pass/SKILL.md)、[`game-compression-codecs`](skills/game-compression-codecs/SKILL.md)、[`compose-native-font-canvas`](skills/compose-native-font-canvas/SKILL.md)。公共运行库 `pc98-runtime` 提供 `pc98_toolkit` 包，并保留原有脚本入口。

在本地浏览器打开 [FontCanvas 离线画板](skills/compose-native-font-canvas/assets/canvas-board.html)，可以直接画图、导入图片、调透明度并导出 PNG 或字块。用 [v2 配方](skills/compose-native-font-canvas/references/recipe-and-output.md) 将像素画和点阵文字分层合成，按需另存 1bpp。

## 运行契约与选项

翻译从文本工具链已验收的[全游戏提取交接](skills/build-pc98-text-toolchain/references/full-extraction-gate.md)开始。

开工前与作者确定本次构建方式，已有会话决定可直接沿用。见[首步问题与配置](skills/pc98-runtime/USAGE.md#技能的第一步)和[各技能选项](docs/run-options.md)。

正文分离后翻译一次，校对后回插结构，再对最终消费者字节做 OP 验收。各阶段依据如下。

- 译者与校对者按同一份[质量与取舍契约](skills/localize-game-text-two-pass/references/translation-quality.md)工作。日译中例句和按项目启用的段内排版分别见[语言差异](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md)和[排版约定](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md)。
- PC-98 批次用 `restore_text_structure.py` 恢复最终文本。可用 `--anchors` 将句尾等待、姓名等控制项放到明确位置。字段、偏移和回导条件见[结构回插契约](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md)。
- 作者对 `allow_localized_adaptation` 的选择决定是否允许跨条目调整。见[项目适配器的映射和交付要求](skills/translate-pc98-text/references/translation-contract.md#localized-adaptation)。
- 忠实翻译与后续内容编辑分离，项目声明注明来源，问题单独记录，见 [忠实翻译与后续复核](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md)；遇到受限内容或范围争议时按实际分支与完整语义单元逐 ID 审核，见 [分支细化审核](skills/localize-game-text-two-pass/references/restricted-content-scope-review.md)。

### 本地模型与补译

翻译和发行模块共用 `translation_options`。可选择 `agent` 或兼容 OpenAI 接口的本地服务（`local-openai`）。

1. 扫描漏译，导出带源指纹的补译批次。[项目交接文件](skills/translate-pc98-text/references/project-gap-handoff.md) `HANDOFF.md` 记录范围、审校设置和回写步骤。
2. 使用[本地模型](skills/translate-pc98-text/references/gap-exchange-and-local-model.md)时，`local_model.py` 生成候选 CSV、`structures.json` 和 `plain-review.json`。新候选保持 `pending`，重跑时复用请求与响应指纹匹配的已完成批次。
3. 校对并回插结构后，检查冲突并回写已接受的行。选择 `text_csv_layout=minimal` 时，随[五列 CSV](skills/build-pc98-text-toolchain/references/minimal-csv.md)一并保留身份和采用决定文件。
4. 对最终编码字节执行 [OP 静态验收](skills/build-pc98-text-toolchain/references/op-static-audit.md)，让翻译审计、打包和发行使用同一份报告。

### 按项目选择工具

- [字库部署](skills/build-pc98-fonts/references/embedded-fonts.md)通过 `run_options.font_deployment` 选择模拟器字体（默认 `emulator`）或游戏内置点阵（`embedded`）。后者需要项目适配器接入加载和取字接口，与双模拟器外部字库构建互斥。
- [Win16 NE 工具链](skills/build-pc98-ne-toolchain/SKILL.md)处理 Windows 3.x 的段、远指针、GDI 字体与资源。用 `ne_tool.py` 扫描字符串候选，核对重定位并[审计代码补丁](skills/build-pc98-ne-toolchain/references/ne-code-patch-audit.md)。
- [HDI 动态扩容](skills/build-pc98-disk-toolchain/references/hdi-growth.md)根据变更清单分配簇，按需扩大末尾 FAT12/16 卷及镜像，并保留原有簇号。
- [工程版本管理](skills/build-pc98-release/references/project-version-control.md)默认关闭。设置 `enable_project_vcs=true` 后，可用 `project_vcs_backend` 指定 `auto`、`git` 或 `svn`，用提交记录工程变更。

## 配置外部工具

将 [config.example.json](config.example.json) 复制为 Git 忽略的 `config.local.json`，填写本机的工具路径后运行以下命令。

```sh
python scripts/doctor.py --config config.local.json
```

`doctor.py` 检查 Python 依赖、配置路径及 PATH 中的程序。

逆向分析与实机验证按项目需要准备 IDA、DOSBox-X、游戏输入及适配器。[上游 IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) 通过可选 Git 子模块固定到 [v5.2.0](https://github.com/Captain-AI-Hub/IDA-MCP/releases/tag/v5.2.0)，支持按 `instance_id` 区分多个数据库。普通安装无需拉取子模块。发行包保留逆向技能，排除上游源码。使用 `python scripts/doctor.py --check-ida` 查看运行环境与实例，详见[子模块与多实例配置](docs/ida-mcp.md)。

合成测试验证工具行为，实机解码、运行时序、自然路线通关和分发授权由具体项目证据确认。

## 开发与测试

测试和夹具位于仓库的 `tests/`。安装[开发依赖](requirements-dev.txt)后运行以下检查。

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
```

`check_quality.py` 执行 Ruff 和 mypy。`check.py` 检查仓库结构、运行测试和工具自检，并在临时目录验证安装、示例和卸载。测试结果须非空、零失败、零跳过。覆盖率报告位于 `.artifacts/checks/coverage/`。

[main 持续集成工作流](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml?query=branch%3Amain) 包含 Windows 和 Linux 上的 Python 3.11、3.13 检查。复核发布版本时，可用 `--require-full` 检查 Python 可执行行和分支是否还有缺口。跨环境的 SVN 和原生差分数据通过 `--merge-coverage` 合并。详见[开发与覆盖率说明](docs/development.md)。

## 版本与发行

[v0.5.0](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.0) 从 `cpp20` 打标签。发布说明和 `SOURCE_MANIFEST.json` 均注明源码提交。下载发布附件中的 ZIP 和 `SHA256SUMS`，放在同一目录，例如 `dist/`，然后从源码根目录运行以下命令。

```sh
python scripts/build_release.py --verify-dir dist
```

发布附件含逐文件清单 `SOURCE_MANIFEST.json`。GitHub 自动生成的源码归档没有这份清单，解压后可运行 `python scripts/validate.py` 检查仓库结构。

[架构与数据流](docs/architecture.md) · [安装与卸载](docs/installation.md) · [构建与发行流程](docs/releasing.md) · [许可证与分发说明](NOTICE.md)

## 开源致谢

感谢以下开源项目的作者与维护者提供源码、字体、实现参考和测试支持。

| 项目 | 在本工具集中的用途 |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | 为逆向技能提供可选的 stdio 服务、命令行和多实例管理。 |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) 与文泉驿原作者 | 提供转换后的点阵宋体 TTF、对应 PCF 和转换说明，用于字库构建及验证；原作者名单见 [WQY_AUTHORS.txt](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt)。 |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | 提供未修改的 1.93 版字体，作为多来源字库回归测试素材；同时感谢其上游 M+、BestTen-DOT 和 Fusion Pixel 的贡献者，完整署名与许可见 [上游声明](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt)。 |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | 可选的 PC-98 运行验证环境，也是 HDI/FDI、IPL1 与 FAT 字段语义的源码参考；所依据的版本见 [格式说明](skills/build-pc98-disk-toolchain/references/formats.md)。 |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow)、[fonttools/fonttools](https://github.com/fonttools/fonttools) | 图像处理、字体读取、原生点阵画布和字形构建。 |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | 技能元数据与 YAML 配置校验。 |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)、[FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | 音频解码与成品验证；测试通过 imageio-ffmpeg 提供独立安装的 FFmpeg。 |
| [Unicorn](https://github.com/unicorn-engine/unicorn) | COM、MZ 和 Win16 NE 的离线 x86 执行与端口观测。 |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | 在磁盘扩容回归测试中独立读回 FAT 文件，核验重建结果。 |
| [pybind11](https://github.com/pybind/pybind11) | 在 Python 和 C++26 计算核心之间传递缓冲区与计算结果。 |
| [astral-sh/ruff](https://github.com/astral-sh/ruff)、[python/mypy](https://github.com/python/mypy)、[coveragepy/coveragepy](https://github.com/coveragepy/coveragepy)、[python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema)、[astral-sh/uv](https://github.com/astral-sh/uv) | 静态诊断、分组类型检查、分支覆盖率统计、Schema 契约测试与跨平台依赖锁定。 |

字体转换链中的 [pcf2bdf](https://github.com/ganaware/pcf2bdf) 和 [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) 亦由 WQY 转换项目在其 [上游说明](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) 中记录。

以上项目保留各自的署名与许可。随仓库分发的第三方文件及来源哈希见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [third_party.json](third_party.json)；Python 依赖版本见 [运行依赖](requirements.txt)和[测试依赖](requirements-dev.txt)。

## 许可

项目代码、技能说明、原创文档与合成示例：**GPL-2.0-only**，见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)。

可选的 IDA-MCP 子模块沿用[上游许可](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/LICENSE)。

WQY 字体：GPL-2.0-only WITH Font-exception-2.0。第二测试字体保留完整的上游复合声明，其中包含 OFL-1.1 来源。详见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [来源哈希](third_party.json)。根许可证不替换字体许可。
