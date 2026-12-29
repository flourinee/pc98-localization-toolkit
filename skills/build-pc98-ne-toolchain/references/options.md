# build-pc98-ne-toolchain 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `allow_runtime_checks` | `true` | boolean | 沿用项目动态开关；本工具本身只做离线文件处理。 | 后续运行验证工作流 |
| `max_file_bytes` | `67108864` | 64..不限 | 读取每个输入文件的最大字节数；audit-patch 同时约束原文件、修改文件和清单。 | 全部命令 → --max-file-bytes |
| `source_encoding` | `null` | string \| null | 按实际源文和客体环境选择；null 不猜测。 | export-strings / scan-native-strings → --encoding |
| `target_encoding` | `null` | string \| null | null 沿用源编码；转换仍需实际字体和DBCS支持。 | rebuild-strings → --target-encoding |
| `allocation_policy` | `"in-place"` | in-place / append | 保留原资源槽，或经消费者/EOF分析后显式选择追加。 | rebuild-strings → --allocation |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `scan_min_chars` | `2` | 1..4096 | NUL 字串候选的最小 Unicode 字符数。报告保留过滤统计。 | scan-native-strings → --min-chars |
| `scan_max_candidates` | `100000` | 1..1000000 | 候选数量上限；达到上限时报告未处理范围并以非零状态结束。 | scan-native-strings → --max-candidates |

## 工具参数绑定

- `ne_extend.py` 使用 `--max-file-bytes` 限制原文件与扩展计划。

- `ne_tool.py:inspect`：`--max-file-bytes` ← `max_file_bytes`
- `ne_tool.py:extract-resources`：`--max-file-bytes` ← `max_file_bytes`
- `ne_tool.py:export-strings`：`--max-file-bytes` ← `max_file_bytes`, `--encoding` ← `source_encoding`
- `ne_tool.py:rebuild-strings`：`--max-file-bytes` ← `max_file_bytes`, `--target-encoding` ← `target_encoding`, `--allocation` ← `allocation_policy`
- `ne_tool.py:scan-native-strings`：`--max-file-bytes` ← `max_file_bytes`, `--encoding` ← `source_encoding`, `--min-chars` ← `scan_min_chars`, `--max-candidates` ← `scan_max_candidates`
- `ne_tool.py:audit-relocations`：`--max-file-bytes` ← `max_file_bytes`
- `ne_tool.py:audit-patch`：`--max-file-bytes` ← `max_file_bytes`

## 核心不变量

- 原可执行文件与补丁清单只读，禁止输出覆盖输入文件。
- Windows NE 资源、段和非驻留名称按各自地址与对齐规则解析。
- RT_STRING 重建保留原字节指纹、ID 集合与未修改区段。
