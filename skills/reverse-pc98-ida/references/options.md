# reverse-pc98-ida 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / 项目阶段选择 |
| `connection` | `"existing-evidence"` | existing-evidence / mcp / cli / local-static | 优先复用与源哈希匹配的分析。实时分析可选上游 IDA-MCP 的 stdio（mcp）或 idamcp-hub 命令行（cli）。 | 工作流 → ida-mcp-reverse |
| `evidence_reuse` | `true` | boolean | 复用哈希匹配的分析，输入变更时重新定位。 | 工作流 → ida-mcp-reverse |
| `native_probes` | `false` | boolean | 是否安排原生组件取证；执行由调试技能与项目提供。 | 工作流 → debug-pc98-dosbox-x |
| `address_view` | `"all"` | all / file / runtime | 报告使用文件偏移、运行地址或二者；证据始终保留各地址空间。 | 工作流 → ida-mcp-reverse |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 上下文文件 (`context`)


`analysis_profile` 由调用方通过配置解析结果或共享交接读取，记录路径和文件指纹，供项目适配器使用。

- `analysis_profile`：项目分析范围、目标实例与源版本说明；不能替代实际 IDB 身份检查。

## 核心不变量

- 核对 IDA 实例、原文件哈希、IDB 与解包层身份一致。
- 保留文件偏移与运行期段偏地址映射及消费者证据。
