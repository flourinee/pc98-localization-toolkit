# 按任务选择技能与裁剪下载

[English quick guide](#english-quick-guide) · [安装与卸载](installation.md) · [完整依赖表](../toolkit.json)

**已有源码时，优先用 `--skill` 选择安装内容。** 如果还没下载，且暂时用不到内置字体或测试素材，可以先看[精简下载](#精简下载)。Git 分支决定是否带有原生扩展源码，安装选项决定 Agent 可以发现哪些技能。

## 按任务选择

先选一行，把第二列的名字交给 `--skill`。安装器沿 [`toolkit.json`](../toolkit.json) 的 `requires` 自动加入依赖。省略 `--skill` 会安装全部 14 项。基础用法见[快速开始](../README.md#快速开始)。

| 任务 / Task | 单选技能 / `--skill` | 技能数¹ | 约占用¹ |
|---|---|---:|---:|
| 脚本提取、排版编辑、路径分析 / Script & layout | [`build-pc98-text-toolchain`](../skills/build-pc98-text-toolchain/SKILL.md) | 1 | 516 KiB |
| 日译中、校对、补译 / Translation & review | [`translate-pc98-text`](../skills/translate-pc98-text/SKILL.md) | 3 | 773 KiB |
| HDI、FDI 和镜像内存档 / Disk images & saves | [`build-pc98-disk-toolchain`](../skills/build-pc98-disk-toolchain/SKILL.md) | 1 | 511 KiB |
| 点阵字库与 Win16 TTF / Font building | [`build-pc98-fonts`](../skills/build-pc98-fonts/SKILL.md) | 3 | 10.69 MiB |
| Win16 程序和资源 / NE tools | [`build-pc98-ne-toolchain`](../skills/build-pc98-ne-toolchain/SKILL.md) | 1 | 530 KiB |
| PC-98 引擎分析 / Engine analysis | [`reverse-pc98-ida`](../skills/reverse-pc98-ida/SKILL.md) | 2 | 452 KiB |
| 索引图与资源格式 / Indexed images | [`rebuild-pc98-images`](../skills/rebuild-pc98-images/SKILL.md) | 4 | 496 KiB |
| 音乐与音频核查 / Audio checks | [`rebuild-pc98-music`](../skills/rebuild-pc98-music/SKILL.md) | 4 | 515 KiB |
| CPU 探针和模拟器对照 / Debugging | [`debug-pc98-dosbox-x`](../skills/debug-pc98-dosbox-x/SKILL.md) | 6 | 715 KiB |
| 多目标构建、差分、光盘与发布 / Release tools | [`build-pc98-release`](../skills/build-pc98-release/SKILL.md) | 14 | 11.48 MiB |
| 已有文本的通用译校 / General review | [`localize-game-text-two-pass`](../skills/localize-game-text-two-pass/SKILL.md) | 1 | 496 KiB |
| 像素画与字形切片 / Pixel art and glyphs | [`compose-native-font-canvas`](../skills/compose-native-font-canvas/SKILL.md) | 1 | 493 KiB |
| IDA 地址和实例核对 / IDA helpers | [`ida-mcp-reverse`](../skills/ida-mcp-reverse/SKILL.md) | 1 | 430 KiB |
| 独立 LZSS 编解码 / LZSS only | [`game-compression-codecs`](../skills/game-compression-codecs/SKILL.md) | 1 | 25 KiB |

¹ 按 0.5.0 开发期间的独立目录实装测量（`cpp20` 提交 `2fcc3c0`，含像素画工具，未启用原生扩展）。技能数包含自动加入的依赖，不计共享运行库。体积包含所需的 `pc98-runtime`，不含回执、缓存、Python 环境、可选原生扩展和外部程序。实际大小随版本及文件系统变化。只有单独选择 `game-compression-codecs` 的基础安装无需运行库。

- **只做翻译**时选择 `translate-pc98-text`，自动带上 `build-pc98-text-toolchain` 和 `localize-game-text-two-pass`。已有通用双语文本、无需 PC-98 脚本接口时，可单选通用译校技能。
- **只想试用排版编辑器**时选择 `build-pc98-text-toolchain`，自备[窗口配置和文本主清单](../skills/build-pc98-text-toolchain/references/layout-editor.md)。字库构建需要另选字体技能。
- **需要发行总控**时选择 `build-pc98-release` 会带入全部 14 项。只处理磁盘镜像或对照模拟器画面时，优先选表中的专用技能。
- 部分说明会链接到未安装的可选技能，可在仓库中按需查阅。选择技能不会自动安装 IDA、模拟器或模型。

## 组合安装与验证

在源码根目录使用 Python 3.11 或更高版本。以下命令在独立示例目录试装，不会改动个人技能目录。先确认该目录未被其他项目使用。

```sh
python -m pip install -r requirements.txt
python scripts/install.py install --skill translate-pc98-text --target .artifacts/selected-skills --dry-run
python scripts/install.py install --skill translate-pc98-text --target .artifacts/selected-skills
python scripts/install.py verify --target .artifacts/selected-skills
```

先阅读预览，确认 `skills`、`resources`、`updated_components` 及 `remove_native`。成功核验会返回 `"ok": true` 和 `"changed_skills": []`。正式安装时对整组命令使用同一个目标。省略 `--target` 使用 `$CODEX_HOME/skills`，未设置时使用 `~/.codex/skills`。其他发现目录如 `~/.agents/skills` 需单独操作。自定义测试目录只用于试装，Agent 不会自动发现任意目录。

预览中的 `selection.components` 会说明每一项的选择原因，`required_by` 列出直接使用它的已选技能。逐级查看可追溯到最初的选择。`selection.installed_bytes` 是整组部署文件的字节数，`selection.staged_bytes` 只统计本次需更新组件的文件。两者都不代表磁盘峰值占用。原生扩展可能被移除时，检查 `selection.warnings` 和 `remove_native`。

**组合安装时，重复传入 `--skill` 并保留原有选择。** 例如在翻译基础上加磁盘工具，只需列出两项。安装器去重后共装 4 个技能和运行库，约 872 KiB。

```sh
python scripts/install.py install --skill translate-pc98-text --skill build-pc98-disk-toolchain --target .artifacts/selected-skills --dry-run
python scripts/install.py install --skill translate-pc98-text --skill build-pc98-disk-toolchain --target .artifacts/selected-skills
python scripts/install.py verify --target .artifacts/selected-skills
```

在这个组合上再加 `--skill build-pc98-fonts` 得到 6 个技能。再加 `--skill build-pc98-ne-toolchain` 得到 7 个。若要保留原生加速，安装和预览命令都要传入当前提交的 `--native-manifest`，详见[安装说明](installation.md)。

## 仅使用共享运行库中的命令

任意带有 `pc98-runtime` 的组合都可直接调用 `pc98-runtime/plan_tools.py`。只做 `wrap` 中文断行、`screen` 整屏检查、`migrate` 普通存档迁移或 `patch` 文件差分，无需安装带入全部 14 项的发行总控。镜像内的存档读写仍需磁盘工具。完整项目协调、发行验收与打包仍选 `build-pc98-release`。

例如使用前面试装的翻译组合，把以下内容保存为 `.artifacts/wrap.json`。

```json
{"window":{"width":32,"height":32},"text":"甲乙丙"}
```

```sh
python .artifacts/selected-skills/pc98-runtime/plan_tools.py wrap --plan .artifacts/wrap.json --out .artifacts/wrapped.json
```

结果文件的 `text` 字段应显示两行，第一行“甲乙”，第二行“丙”。其余动作按[计划文件说明](../skills/build-pc98-release/references/production.md)填写，计划中的路径相对于计划本身。输出请指定独立的新文件或目录。

## 从完整安装缩减

安装器按目标目录维护一份 `.pc98-toolkit-install.json`。传入较小的技能集合会被拒绝。先用新目录验证精简方案，或在原目录检查后卸载本工具链，再按需重装。以下示例只针对上面的试装目录。

```sh
python scripts/install.py verify --target .artifacts/selected-skills
python scripts/install.py uninstall --target .artifacts/selected-skills --dry-run
```

确认列表只包含打算移除的受管组件。若核验发现本地修改，先把要保留的内容放入自己的源码版本库。不要手动删掉回执、共享运行库或单个技能目录。

```sh
python scripts/install.py uninstall --target .artifacts/selected-skills
python scripts/install.py install --skill build-pc98-text-toolchain --target .artifacts/selected-skills
python scripts/install.py verify --target .artifacts/selected-skills
```

## 精简下载

完整源码 ZIP 解压后也可以选择安装，但下载时已经包含字体与测试夹具。下面演示用 Git 只取当前分支最近一次提交，跳过测试目录及文泉驿字体素材。适合仅提取文本、翻译或审校。请在新目录执行，保持路径模式的单引号。

```sh
git clone --branch cpp20 --depth 1 --filter=blob:none --no-checkout https://github.com/flourinee/pc98-localization-toolkit.git pc98-text
cd pc98-text
git sparse-checkout set --no-cone '/*' '!/tests/' '!/skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/'
git checkout cpp20
python -m pip install -r requirements.txt
python scripts/install.py install --skill translate-pc98-text --target .artifacts/selected-skills --dry-run
```

以上命令停在预览。确认后按上文的[组合安装与验证](#组合安装与验证)执行安装与核验。按 `2fcc3c0` 跟踪文件合计，工作树约从 14.72 MiB 减至 1.91 MiB，未计 `.git`。实际网络流量取决于服务器是否支持按需拉取。只加 `--depth 1` 仍会下载当前提交里的大文件。

**精简检出中必须显式选择技能。** 安装回执只核对已部署文件，不能发现上游被稀疏检出省略的所有素材。安装字体或发行技能、运行依赖字库的完整示例、构建原生扩展、执行完整测试和打包之前，先恢复本次检出的所有文件。

```sh
git sparse-checkout disable
```

这会补回当前版本的文件，保留浅历史。不要直接删除 `skills/` 下的其他目录，安装器会校验整个技能目录表。

## 三个容易混淆的选项

| 想改变什么 | 应该改哪里 |
|---|---|
| 少下载大文件 | 使用上面的 Git 稀疏检出。切换到 `python` 仍会带有字体。 |
| 减少 Agent 发现的技能 | 用 `scripts/install.py install --skill ...` 选择安装内容，同时核对其他发现目录。 |
| 只运行部分构建步骤 | 在完整源码中用[项目选项](run-options.md)选择任务。关闭音乐或 CG 步骤不会卸载技能。 |

## English quick guide

Use the [task table](#按任务选择) to choose a skill. Column three counts automatically selected skills. Column four includes the shared runtime where required, excluding Python packages and compiled extensions. The default selection and `build-pc98-release` both install all 14 skills.

Follow the [staging commands](#组合安装与验证) from the source root. Repeat `--skill` for each requested task and include your previous selection when expanding it. Check `remove_native` in the preview. Keep `--native-manifest` on both preview and install commands to retain acceleration. To [reduce an existing installation](#从完整安装缩减), test in a fresh directory first or verify, preview uninstall, remove the managed bundle and reinstall the smaller selection.

The preview shows dependency reasons and deployment byte counts in `selection`. Any skill set with `pc98-runtime` can run [standalone plan commands](#仅使用共享运行库中的命令) such as `wrap`, `screen`, `migrate` and `patch` without installing the full release coordinator.

The [sparse checkout](#精简下载) saves space for text work by omitting tests and bundled font assets. Always specify `--skill` there. Restore the files with `git sparse-checkout disable` before using fonts, the release coordinator, full examples, native builds or tests. Keep the original skills directory structure and installation receipt intact.
