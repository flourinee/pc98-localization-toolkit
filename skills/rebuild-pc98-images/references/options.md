# rebuild-pc98-images 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["analyze", "export", "reinsert", "compare"]` | analyze / export / reinsert / compare | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `compression` | `"preserve"` | preserve / reencode | 未编辑条目保留原压缩字节；改图重压依项目适配器。 | 工作流 → game-compression-codecs |
| `previews` | `true` | boolean | 是否写出前后 RGBA 预览；所有比较维度始终报告。 | indexed_compare.py → --previews/--no-previews |
| `png_compress_level` | `6` | 0..9 | PNG 预览压缩等级，仅影响文件大小，不改像素。 | indexed_compare.py → PNG writer |

## 项目参数

- `context.adapter_profile`：项目原生图像格式、图层和重插配置；由项目适配器消费。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

- `indexed_compare.py` → compare

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 索引、调色板、透明色与可见像素分别报告。
- 几何不自动调整，不静默量化；原生解码验证不可跳过。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。
