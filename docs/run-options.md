# 运行选项

翻译前通过 `allow_localized_adaptation=null|false|true`（默认 null）确认是否允许在准确反映原意的基础上进行本地化语序重排、俚语／短注释增补及相应控制调整。正文与控制符先分离，仅翻译正文，构建时合并；见[契约说明](../skills/translate-pc98-text/references/translation-contract.md#localized-adaptation)。

开始翻译前需满足[游戏原文全部提取](../skills/build-pc98-text-toolchain/references/full-extraction-gate.md)。完整的格式、优先级与命令示例见[配置用法](../skills/pc98-runtime/USAGE.md)。

按任务选择八项开关：[同时构建 NP2/DOSBox-X 字库、翻译子代理、跳过复译与校对、允许动态检查、构建音乐、提取 CG、构建 HDI 映像、工程 Git/SVN 版本管理](../skills/pc98-runtime/USAGE.md#八项运行开关)。它们位于[项目配置示例](../run-options.example.json)的 `run_options`，并覆盖各技能同名设置。同组枚举 `font_deployment=emulator|embedded` 统一字体与发行模块；详见[内置字库](../skills/build-pc98-fonts/references/embedded-fonts.md)。

翻译和构建总控共用 `translation_options`（`agent` 或 `local-openai` 后端、模型地址与预算、审校方法开关、补译回写字段及 `text_csv_layout`）。详见[补译导出／主线回写与本地模型详细用法](../skills/translate-pc98-text/references/gap-exchange-and-local-model.md)、[单项目交接](../skills/translate-pc98-text/references/project-gap-handoff.md)、[最小 CSV](../skills/build-pc98-text-toolchain/references/minimal-csv.md)、[OP 静态校验](../skills/build-pc98-text-toolchain/references/op-static-audit.md)、[HDI 动态容量](../skills/build-pc98-disk-toolchain/references/hdi-growth.md)与[工程版本管理](../skills/build-pc98-release/references/project-version-control.md)。

| 模块 | 可复制配置 | 参数说明 |
|---|---|---|
| HDI/FDI 磁盘 | [defaults.json](../skills/build-pc98-disk-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-disk-toolchain/references/options.md) |
| Win16 NE | [defaults.json](../skills/build-pc98-ne-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-ne-toolchain/references/options.md) |
| IDA 逆向 | [defaults.json](../skills/reverse-pc98-ida/config/defaults.json) | [选项说明](../skills/reverse-pc98-ida/references/options.md) |
| 文本提取 | [defaults.json](../skills/build-pc98-text-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-text-toolchain/references/options.md) |
| 音乐重建 | [defaults.json](../skills/rebuild-pc98-music/config/defaults.json) | [选项说明](../skills/rebuild-pc98-music/references/options.md) |
| 图像重建 | [defaults.json](../skills/rebuild-pc98-images/config/defaults.json) | [选项说明](../skills/rebuild-pc98-images/references/options.md) |
| 翻译 | [defaults.json](../skills/translate-pc98-text/config/defaults.json) | [选项说明](../skills/translate-pc98-text/references/options.md) |
| 字库构建 | [defaults.json](../skills/build-pc98-fonts/config/defaults.json) | [选项说明](../skills/build-pc98-fonts/references/options.md) |
| 调试 | [defaults.json](../skills/debug-pc98-dosbox-x/config/defaults.json) | [选项说明](../skills/debug-pc98-dosbox-x/references/options.md) |
| 构建发行版 | [defaults.json](../skills/build-pc98-release/config/defaults.json) | [选项说明](../skills/build-pc98-release/references/options.md) |

初始化与查看配置：

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
python skills/pc98-runtime/pc98_options.py show --config work/options/project.json
```

## English usage summary

Each primary skill owns typed defaults and references. `--config` supplies default option values and optional `context` file paths, while explicit CLI flags override configured defaults. Shared skills inherit matching settings via `pc98_options.py inherit`. Machine paths checked by `doctor.py` remain separate in `config.local.json`.
