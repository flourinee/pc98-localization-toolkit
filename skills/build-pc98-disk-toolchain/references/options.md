# 磁盘技能运行选项

使用 [defaults.json](../config/defaults.json) 建立项目配置，[options.json](../config/options.json) 定义类型、范围和命令绑定。首步先查看镜像头与分区事实，再确认本次相关值；已有会话选择直接复用。所有源码通过 Git 管理。

| 配置键 | 默认值 | 说明 |
|---|---|---|
| `actions` | `["inspect", "split", "join", "list", "extract", "pack", "verify"]` | 本次镜像操作范围；容器拆分不等于盘内文件提取。 |
| `allow_runtime_checks` | `true` | 是否允许后续启动目标系统验证；本工具自身只做离线检查。 |
| `enable_project_vcs` | `false` | 继承工程 Git／SVN 版本策略；启用时文件更新只留版本库历史，不生成旧文件备份。 |
| `image_format` | `"auto"` | auto 根据 hdi/fdi 扩展名选择 Anex86 线性头解析，仍校验几何和长度。 |
| `max_image_bytes` | `536870912` | 最大输入及扩容后镜像字节数，包含头和尾部；分配输出内存前核验。 |
| `partition_index` | `null` | IPL1 表中从 0 开始的原始槽号；多个分区时必须明确选择。 |
| `partition_end_mode` | `"auto"` | auto 只接受所有可能边界都容纳 BPB 的范围；歧义须依据项目证据明确。 |
| `volume_offset` | `null` | 显式卷起点，单位是磁盘 payload 内的字节；不包含镜像头。 |
| `volume_size` | `null` | 显式卷边界字节数，必须与 offset 一起给出。 |
| `filename_encoding` | `"cp932"` | DOS 短文件名编码，不用于转码文件内容。 |
| `export_layout` | `"tree"` | tree 保留短文件名目录树；ids 用稳定目录项 ID 避免宿主保留名。 |
| `allocation_policy` | `"preserve-chain"` | 默认不移动或扩充既有簇链；resize-chain 允许使用 FAT 空闲簇并在缩短时释放多余簇。 |
| `capacity_policy` | `"fixed"` | fixed 保持原容量；grow-hdi 配合 resize-chain，在空间不足时扩大末尾 HDI FAT 卷及镜像。 |
| `allow_structure_changes` | `false` | 允许 changes.json 显式声明新增/删除文件和创建目录；缺失文件不自动当删除。 |
| `no_edit` | `false` | 要求容器或文件回插结果与原镜像逐字节一致。 |

context.changes_plan 指向源哈希绑定的 changes.json，路径相对本技能配置文件。项目运行索引继承 allow_runtime_checks 和 enable_project_vcs；build_hdi_image 属于发行模块的任务选择，不限制独立磁盘操作。

默认仅允许替换现有文件，并保留簇链。更大文件需要 resize-chain；总容量不足时另选 grow-hdi。新增、删除或 mkdir 需要 allow_structure_changes 和显式计划。容量计算包括簇回收、文件增长、目录簇和根目录槽。FAT 空闲簇不能自动覆盖项目已知的隐藏/固定扇区数据；有此类用法时由项目适配器处理。

no_edit 用于首次无编辑往返，即使选择 grow-hdi 也不能改变任何字节。原始镜像与工作区清单始终只读。fixed 保持几何；grow-hdi 只在新输出上调整容量字段和声明的布局。工具不格式化新盘或修改物理磁盘。默认 512 MiB 是镜像上限，实际内存占用包含数份副本。

[命令与示例](commands.md) · [动态扩容](hdi-growth.md) · [格式边界](formats.md) · [总运行配置](../../pc98-runtime/USAGE.md)

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
