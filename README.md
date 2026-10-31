# PC-98 Localization Toolkit

面向 PC-98 汉化与资源重建的 **10 个专用技能、4 个共享技能和可直接运行的 Python 工具**，另含自建 IDA-MCP 的完整源码组件。工具集原创代码与技能说明采用 GPL-2.0-only；独立 IDA-MCP 组件采用 GPL-3.0-only，字体及上游文档保留各自许可。

[English overview](README.en.md) · [安装与卸载](docs/installation.md) · [模块与数据流](docs/architecture.md) · [版本迁移](docs/migration.md) · [发行流程](docs/releasing.md)

## 环境

- Python 3.11 或更高；CI 配置覆盖 Windows/Linux 与 Python 3.11/3.13。
- 普通解析、检查、字库和合成示例可独立运行。
- 自建 IDA-MCP 源码位于 [components/ida-mcp](components/ida-mcp/README.md)，保留本地修订、测试和许可；安装与离线验证见 [使用说明](docs/ida-mcp.md)。
- 实际逆向／实机验证另需用户自己的 IDA、DOSBox-X、游戏输入及对应适配器；IDA 插件另行安装。
- 仓库自带许可完整且哈希固定的 WQY 源字体和第二字体测试素材，不依赖个人技能目录。

## 快速开始

克隆仓库或解压源码发行包后，在仓库根目录操作。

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

仅使用运行工具时安装 requirements.txt；运行完整回归测试安装 requirements-dev.txt。合成示例不调用在线服务、IDA 或模拟器。输出包含主清单、CSV、审计、重建二进制、字形组件和项目清单，详见 [示例说明](examples/minimal-project/README.md)。

示例中的审校账本是明确标记的静态测试数据；真实翻译应运行独立校对代理，并保留实际校对证据。

## 安装为技能

在已配置好依赖的 Python 环境运行：

```sh
python scripts/install.py install --dry-run
python scripts/install.py install
python scripts/install.py verify
```

默认安装到 CODEX_HOME 下的 skills；未设置 CODEX_HOME 时使用用户主目录中的 .codex/skills。也可显式选择目标：

```sh
python scripts/install.py install --target .artifacts/installed-skills
python scripts/install.py verify --target .artifacts/installed-skills
python scripts/run_example.py --skills-dir .artifacts/installed-skills --out .artifacts/installed-example
python scripts/install.py uninstall --target .artifacts/installed-skills
```

源码在 Git 仓库中开发、提交和回退，安装目录只是部署副本。安装器自动包含代码依赖，记录源码提交及安装文件哈希，不生成长期备份。未受管理或被修改的同名目录需要显式 --replace；需保留的修改先纳入 Git。卸载移除部署副本。详见 [安装契约](docs/installation.md)。

## 十个专用模块

| 技能 | 主要用途 |
|---|---|
| [build-pc98-disk-toolchain](skills/build-pc98-disk-toolchain/SKILL.md) | HDI/FDI 提取、回插、动态簇分配与 HDI 按需扩容 |
| [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md) | PC-98 Windows/Win16 NE 分段、资源、字符串表与回插 |
| [reverse-pc98-ida](skills/reverse-pc98-ida/SKILL.md) | IDA 逆向、加载器、解释器与消费者证据 |
| [build-pc98-text-toolchain](skills/build-pc98-text-toolchain/SKILL.md) | 文本主清单、提取／回导、语义重定位 |
| [rebuild-pc98-music](skills/rebuild-pc98-music/SKILL.md) | 驱动／音源方法与音频成品验证 |
| [rebuild-pc98-images](skills/rebuild-pc98-images/SKILL.md) | 索引图像回插与像素／调色板比较 |
| [translate-pc98-text](skills/translate-pc98-text/SKILL.md) | 术语、初翻／本地模型、全文校对、漏译导出与回写 |
| [build-pc98-fonts](skills/build-pc98-fonts/SKILL.md) | 稳定码表、多来源点阵、模拟器或游戏内置字库适配 |
| [debug-pc98-dosbox-x](skills/debug-pc98-dosbox-x/SKILL.md) | 隔离调试、显存、状态与路线对照 |
| [build-pc98-release](skills/build-pc98-release/SKILL.md) | 项目依赖、容量、来源包及最终验收 |

共享技能是 ida-mcp-reverse、localize-game-text-two-pass、game-compression-codecs、compose-native-font-canvas，均包含在 skills/ 中。

## 运行选项与首步确认

所有翻译活动必须等待全游戏原文完整提取并核验。此前统一标记 blocked，覆盖主执行者、子代理、本地模型、术语译名、初翻／校对及补译回写；详见[完整提取前置条件](skills/build-pc98-text-toolchain/references/full-extraction-gate.md)。

