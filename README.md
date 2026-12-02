# PC-98 Localization Toolkit

面向 PC-98 汉化与资源重建的 **10 个专用技能、4 个共享技能和可直接运行的 Python 工具**，附共享运行库 `pc98-runtime`（`pc98_toolkit`）及本地修订的独立 IDA-MCP 完整源码组件。工具集原创代码与技能说明采用 GPL-2.0-only；独立 IDA-MCP 组件采用 GPL-3.0-only，字体及上游文档保留各自许可。

[English overview](README.en.md) · [安装与卸载](docs/installation.md) · [模块与数据流](docs/architecture.md) · [运行选项](docs/run-options.md) · [开发与校验](docs/development.md) · [版本迁移](docs/migration.md) · [发行流程](docs/releasing.md)

## 环境

- Python 3.11 或更高；CI 配置覆盖 Windows/Linux 与 Python 3.11/3.13。
- 普通解析、检查、字库和合成示例可独立运行。
- 本地修订的 IDA-MCP 源码位于 [components/ida-mcp](components/ida-mcp/README.md)，保留上游来源、本地修订、测试和许可；安装与离线验证见 [使用说明](docs/ida-mcp.md)。
- 实际逆向／实机验证另需用户自己的 IDA、DOSBox-X、游戏输入及对应适配器；IDA 插件另行安装。
- 仓库自带许可完整且哈希固定的 WQY 源字体和第二字体测试素材，不依赖个人技能目录。

## 快速开始

