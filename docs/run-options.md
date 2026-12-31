# 运行选项说明

开工前可参考随技能安装的[开工前确认问题](../skills/pc98-runtime/USAGE.md#开工前询问作者的问题)，沿用当前会话里已经敲定的构建方式。是否允许在翻译时做跨句顺序或控制符调整，见[本地化调整说明](../skills/translate-pc98-text/references/translation-contract.md#localized-adaptation)；如果只是标准 FAT 磁盘的小项目，也可以先看[小项目快速流程](workflows-0.5.md#小项目快速流程)。

进入正式翻译前，需要先完成[全游戏原文提取核查](../skills/build-pc98-text-toolchain/references/full-extraction-gate.md)。完整的配置文件格式、优先级和命令行覆盖规则见[协作流程与配置说明](../skills/pc98-runtime/USAGE.md)。

项目级 `run_options` 提供八项布尔开关和一个字库部署枚举：[同时生成 NP2/DOSBox-X 两套字库、启用翻译子代理、跳过校对只做初稿、允许运行模拟器动态检查、重建音乐、导出 CG、生成 HDI 镜像、启用工程 Git/SVN 版本管理](../skills/pc98-runtime/USAGE.md#run-options)。它们集中在[项目配置示例](../run-options.example.json)中，会统一覆盖各技能的同名选项。同组的 `font_deployment=emulator|embedded` 用于选择外部模拟器字库还是游戏内置字库，详见[内置字库说明](../skills/build-pc98-fonts/references/embedded-fonts.md)。

翻译和发行模块共用 `translation_options`，用来设置翻译后端（`agent` 或 `local-openai`）、本地模型接口与调用预算、审校要求（其中 `require_independent_review` 默认开启，要求审阅者与译者不同）、补译回写字段以及 `text_csv_layout`。具体细节见[补译与本地模型用法](../skills/translate-pc98-text/references/gap-exchange-and-local-model.md)、[单项目补译交接](../skills/translate-pc98-text/references/project-gap-handoff.md)、[五列精简 CSV](../skills/build-pc98-text-toolchain/references/minimal-csv.md)、[OP 静态校验](../skills/build-pc98-text-toolchain/references/op-static-audit.md)、[HDI 动态扩容](../skills/build-pc98-disk-toolchain/references/hdi-growth.md)和[工程版本管理](../skills/build-pc98-release/references/project-version-control.md)。

| 模块 | 默认配置模板 | 参数说明 |
|---|---|---|
| HDI/FDI 磁盘 | [defaults.json](../skills/build-pc98-disk-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-disk-toolchain/references/options.md) |
| Win16 NE | [defaults.json](../skills/build-pc98-ne-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-ne-toolchain/references/options.md) |
| IDA 逆向 | [defaults.json](../skills/reverse-pc98-ida/config/defaults.json) | [选项说明](../skills/reverse-pc98-ida/references/options.md) |
| 文本提取 | [defaults.json](../skills/build-pc98-text-toolchain/config/defaults.json) | [选项说明](../skills/build-pc98-text-toolchain/references/options.md) |
| 音乐重建 | [defaults.json](../skills/rebuild-pc98-music/config/defaults.json) | [选项说明](../skills/rebuild-pc98-music/references/options.md) |
| 图像重建 | [defaults.json](../skills/rebuild-pc98-images/config/defaults.json) | [选项说明](../skills/rebuild-pc98-images/references/options.md) |
| 翻译与校对 | [defaults.json](../skills/translate-pc98-text/config/defaults.json) | [选项说明](../skills/translate-pc98-text/references/options.md) |
| 字库构建 | [defaults.json](../skills/build-pc98-fonts/config/defaults.json) | [选项说明](../skills/build-pc98-fonts/references/options.md) |
| 模拟器调试 | [defaults.json](../skills/debug-pc98-dosbox-x/config/defaults.json) | [选项说明](../skills/debug-pc98-dosbox-x/references/options.md) |
| 构建发行版 | [defaults.json](../skills/build-pc98-release/config/defaults.json) | [选项说明](../skills/build-pc98-release/references/options.md) |

初始化并查看生效配置：

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
python skills/pc98-runtime/pc98_options.py show --config work/options/project.json
```

## English usage summary

Each primary skill ships typed defaults and option documentation. `--config` supplies default option values and optional `context` file paths, while explicit CLI flags override configured defaults. `require_independent_review` defaults to `true` unless `skip_second_pass_and_review=true` is selected. Shared skills inherit matching settings via `pc98_options.py inherit`. Machine tool paths checked by `doctor.py` live separately in `config.local.json`.