每次运行技能先确认本次动作及相关参数；已有会话选择直接复用，四个共享技能沿用上游结果。[十模块配置和详细用法](docs/run-options.md)提供独立配置、默认值、代码绑定与运行条件。用 `python skills/pc98-runtime/pc98_options.py init --out-dir work/options` 复制配置。

`run_options.font_deployment` 选择 `emulator`（兼容旧配置的默认值）或 `embedded`（游戏自带点阵资源）。内置方式复用点阵生成工具，由项目实现资源加载与取字适配；它与双模拟器外部字库构建互斥，不自动改变字体来源、码值或动态验证选择。取字接口、缓存／分段内存、差异字体验证及最终包验收见[内置字库经验与用法](skills/build-pc98-fonts/references/embedded-fonts.md)。

翻译和构建总控共用 `translation_options`，支持本机 OpenAI 兼容模型生成候选，以及检查漏译、导出补译 CSV 和冲突校验回写主线。校对子代理必须阅读全文和完整术语表，初翻与校对均以忠实、可靠、准确为首要标准。见[详细用法](skills/translate-pc98-text/references/gap-exchange-and-local-model.md)。

HDI 打包支持按文件与目录需求自动分配空间，容量不足时扩充末尾 FAT 卷和镜像。启用方式及独立读回验证见[动态扩容说明](skills/build-pc98-disk-toolchain/references/hdi-growth.md)。

导出未翻译项时自动附项目专用 HANDOFF.md，可加入项目名称和补充说明；来源、导出范围、审校设置和回写要求随批次绑定。见[交接用法](skills/translate-pc98-text/references/project-gap-handoff.md)。

新增运行开关 `enable_project_vcs`（默认 false）：启用后为每个工程复用／建立 Git 或本地 SVN，文件更新只用版本历史，不备份旧文件。总控可选 `project_vcs_backend=auto|git|svn`，详见[初始化与提交用法](skills/build-pc98-release/references/project-version-control.md)。

`translation_options.text_csv_layout=minimal` 导出恰好五列：ID、原始偏移、初翻、二次翻译、最终文本。身份指纹与补译采用决定由配套文件保留；见[最小 CSV 使用说明](skills/build-pc98-text-toolchain/references/minimal-csv.md)。

静态验收必须检查最终编码文本是否被解释为 OP，并与源控制符逐项比较。翻译审计及汉化发行门槛要求当前有效的 OP 报告；关闭动态检查或跳过校对均不豁免，见[适配器与验收命令](skills/build-pc98-text-toolchain/references/op-static-audit.md)。

## 配置与证据范围

复制 config.example.json 为被 Git 忽略的 config.local.json，填写自己的工具路径，再执行：

```sh
python scripts/doctor.py --config config.local.json
```

doctor 只检查配置、路径和 Python 依赖，不启动外部程序。源码中的 CINEMA 路径、计数与地址属于限定版本的历史案例，非仓库输入或通用默认值。

脚本测试证明工具行为。真实游戏的消费者、压缩解码、时序、字库加载和自然路线需要项目级证据。音乐驱动执行器、芯片合成、游戏编解码器和安装器由具体项目实现。

## 构建源码发行包

```sh
python scripts/build_release.py --out dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.2.0.zip
```

发行包包含源代码、许可、测试与合成示例，附内部 SOURCE_MANIFEST.json 和外部 SHA256SUMS。ZIP 使用固定顺序、时间戳、权限和不依赖 zlib 版本的存储方式。

## 许可

项目代码、技能说明、原创文档与合成示例：**GPL-2.0-only**，见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)。

独立 IDA-MCP 组件及其本地修改：**GPL-3.0-only**，见组件的 [LICENSE](components/ida-mcp/LICENSE) 和 [来源记录](components/ida-mcp/UPSTREAM.json)。它通过单独进程和 MCP 与技能配合，根许可证不替换该组件许可证。

WQY 字体：GPL-2.0-only WITH Font-exception-2.0。第二测试字体保留完整的上游复合声明，其中包含 OFL-1.1 来源。详见 [第三方声明](THIRD_PARTY_NOTICES.md) 与 [来源哈希](third_party.json)。根许可证不替换字体许可。

本仓库不包含原游戏程序、脚本、盘镜像、驱动、游戏字库模板或个人运行报告。

PC-98 Windows 3.x／Win16 游戏使用 NE 分支，保留保护模式段/远指针与 GDI 字体约束；NE 不等同于 DOS MZ 或 PE。忠实翻译与后续内容编辑分离，项目声明注明来源，问题单独记录，见[忠实性与后续复核](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md)。