克隆仓库，或从 [GitHub Releases](https://github.com/flourinee/pc98-localization-toolkit/releases) 下载并解压对应版本的源码归档后，在源码根目录操作。

Windows PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -X utf8 scripts/doctor.py
.\.venv\Scripts\python.exe -X utf8 scripts/check.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_example.py --out .artifacts/example
```

Linux：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python scripts/doctor.py
python scripts/check.py
python scripts/run_example.py --out .artifacts/example
```

仅使用运行工具时安装 [requirements.txt](requirements.txt)；运行完整回归与静态校验安装 [requirements-dev.txt](requirements-dev.txt)。依赖入口使用包含版本、平台条件及发行文件 SHA-256 哈希的独立通用锁文件（`requirements.lock`、`requirements-dev.lock` 及 `components/ida-mcp/requirements.lock`），可用 `python scripts/lock_dependencies.py` 更新。

`scripts/check.py` 执行结构校验、全部 6 组必需的 `unittest` 套件（要求非空结构化结果且零失败／零跳过）、工具自检和平面部署冒烟测试；加 `--coverage` 生成共享运行库分支覆盖报告。维护代码时另运行 `python scripts/check_quality.py` 执行 Ruff 静态诊断与分组 Mypy 类型检查，并运行 `python -m pip check`。详见 [开发与校验](docs/development.md)。

合成示例不调用在线服务、IDA 或模拟器。输出包含主清单、CSV、OP 与翻译审计、重建二进制、字形组件和项目清单，详见 [示例说明](examples/minimal-project/README.md)。示例中的审校账本是明确标记的静态测试数据；真实翻译应按实际流程执行校对，并保留真实校对证据。

新增[静态解释器](skills/build-pc98-text-toolchain/references/static-interpreter.md)：将带证据哈希的逆向 OP JSON 自动构建为解析器和离线解释器，导出控制流图、状态变化及语义事件，并接入现有 OP 审计。[可运行示例](examples/static-interpreter/README.md)包含分支、调用／返回、整数回绕和等待事件。

## 安装为技能

在已配置好依赖的 Python 环境运行：

```sh
python scripts/install.py install --dry-run
python scripts/install.py install
python scripts/install.py verify
```

默认安装到 `CODEX_HOME` 下的 `skills`；未设置 `CODEX_HOME` 时使用用户主目录中的 `.codex/skills`。也可显式选择目标：

```sh
python scripts/install.py install --target .artifacts/installed-skills
python scripts/install.py verify --target .artifacts/installed-skills
python scripts/run_example.py --skills-dir .artifacts/installed-skills --out .artifacts/installed-example
python scripts/install.py uninstall --target .artifacts/installed-skills
```

源码在 Git 仓库中开发、提交和回退，安装目录只是部署副本。安装器自动包含代码依赖与 `pc98-runtime` 资源目录（不新增技能入口），在目标旁使用隔离的临时暂存区完成原子替换与失败回滚，更新时跳过未变动组件，并在 receipt v2 中记录源码提交与安装文件哈希，不生成长期备份。未受管理或被修改的同名目录需要显式 `--replace`；需保留的修改先纳入 Git。卸载移除部署副本。详见 [安装契约](docs/installation.md)。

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

共享技能为 `ida-mcp-reverse`、`localize-game-text-two-pass`、`game-compression-codecs`、`compose-native-font-canvas`，与公共运行库资源 `pc98-runtime`（含 `pc98_toolkit` 包，原脚本路径保留兼容入口）均位于 `skills/` 中。

## 运行契约与选项

**全游戏原文提取前置条件**：所有翻译活动必须等待全游戏原文完整提取并核验（含分支、原生界面及图像文字）。此前统一标记 `blocked`，覆盖主执行者、子代理、本地模型、术语译名、翻译／校对及补译回写；详见 [完整提取契约](skills/build-pc98-text-toolchain/references/full-extraction-gate.md)。

**任务契约、配置优先级与运行开关**：技能开工前集中询问主要关键契约项，沿用本会话已有确认；常规实现参数由执行者自主决定。翻译保持忠实可靠，正式打包前必须通过适用静态校验。`--config` 提供默认参数与上下文绑定，命令行显式参数可覆盖配置值。项目索引的 `run_options` 包含八项布尔开关（双模拟器字库、翻译子代理、跳过校对／复译、允许动态检查、构建音乐、提取 CG、构建 HDI 映像、工程 Git/SVN 版本管理）与字库部署模式 `font_deployment=emulator|embedded`；完整说明见 [运行选项](docs/run-options.md) 与 [执行契约](skills/pc98-runtime/USAGE.md)。

**纯文本一遍翻译、质量校对与结构回插**：现行翻译与审校流程为 **结构分离 → 一遍纯文本翻译 → 纯文本校对 → 按偏移回插 → 技术验收**（共享技能沿用 `localize-game-text-two-pass` 名称以保持兼容）。
- 一次翻译同时满足四项质量要求（准确忠实贴近原义 → 角色身份与个性化用语 → 自然目标语阅读习惯与中日语言差异润色 → 基于全文理解的原作风格），仅在充分分析并尝试合理方案后仍极大概率无法兼顾时，才按 4→3→2→1 逐级作最小范围退让并记录依据；校对逐项验收并作必要修正，不计作第二遍翻译。默认保持 `require_two_pass=false`、`skip_second_pass_and_review=false`；`require_independent_review` 与 `require_full_read` 为显式可选方法开关。语言润色与按项目启用的段内排版见 [中日语言差异与本地化讨论](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md) 与 [按项目启用的段内排版](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md)。
- 翻译前按已确认规则分离内联控制符、特殊符号、变量与占位符，普通标点留在正文；校对完成后按保存的纯文本 Unicode 码点偏移 `min(保存偏移, 校对后正文长度)` 回插（越界追加句末、同位置保持原顺序），再执行技术与 OP 验收。共用工具为 `skills/localize-game-text-two-pass/scripts/text_structure.py`，PC-98 批次使用 `skills/translate-pc98-text/scripts/restore_text_structure.py`；含 `structures.json` 的纯文本候选目录禁止直接导入主清单，必须先回插。详见 [分离、回插与工具契约](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md)。
- 翻译前须向开发者确认 `allow_localized_adaptation=null|false|true`（默认 `null` 表示未回答），明确是否允许在准确反映原意的基础上进行本地化重排、俚语／短注释及相应控制调整；实际跨条目与控制改写由项目适配器按源／目标映射及变更计划实现，见 [翻译调整契约](skills/translate-pc98-text/references/translation-contract.md#localized-adaptation)。
- 忠实翻译与后续内容编辑分离，项目声明注明来源，问题单独记录，见 [忠实翻译与后续复核](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md)；遇到受限内容或范围争议时按实际分支与完整语义单元逐 ID 审核，见 [分支细化审核](skills/localize-game-text-two-pass/references/restricted-content-scope-review.md)。

**本地模型、漏译导出与单项目交接**：翻译和构建总控共用 `translation_options`，支持 `agent` 或本机 OpenAI 兼容后端（`local-openai`）生成纯文本候选（输出 `structures.json`、`plain-review.json` 与待校对 CSV，所有新候选保持 `pending`），以及扫描漏译、导出补译批次和冲突校验原子回写主线。导出未翻译项时自动生成项目专用 `HANDOFF.md`，绑定项目名称、补充说明、导出范围、审校设置和回写要求。详见 [补译与本地模型](skills/translate-pc98-text/references/gap-exchange-and-local-model.md) 与 [单项目交接](skills/translate-pc98-text/references/project-gap-handoff.md)。

**五列最小 CSV 与 OP 静态验收**：`translation_options.text_csv_layout=minimal` 仅导出五列：`id`、`offset`（原始文件偏移）、`translation_draft`、`translation_second`（历史兼容／显式额外翻译字段，现行流程不新增值）、`translation_final`；身份指纹与补译采用决定由配套文件保留，主清单与常规回导使用已恢复结构的文本，见 [五列最小 CSV](skills/build-pc98-text-toolchain/references/minimal-csv.md)。静态验收必须验证最终编码字节不被解释为 OP，并与源控制符、操作数、顺序和语义目标逐项一致；翻译审计、本地化 `pack` 阶段与发行门槛均要求当前有效的 OP 报告，关闭动态检查或跳过校对均不豁免，见 [OP 静态验收](skills/build-pc98-text-toolchain/references/op-static-audit.md)。

**字库部署、Win16 NE、HDI 扩容与工程版本管理**：
- `run_options.font_deployment` 可选 `emulator`（兼容旧配置的默认值）或 `embedded`（游戏自带点阵资源）。内置方式复用点阵生成工具，由项目实现资源加载与取字适配，与双模拟器外部字库构建互斥；取字接口、缓存／分段内存、差异字体验证及最终包验收见 [内置字库经验与用法](skills/build-pc98-fonts/references/embedded-fonts.md)。
- PC-98 Windows 3.x／Win16 游戏走 NE 分支，保留保护模式段／远指针与 GDI 字体约束，并提供离线原生字串扫描、重定位审计与代码补丁审计（`ne_tool.py scan-native-strings` / `audit-relocations` / `audit-patch`）；NE 不等同于 DOS MZ 或 PE，见 [NE 工具链](skills/build-pc98-ne-toolchain/SKILL.md) 与 [代码补丁审计](skills/build-pc98-ne-toolchain/references/ne-code-patch-audit.md)。
- HDI 打包支持按全量变更自动分配簇空间，容量不足时按需扩充末尾 FAT12/16 卷和镜像，并在测试中以独立 FAT 读取器核验读回；详见 [HDI 动态扩容](skills/build-pc98-disk-toolchain/references/hdi-growth.md)。
- 可选运行开关 `enable_project_vcs`（默认 `false`）启用后为每个工程复用／建立 Git 或本地 SVN（总控可选 `project_vcs_backend=auto|git|svn`），所有文件更新使用显式提交记录，不留旧文件备份；详见 [工程版本管理](skills/build-pc98-release/references/project-version-control.md)。

## 配置与证据范围

复制 [config.example.json](config.example.json) 为被 Git 忽略的 `config.local.json`，填写自己的工具路径，再执行：

```sh
python scripts/doctor.py --config config.local.json
```

`doctor.py` 只检查配置、路径和 Python 依赖，不启动外部程序。源码中的 CINEMA 路径、计数与地址属于限定版本的历史案例，非仓库输入或通用默认值。

脚本测试证明工具行为。真实游戏的消费者、压缩解码、时序、字库加载和自然路线需要项目级证据。音乐驱动执行器、芯片合成、游戏编解码器和安装器由具体项目实现。

## 版本与发行

源码历史由 [GitHub 仓库](https://github.com/flourinee/pc98-localization-toolkit) 的提交和版本标签管理。每次正式发行应注明对应 tag 与 commit；GitHub Release 会自动提供该标签的 `Source code (zip)` 和 `Source code (tar.gz)`，通常无需再上传一份相同源码的 ZIP。

可直接使用的发行附件仍需包含运行必需的 Python 脚本、技能、公共运行库、资源、依赖说明和适用许可。若发行二进制程序，仍须满足相应 GPL 许可证的对应源码提供要求。

需要离线交付、逐文件清单与独立校验和，或验证发行工具时，可在已提交的 Git 工作树（或配合 `--source-manifest` 的无 Git 源码目录）中构建并校验源码包：

```sh
python scripts/build_release.py --out dist
python scripts/build_release.py --verify-dir dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.2.0.zip
```

此命令生成的源码包包含源代码、许可、测试与合成示例，附内部 `SOURCE_MANIFEST.json` 并与外部 `SHA256SUMS` 一起原子发布。ZIP 使用固定顺序、时间戳、权限和不依赖 zlib 版本的存储方式；`--verify-dir` 同时校验 `SHA256SUMS` 与目录内归档。GitHub 自动生成的源码归档不带这些额外清单，不能使用此处的 `--verify` / `--verify-dir` 校验。详细步骤见 [发行流程](docs/releasing.md)。

## 开源致谢

感谢以下开源项目的作者与维护者，它们为本工具集提供了源码、字体、实现参考和运行／测试支持：

| 项目 | 在本工具集中的用途 |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | 独立 IDA-MCP 组件的上游；仓库保留 0.8.1 基线、本地修改和 GPL-3.0-only 许可，详见 [来源记录](components/ida-mcp/UPSTREAM.json)。 |
| [mahmoudimus/ida-sigmaker](https://github.com/mahmoudimus/ida-sigmaker) | IDA-MCP 内嵌的签名生成与扫描引擎；原作者署名和 MIT 声明保留在 [_sigmaker.py](components/ida-mcp/ida_mcp/_sigmaker.py)。 |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) 与文泉驿原作者 | 提供转换后的点阵宋体 TTF、对应 PCF 和转换说明，用于字库构建及验证；原作者名单见 [WQY_AUTHORS.txt](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt)。 |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | 提供未修改的 1.93 版字体，作为多来源字库回归测试素材；同时感谢其上游 M+、BestTen-DOT 和 Fusion Pixel 的贡献者，完整署名与许可见 [上游声明](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt)。 |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | 可选的 PC-98 运行验证环境，也是 HDI/FDI、IPL1 与 FAT 字段语义的源码参考；所依据的版本见 [格式说明](skills/build-pc98-disk-toolchain/references/formats.md)。 |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow)、[fonttools/fonttools](https://github.com/fonttools/fonttools) | 图像处理、字体读取、原生点阵画布和字形构建。 |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | 技能元数据与 YAML 配置校验。 |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)、[FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | 音频解码与成品验证；测试通过 imageio-ffmpeg 提供独立安装的 FFmpeg。 |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | 在磁盘扩容回归测试中独立读回 FAT 文件，核验重建结果。 |
| [astral-sh/ruff](https://github.com/astral-sh/ruff)、[python/mypy](https://github.com/python/mypy)、[coveragepy/coveragepy](https://github.com/coveragepy/coveragepy)、[python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema)、[astral-sh/uv](https://github.com/astral-sh/uv) | 静态诊断、分组类型检查、分支覆盖率统计、Schema 契约测试与跨平台依赖锁定。 |

独立 IDA-MCP 组件还使用 [FastMCP](https://github.com/PrefectHQ/fastmcp)、[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)、[Starlette](https://github.com/Kludex/starlette)、[Uvicorn](https://github.com/Kludex/uvicorn)、[Pydantic](https://github.com/pydantic/pydantic)、[pytest](https://github.com/pytest-dev/pytest) 和 [Colorama](https://github.com/tartley/colorama)，感谢这些项目提供协议、服务、数据校验与测试支持。

字体转换链中的 [pcf2bdf](https://github.com/ganaware/pcf2bdf) 和 [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) 亦由 WQY 转换项目在其 [上游说明](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) 中记录。

以上项目保留各自的署名与许可。随仓库分发的第三方文件及来源哈希见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [third_party.json](third_party.json)；Python 依赖版本见 [运行依赖](requirements.txt)、[测试依赖](requirements-dev.txt) 和 [IDA-MCP 依赖](components/ida-mcp/requirements.txt)。

## 许可

项目代码、技能说明、原创文档与合成示例：**GPL-2.0-only**，见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)。

独立 IDA-MCP 组件及其本地修改：**GPL-3.0-only**，见组件的 [LICENSE](components/ida-mcp/LICENSE) 和 [来源记录](components/ida-mcp/UPSTREAM.json)。它通过单独进程和 MCP 与技能配合，根许可证不替换该组件许可证。

WQY 字体：GPL-2.0-only WITH Font-exception-2.0。第二测试字体保留完整的上游复合声明，其中包含 OFL-1.1 来源。详见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [来源哈希](third_party.json)。根许可证不替换字体许可。

本仓库不包含原游戏程序、脚本、盘镜像、驱动、游戏字库模板或个人运行报告。
