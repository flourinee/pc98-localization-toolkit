# 磁盘技能运行选项

使用 [defaults.json](../config/defaults.json) 建立项目配置，[options.json](../config/options.json) 定义类型、范围和命令绑定。首步先查看镜像头与分区事实，再确认本次相关值；已有会话选择直接复用。所有源码通过 Git 管理。

| 配置键 | 默认值 | 说明 |
|---|---|---|
| `actions` | `["inspect", "split", "join", "list", "extract", "pack", "verify"]` | 本次镜像操作范围；容器拆分不等于盘内文件提取。 |
| `allow_runtime_checks` | `true` | 是否允许后续启动目标系统验证；本工具自身只做离线检查。 |
| `image_format` | `"auto"` | auto 根据 hdi/fdi 扩展名选择 Anex86 线性头解析，仍校验几何和长度。 |
| `max_image_bytes` | `536870912` | 最大输入镜像字节数；实现使用内存副本，可按实际内存调整。 |
| `partition_index` | `null` | IPL1 表中从 0 开始的原始槽号；多个分区时必须明确选择。 |
| `partition_end_mode` | `"auto"` | auto 只接受所有可能边界都容纳 BPB 的范围；歧义须依据项目证据明确。 |
| `volume_offset` | `null` | 显式卷起点，单位是磁盘 payload 内的字节；不包含镜像头。 |
| `volume_size` | `null` | 显式卷边界字节数，必须与 offset 一起给出。 |
| `filename_encoding` | `"cp932"` | DOS 短文件名编码，不用于转码文件内容。 |
| `export_layout` | `"tree"` | tree 保留短文件名目录树；ids 用稳定目录项 ID 避免宿主保留名。 |
| `allocation_policy` | `"preserve-chain"` | 默认不移动或扩充既有簇链；resize-chain 允许使用 FAT 空闲簇并在缩短时释放多余簇。 |
| `allow_structure_changes` | `false` | 允许 changes.json 显式声明新增/删除文件和创建目录；缺失文件不自动当删除。 |
| `no_edit` | `false` | 要求容器或文件回插结果与原镜像逐字节一致。 |

context.changes_plan 指向源哈希绑定的 changes.json，路径相对本技能配置文件。项目运行索引只继承 allow_runtime_checks；build_hdi_image 属于发行模块的任务选择，不限制独立磁盘操作。

默认仅允许替换现有文件，并保留簇链。更大文件需要 resize-chain；新增、删除或 mkdir 需要 allow_structure_changes 和显式计划。FAT 空闲簇不能自动覆盖项目已知的隐藏/固定扇区数据；有此类用法时由项目适配器处理。

no_edit 用于首次无编辑往返。原始图像、头、分区表与工作区清单保持只读；工具不格式化新盘、不调整几何、不修改物理磁盘。图像较大时关注内存消耗，默认 512 MiB 是输入上限而非预计内存用量。

[命令与示例](commands.md) · [格式边界](formats.md) · [总运行配置](../../pc98-runtime/USAGE.md)
