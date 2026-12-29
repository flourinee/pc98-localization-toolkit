# PC-98 Localization Toolkit

[![CI](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/flourinee/pc98-localization-toolkit)](https://github.com/flourinee/pc98-localization-toolkit/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](requirements.txt)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)

面向 PC-98（DOS 与 Windows 3.x／Win16）汉化工程的 Agent 技能与 Python 工具链，通过 10 个专用技能和 4 个共享技能覆盖逆向分析、脚本提取、双遍译校、点阵字库、图像／音频回插与发行验收。翻译阶段将纯文本与内联控制码分离，回导后对最终字节执行指针重定位与 OP 静态审计，避免变长译文破坏控制流、字槽边界或磁盘布局。仅需 Python 即可离线跑通自带的[合成项目](#快速开始)（`python scripts/run_example.py --out .artifacts/example`），热点计算可按需编译本地 C++ 扩展加速。

[English overview](README.en.md) · [安装与卸载](docs/installation.md) · [模块与数据流](docs/architecture.md) · [运行选项](docs/run-options.md) · [开发与校验](docs/development.md) · [版本迁移](docs/migration.md) · [发行流程](docs/releasing.md) · [更新日志](CHANGELOG.md)

```mermaid
flowchart LR
  A["1. 逆向与提取 (IDA / 磁盘 / NE / 主清单)"] --> B["2. 分离与双遍译校 (正文分离 / 术语 / 校对)"]
  B --> C["3. 字库与媒体重建 (多源点阵 / 索引图 / 音频)"]
  C --> D["4. 静态审计与验收 (OP 审计 / DOSBox-X / 发行)"]
```

## 0.4.0 通用构建

从 [双目标与路线示例](docs/production.md) 开始。同一份审定译文可以分别检查容量、重定位和回读。用 [排版编辑器](skills/build-pc98-text-toolchain/references/layout-editor.md) 预览窗口排版和动态变量，按轨迹审计整屏，导出新的译表。发行工具还支持存档迁移、差分安装与还原、光盘检查、语音核查和离线攻略。

[资源编解码](docs/alicesoft-formats.md) · [Win16 段扩展](skills/build-pc98-ne-toolchain/references/extend.md) · [Unicorn 离线执行](skills/debug-pc98-dosbox-x/references/x86-probe.md) · [迁移说明](docs/migration.md)

## 选择分支

| 分支 | 版本与用途 |
|---|---|
| [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20) | **0.4.0，默认分支**。新项目和日常更新选用此分支；纯 Python 即可跑通完整工作流，可选原生扩展仅需 C++20 编译器。 |
| [`main`](https://github.com/flourinee/pc98-localization-toolkit/tree/main) | **C++26 试验分支**。同步 0.4.0，在支持 `<meta>` 的工具链上用静态反射生成参数字段和元组解码。 |
| [`python`](https://github.com/flourinee/pc98-localization-toolkit/tree/python) | **纯 Python 分支**。共享 0.4.0 工具、规格和测试，默认只使用 Python，不包含 C++ 组件与其构建任务。 |

当前文档对应试验分支 `main`（日常使用请选用默认分支 [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20)）。首次使用可从[快速开始](#快速开始)运行示例，已有安装可直接查看[技能更新步骤](#安装与更新技能)。只想暂时关闭加速时，在新进程中设置 `PC98_BACKEND=python` 即可。

## 快速开始

准备 Python 3.11 或更高版本。CI 覆盖 Windows x64 和 Linux x64 上的 CPython 3.11、3.13。首次使用可克隆仓库，也可从 [GitHub Releases](https://github.com/flourinee/pc98-localization-toolkit/releases) 获取对应版本的源码。

```sh
git clone -b main https://github.com/flourinee/pc98-localization-toolkit.git
cd pc98-localization-toolkit
```

在源码根目录为当前终端创建并激活虚拟环境。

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

安装[运行依赖](requirements.txt)，检查环境并跑通[合成项目](examples/minimal-project/README.md)。

```sh
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/run_example.py --out .artifacts/example
```

打开 `.artifacts/example/example-report.json`，检查 `ok`、`no_edit_identity` 和 `semantic_reference_preserved` 是否均为 `true`。同目录包含文本主清单、CSV、OP 审计、翻译审计、重建文件和字形组件。示例使用仓库自带素材，可离线运行。

[静态解释器示例](examples/static-interpreter/README.md)演示如何从[带证据的 OP 规格](skills/build-pc98-text-toolchain/references/static-interpreter.md)生成解析器、控制流图和事件轨迹，并将生成的适配器接入 OP 审计。

## 安装与更新技能

默认安装 14 个技能和共享运行库 `pc98-runtime`，目标为 `$CODEX_HOME/skills`，未设置 `CODEX_HOME` 时使用 `~/.codex/skills`。每次安装只更新一个目录。如果还使用 `~/.agents/skills`，请为该目录单独执行安装和验证，在每条 `scripts/install.py` 命令后加上 `--target "$HOME/.agents/skills"`。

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

原生清单绑定源码提交、平台和 Python ABI。更新源码后重新运行构建命令，再用生成的清单安装。切换编译器或解释器时，可按[构建与性能说明](docs/cpp-migration.md)选择新的构建目录。

在新进程中运行安装目录里的脚本，用 `PC98_BACKEND` 选择后端。

| 值 | 行为 |
|---|---|
| `auto`（默认） | 有兼容扩展时加速 LZSS 压缩、四平面显存解码、索引图比较和 PCM 统计。LZSS 解压与位图校验使用 Python。 |
| `python` | 全部使用 Python，跳过扩展加载。 |
| `native` | 强制使用原生实现，覆盖八项能力（另含二进制差异区间与批量重定位）。缺少所需能力时报告错误。 |

### 确认安装结果

`verify` 返回 `"ok": true` 和 `"changed_skills": []` 表示已部署文件与安装回执一致。安装了扩展时，它还会核对二进制哈希、能力清单并执行原生自检。用同一组安装参数再次执行 `--dry-run`，`"updated_components": []` 表示当前目标已是所选版本。

安装器用临时目录完成替换与回滚，回执记录源码提交和文件哈希。开发与版本恢复使用 Git。使用 `--replace` 前先将需要保留的本地修改纳入仓库。指定其他目标、运行已安装副本的示例及卸载步骤见[安装指南](docs/installation.md)。

## 开发与测试

测试和夹具位于仓库的 `tests/`。安装[开发依赖](requirements-dev.txt)后运行以下检查。

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
```

`check_quality.py` 执行 Ruff 和 mypy。`check.py` 检查仓库结构、运行测试和工具自检，并在临时目录验证安装、示例和卸载。测试结果须非空、零失败、零跳过。覆盖率报告位于 `.artifacts/checks/coverage/`。

## 十个专用模块

| 技能 | 主要用途 |
|---|---|
| [build-pc98-disk-toolchain](skills/build-pc98-disk-toolchain/SKILL.md) | HDI/FDI 提取、回插、动态簇分配与 HDI 按需扩容 |
| [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md) | PC-98 Windows/Win16 NE 分段、资源、字符串表回插、原生字串扫描与重定位／补丁审计 |
| [reverse-pc98-ida](skills/reverse-pc98-ida/SKILL.md) | IDA 逆向、加载器、解释器与消费者证据 |
| [build-pc98-text-toolchain](skills/build-pc98-text-toolchain/SKILL.md) | 文本主清单、提取／回导、语义重定位与 OP 静态审计 |
| [rebuild-pc98-music](skills/rebuild-pc98-music/SKILL.md) | 驱动／音源方法与音频成品验证 |
| [rebuild-pc98-images](skills/rebuild-pc98-images/SKILL.md) | 索引图像回插与像素／调色板比较 |
| [translate-pc98-text](skills/translate-pc98-text/SKILL.md) | 术语、一遍纯文本翻译与质量校对、结构分离／按偏移回插、本地模型、漏译导出与回写 |
| [build-pc98-fonts](skills/build-pc98-fonts/SKILL.md) | 稳定码表、多来源点阵、模拟器或游戏内置字库适配 |
| [debug-pc98-dosbox-x](skills/debug-pc98-dosbox-x/SKILL.md) | 隔离调试、显存、状态与路线对照 |
| [build-pc98-release](skills/build-pc98-release/SKILL.md) | 项目依赖、容量、字体源码包、可选 HDI 及最终验收 |

四个共享技能分别是 [`ida-mcp-reverse`](skills/ida-mcp-reverse/SKILL.md)、[`localize-game-text-two-pass`](skills/localize-game-text-two-pass/SKILL.md)、[`game-compression-codecs`](skills/game-compression-codecs/SKILL.md)、[`compose-native-font-canvas`](skills/compose-native-font-canvas/SKILL.md)。公共运行库 `pc98-runtime` 提供 `pc98_toolkit` 包，并保留原有脚本入口。

## 运行契约与选项

翻译从文本工具链已验收的[全游戏提取交接](skills/build-pc98-text-toolchain/references/full-extraction-gate.md)开始。

开工前与作者确定本次构建方式，已有会话决定可直接沿用。见[首步问题与配置](skills/pc98-runtime/USAGE.md#技能的第一步)和[各技能选项](docs/run-options.md)。

正文分离后翻译一次，校对后回插结构，再对最终消费者字节做 OP 验收。各阶段依据如下。

- 译者与校对者按同一份[质量与取舍契约](skills/localize-game-text-two-pass/references/translation-quality.md)工作。日译中例句和按项目启用的段内排版分别见[语言差异](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md)和[排版约定](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md)。
- PC-98 批次用 `restore_text_structure.py` 恢复最终文本。字段、偏移和回导条件见[结构回插契约](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md)。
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

`doctor.py` 检查 Python 依赖、配置路径及 PATH 中的程序。CINEMA 案例中的地址和计数按记录的版本使用。

逆向分析与实机验证按项目需要准备 IDA、DOSBox-X、游戏输入及适配器。[上游 IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) 通过可选 Git 子模块固定到 [v5.2.0](https://github.com/Captain-AI-Hub/IDA-MCP/releases/tag/v5.2.0)，支持按 `instance_id` 区分多个数据库。普通安装无需拉取子模块。发行包保留逆向技能，排除上游源码。使用 `python scripts/doctor.py --check-ida` 查看运行环境与实例，详见[子模块与多实例配置](docs/ida-mcp.md)。

合成测试验证工具行为，实机解码、运行时序、自然路线通关和分发授权由具体项目证据确认。

## 版本与发行

源码历史由 [GitHub 仓库](https://github.com/flourinee/pc98-localization-toolkit) 的提交和版本标签管理。每次正式发行应注明对应 tag 与 commit；GitHub Release 会自动提供该标签的 `Source code (zip)` 和 `Source code (tar.gz)`，通常无需再上传一份相同源码的 ZIP。

可直接使用的发行附件仍需包含运行必需的 Python 脚本、技能、公共运行库、资源、依赖说明和适用许可。若发行二进制程序，仍须满足相应 GPL 许可证的对应源码提供要求。

需要离线交付、逐文件清单与独立校验和，或验证发行工具时，可在已提交的 Git 工作树（或配合 `--source-manifest` 的无 Git 源码目录）中构建并校验源码包：

```sh
python scripts/build_release.py --out dist
python scripts/build_release.py --verify-dir dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.4.0.zip
```

此命令生成的源码包包含源代码、许可、测试与合成示例，附内部 `SOURCE_MANIFEST.json` 并与外部 `SHA256SUMS` 一起原子发布。ZIP 使用固定顺序、时间戳、权限和不依赖 zlib 版本的存储方式；`--verify-dir` 同时校验 `SHA256SUMS` 与目录内归档。GitHub 自动生成的源码归档不带这些额外清单，不能使用此处的 `--verify` / `--verify-dir` 校验。详细步骤见 [发行流程](docs/releasing.md)。

## 开源致谢

感谢以下开源项目的作者与维护者，它们为本工具集提供了源码、字体、实现参考和运行／测试支持：

| 项目 | 在本工具集中的用途 |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | 为逆向技能提供可选的 stdio 服务、命令行和多实例管理。 |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) 与文泉驿原作者 | 提供转换后的点阵宋体 TTF、对应 PCF 和转换说明，用于字库构建及验证；原作者名单见 [WQY_AUTHORS.txt](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt)。 |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | 提供未修改的 1.93 版字体，作为多来源字库回归测试素材；同时感谢其上游 M+、BestTen-DOT 和 Fusion Pixel 的贡献者，完整署名与许可见 [上游声明](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt)。 |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | 可选的 PC-98 运行验证环境，也是 HDI/FDI、IPL1 与 FAT 字段语义的源码参考；所依据的版本见 [格式说明](skills/build-pc98-disk-toolchain/references/formats.md)。 |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow)、[fonttools/fonttools](https://github.com/fonttools/fonttools) | 图像处理、字体读取、原生点阵画布和字形构建。 |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | 技能元数据与 YAML 配置校验。 |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)、[FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | 音频解码与成品验证；测试通过 imageio-ffmpeg 提供独立安装的 FFmpeg。 |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | 在磁盘扩容回归测试中独立读回 FAT 文件，核验重建结果。 |
| [pybind11](https://github.com/pybind/pybind11) | 在 Python 和 C++26 计算核心之间传递缓冲区与计算结果。 |
| [astral-sh/ruff](https://github.com/astral-sh/ruff)、[python/mypy](https://github.com/python/mypy)、[coveragepy/coveragepy](https://github.com/coveragepy/coveragepy)、[python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema)、[astral-sh/uv](https://github.com/astral-sh/uv) | 静态诊断、分组类型检查、分支覆盖率统计、Schema 契约测试与跨平台依赖锁定。 |

字体转换链中的 [pcf2bdf](https://github.com/ganaware/pcf2bdf) 和 [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) 亦由 WQY 转换项目在其 [上游说明](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) 中记录。

以上项目保留各自的署名与许可。随仓库分发的第三方文件及来源哈希见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [third_party.json](third_party.json)；Python 依赖版本见 [运行依赖](requirements.txt)和[测试依赖](requirements-dev.txt)。

## 许可

项目代码、技能说明、原创文档与合成示例：**GPL-2.0-only**，见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)。

可选的 IDA-MCP 子模块沿用[上游许可](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/LICENSE)。

WQY 字体：GPL-2.0-only WITH Font-exception-2.0。第二测试字体保留完整的上游复合声明，其中包含 OFL-1.1 来源。详见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [来源哈希](third_party.json)。根许可证不替换字体许可。
