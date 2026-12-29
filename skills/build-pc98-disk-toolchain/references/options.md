# build-pc98-disk-toolchain 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `allow_runtime_checks` | `true` | boolean | 是否允许后续启动目标系统验证；本工具自身只做离线检查。 | 共享动态检查总开关 |
| `image_format` | `"auto"` | auto / hdi / fdi | auto 根据 hdi/fdi 扩展名选择 Anex86 线性头解析，仍校验几何和长度。 | 全部命令 → --image-format |
| `max_image_bytes` | `536870912` | 32..不限 | 最大输入及自动扩容后的镜像字节数；实现使用内存副本，可按实际内存调整。 | 全部命令 → --max-image-bytes |
| `partition_index` | `null` | 0..不限 | IPL1 表的原始槽号，从 0 开始。存在多个分区时显式选择。 | 文件级命令 → --partition-index |
| `partition_end_mode` | `"auto"` | auto / chs-inclusive / cylinder-inclusive / cylinder-exclusive | auto 只接受所有可能边界都容纳 BPB 的范围；歧义须依据项目证据明确。 | 文件级命令 → --partition-end-mode |
| `volume_offset` | `null` | 0..不限 | 显式卷起点，单位是磁盘 payload 内的字节；不包含镜像头。 | 文件级命令 → --volume-offset |
| `volume_size` | `null` | 1..不限 | 卷边界长度（字节），与 offset 配对。 | 文件级命令 → --volume-size |
| `filename_encoding` | `"cp932"` | string | DOS 短文件名编码，不用于转码文件内容。 | 文件级命令 → --filename-encoding |
| `export_layout` | `"tree"` | tree / ids | tree 保留短文件名目录树；ids 用稳定目录项 ID 避免宿主保留名。 | extract → --export-layout |
| `allocation_policy` | `"preserve-chain"` | preserve-chain / resize-chain | 默认不移动或扩充既有簇链；resize-chain 允许使用 FAT 空闲簇并在缩短时释放多余簇。 | pack → --allocation-policy |
| `capacity_policy` | `"fixed"` | fixed / grow-hdi | fixed 保持容量；grow-hdi 配合 resize-chain 按文件与目录需求扩大末尾 HDI FAT 卷及镜像，受 max_image_bytes 限制。 | pack → --capacity-policy |
| `allow_structure_changes` | `false` | boolean | 允许 changes.json 显式声明新增/删除文件和创建目录；缺失文件不自动当删除。 | pack → --allow-structure-changes |
| `no_edit` | `false` | boolean | 要求容器或文件回插结果与原镜像逐字节一致。 | join / pack → --no-edit |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 上下文文件 (`context`)

- `changes_plan`：源镜像哈希绑定的新增、删除与 mkdir 清单；编辑文件内容不需要该清单。

## 工具参数绑定

- `pc98_disk.py:inspect`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`
- `pc98_disk.py:split`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`
- `pc98_disk.py:join`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`, `--no-edit` ← `no_edit`
- `pc98_disk.py:list`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`, `--partition-index` ← `partition_index`, `--partition-end-mode` ← `partition_end_mode`, `--volume-offset` ← `volume_offset`, `--volume-size` ← `volume_size`, `--filename-encoding` ← `filename_encoding`
- `pc98_disk.py:extract`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`, `--partition-index` ← `partition_index`, `--partition-end-mode` ← `partition_end_mode`, `--volume-offset` ← `volume_offset`, `--volume-size` ← `volume_size`, `--filename-encoding` ← `filename_encoding`, `--export-layout` ← `export_layout`
- `pc98_disk.py:pack`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`, `--partition-index` ← `partition_index`, `--partition-end-mode` ← `partition_end_mode`, `--volume-offset` ← `volume_offset`, `--volume-size` ← `volume_size`, `--filename-encoding` ← `filename_encoding`, `--no-edit` ← `no_edit`, `--allocation-policy` ← `allocation_policy`, `--capacity-policy` ← `capacity_policy`, `--allow-structure-changes` ← `allow_structure_changes`；`--changes` ← `context.changes_plan`
- `pc98_disk.py:verify`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`, `--partition-index` ← `partition_index`, `--partition-end-mode` ← `partition_end_mode`, `--volume-offset` ← `volume_offset`, `--volume-size` ← `volume_size`, `--filename-encoding` ← `filename_encoding`
- `disk_saves.py`：`--image-format` ← `image_format`, `--max-image-bytes` ← `max_image_bytes`, `--partition-index` ← `partition_index`, `--partition-end-mode` ← `partition_end_mode`, `--volume-offset` ← `volume_offset`, `--volume-size` ← `volume_size`, `--filename-encoding` ← `filename_encoding`

## 核心不变量

- 基础镜像只读，禁止覆盖原镜像或直接写入导出工作区。
- fixed 保持头部、分区、BPB 和几何；grow-hdi 按报告调整末尾卷容量字段并保留原簇号。
- FAT 副本、目录与簇链保持一致；孤立或坏簇保留原分配并在报告中列出。
