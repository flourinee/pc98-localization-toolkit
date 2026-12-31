# rebuild-pc98-images 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `garbro_directory` | `null` | 目录 | 指定外部 DLL 时填写，默认使用安装器准备的目录。 | [garbro.py](garbro.md) |
| `extract_cg` | `false` | boolean | 本次是否提取 CG；关闭时不安排 CG 导出，已有图像仍可比较或按任务回插。 | 图像工作流 export 条件 / 项目 cg_extract、cg_verify 阶段 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / 项目阶段选择 |
| `compression` | `"preserve"` | preserve / reencode | 未编辑条目保留原压缩字节；改图重压依项目适配器。 | 工作流 → game-compression-codecs |
| `previews` | `true` | boolean | 是否写出前后 RGBA 预览；所有比较维度始终报告。 | indexed_compare.py → --previews/--no-previews |
| `png_compress_level` | `6` | 0..9 | PNG 预览压缩等级，仅影响文件大小，不改像素。 | indexed_compare.py → PNG writer |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `allow_empty_table` | `false` | boolean | 仅对已确认由其他分卷提供链接表的档案启用。 | alicesoft_tool.py → --allow-empty-table |

## 上下文文件 (`context`)


`adapter_profile` 由调用方通过配置解析结果或共享交接读取，记录路径和文件指纹，供项目适配器使用。

- `adapter_profile`：项目原生图像格式、图层和重插配置；由项目适配器消费。

## 工具参数绑定

- `garbro.py` 使用 `--garbro-dir` 读取 `garbro_directory`。
- `indexed_compare.py`：`--previews` ← `previews`, `--png-compress-level` ← `png_compress_level`

## 核心不变量

- 索引像素、调色板、透明色与可见 RGBA 独立比较并报告。
- 保持原始画幅几何与索引数据，不隐式缩放或重采样。
