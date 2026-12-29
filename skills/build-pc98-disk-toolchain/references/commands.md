# HDI/FDI 工具用法

在技能目录运行以下命令，或在仓库根目录给 scripts 前加 skills/build-pc98-disk-toolchain/。Python 3.11+ 标准库即可运行；调用技能时可追加 `--config` 提供默认参数。

## 容器及文件发现

```sh
python scripts/pc98_disk.py inspect --image original.hdi
python scripts/pc98_disk.py list --image original.hdi --partition-index 0 --partition-end-mode cylinder-inclusive
python scripts/pc98_disk.py list --image original.fdi
```

inspect 返回原始几何、完整镜像哈希和 IPL1 原始表槽；不声称已校验文件系统。文件层命令验证 FAT 和目录。结束边界示例中的 cylinder-inclusive 只是明确选择的示例，须与本项目事实相符。多分区不选第一项猜测；表槽是原表的 0 基下标，不是过滤空项后的序号。

对于有证据但未由工具识别的分区表，可一起传 --volume-offset 与 --volume-size。两者以**磁盘 payload** 的字节计，不含镜像头；不能同时选 partition-index。FAT BPB 仍须有效，其声明长度必须在这个边界内。未知／私有文件系统不因此自动变成 FAT。

## 文件提取、编辑、重打包

```sh
python scripts/pc98_disk.py extract --image original.fdi --out-dir work/disk
python scripts/pc98_disk.py pack --image original.fdi --workspace work/disk --out-dir work/roundtrip --no-edit
```

工作区包含不可修改的 manifest.json、files/ 下的可编辑文件，以及初始为空的 changes.json。清单保存镜像、卷、编码、目录项、原始簇链、属性、文件长度和哈希。tree 使用短文件名目录树；ids 使用 files/entry-偏移.bin，原 DOS 路径在清单中保留。两种布局都不会修改文件内容的编码。

编辑 files/ 内的文件后：

```sh
python scripts/pc98_disk.py pack --image original.fdi --workspace work/disk --out-dir work/rebuilt
python scripts/pc98_disk.py verify --image work/rebuilt/rebuilt.fdi
```

默认 preserve-chain 允许大小落在现有分配容量内的替换；缩短文件不自动释放原簇。需要跨簇增长时，在确认原生加载器不依赖固定扇区之后选择：

```sh
python scripts/pc98_disk.py pack --image original.fdi --workspace work/disk --out-dir work/grown --allocation-policy resize-chain
```

resize-chain 保留已有簇前缀，按低簇号确定性分配空闲簇；缩短时释放不再需要的簇但保留其原数据。新分配的簇清零后写入内容。既有文件的名字、属性、时间戳和长文件名记录保持；大小及必要的簇号会更新。固定 FAT12/16 根目录满时拒绝添加，不改变 BPB 或根目录布局。子目录满时可为显式新增操作扩充簇链。

上述回插默认 capacity_policy=fixed。HDI 需要按文件与目录需求自动扩容时，加 `--capacity-policy grow-hdi` 并保留 `--allocation-policy resize-chain`；空间不足时更新末尾卷和容器容量，根目录容量也纳入规划。配置、边界和验收见[动态扩容](hdi-growth.md)。

## 新增、删除与目录创建

修改提取时生成的 changes.json，例如：

```json
{
  "format": "pc98-fat-changes-v1",
  "source_sha256": "保留生成时写入的真实镜像哈希",
  "mkdir": ["GAME", "GAME/UI"],
  "add": [{"path": "GAME/UI/NEW.TXT", "source": "additions/NEW.TXT"}],
  "delete": ["OLD.TXT"]
}
```

source 是相对 changes.json 所在目录的路径，不能用绝对路径、上级跳转或链接越过该目录；path/delete/mkdir 是卷内短文件名路径。新名字必须符合编码后的 8.3 字节限制。长文件名新建、目录删除和目录改名不在当前实现范围。

```sh
python scripts/pc98_disk.py pack --image original.fdi --workspace work/disk --changes work/disk/changes.json --allow-structure-changes --out-dir work/changed
```

配置执行时把同一计划登记到 context.changes_plan，并将 allow_structure_changes 设为 true。新增项使用确定性的 1980-01-01 00:00:00 DOS 修改日期，保留现有项原时间戳。删除必须显式列出；普通文件丢失、未列出的新增文件、重复目标或错误源哈希都拒绝。有效 LFN 元数据随被删除的短名一起标记删除；未改 LFN 原样保留。

重建输出为 `rebuilt.hdi` 或 `rebuilt.fdi` 及 `report.json`；输出目录不能覆盖原镜像或落入工作区的 `files/` 内。过程不修改物理磁盘，临时写出目录完成后自动清理。

## 纯容器往返

```sh
python scripts/pc98_disk.py split --image original.hdi --out-dir work/raw
python scripts/pc98_disk.py join --image original.hdi --workspace work/raw --out-dir work/raw-check --no-edit
```

split 保存 header.bin、disk.bin、trailer.bin 及身份清单。join 需要原镜像核对来源，只允许 payload 在固定长度内改变；头、尾与几何必须保持。编辑过 payload 的 join 只证明容器边界，文件系统检查另行运行。它不是可以随意修改头部、扩盘或转换镜像格式的命令。

## HDI 发行选项

项目索引中设置 `run_options.build_hdi_image=true`，或在发行技能配置中设置同名选项。总控使用目标 **HDI 模板**提取工作区，将构建文件按项目映射替换或通过 changes.json 新增，再调用 pack 和 verify。来自 FDI 的文件可以作为 add 的输入；清单身份仍属于目标 HDI 模板，不能直接拿 FDI 的清单回插另一张 HDI。

未提供模板或目标卷时先明确输入，不自动格式化磁盘或分发 DOS 系统文件。扩容须选择 grow-hdi 模式并复用已确认的容量上限；HDI 开关默认 false，关闭时不额外构建 HDI。allow_runtime_checks 决定是否对最终镜像启动模拟器，静态 FAT／文件读回检查始终执行。

## 只读提取存档及按剧本映射迁移

`disk_saves.py` 支持上文的 HDI、FDI、卷选择、`--image-format`、`--max-image-bytes`、`--filename-encoding` 和 `--config`。先退出模拟器，选出实际 DOS 短文件名。用重复的 `--save` 只读提取明确指定的档位。

```sh
python scripts/disk_saves.py --image game.hdi --save GAME/SLOT1.SAV --save GAME/SLOT2.SAV --out-dir work/extracted
python scripts/disk_saves.py --image game.hdi --plan work/disk-plan.json --out-dir work/migrated
```

提取后查看 `disk-saves.json` 的 `image_sha256`、卷位置、原路径、文件摘要及导出文件名。工具用 FAT 目录项 ID 构成宿主文件名。迁移时使用同一镜像和卷，传入带有以下字段的计划。示例的槽位长度、文件头和地址偏移只适用于假设的存档，须根据实际读取存档的代码确定。

```json
{
  "image_sha256": "<原镜像 SHA-256>",
  "saves": ["GAME/SLOT1.SAV", "GAME/SLOT2.SAV"],
  "relocation": "build/relocation.json",
  "map_sha256": "<重定位报告 SHA-256>",
  "profile": {
    "header": "41",
    "size": 8,
    "fields": [{"pointer": {"offset": 2, "width": 2}}],
    "source_sha256": "<旧剧本 SHA-256>",
    "output_sha256": "<新剧本 SHA-256>"
  }
}
```

`relocation` 使用相对计划目录的文件路径。报告须为通过审计的 `pc98-relocation-v1`，摘要使用小写十六进制。迁移复用共享运行库的 `convert_save`，按已确认的字段和脚本记录边界处理。输入镜像应已含目标剧本和待转换的旧存档，或由后续构建步骤安装匹配的新剧本。工具不替换剧本，运行前应核对实际消费的剧本哈希。

多页存档与发行工具使用同一套字段。移除单页的 `relocation`、`map_sha256` 和 profile 中的两个剧本摘要，改用顶层 `pages`。每个键是十进制页号，每项提供 `file`、`relocation`、`map_sha256`、`source_sha256`、`output_sha256`。其中 `file` 必须匹配重定位报告中的流名。所有报告路径都相对计划目录，跨页引用的目标版本必须相符。镜像摘要、DOS 存档路径与卷选择仍按上文填写。

例如栈深存于偏移 1、每帧由一字节页号和两字节地址组成，可在 `profile.fields` 中填写下列字段。确认空地址是 `FFFF` 后才设置示例的哨兵。固定页可将 `page_pointer` 换成 `"page": 1`。默认按 `stride` 查找下一页号，可用 `page_stride` 单独指定。地址会依据所选页的独立映射迁移。

```json
{"pointer":{"offset":3,"width":2}, "page_pointer":{"offset":2,"width":1},
 "count_offset":1, "max_count":3, "stride":3, "sentinels":[65535]}
```

对尾部带校验的存档，在 `profile.checksum` 中选择 `sum8`、`sum16le`、`sum16be` 或 `crc32le`。工具会先核验原档，再对更新后的全部数据字节重算，校验值本身不参与计算。不要同时声明旧选项 `crc32_tail`。

输出目录必须全新。工具只写入所选存档的现有数据范围，保留文件长度、FAT 簇链、最后一簇的未用字节和其他文件。生成的 `migrated.hdi` 或 `migrated.fdi` 会重新读取并核验完整容器及各存档字节，任一档位失败则整批不发布。成功后 `saves/` 内保存转换后的文件，输出清单记录转换前后哈希。最终还应在正确版本中逐档读档复核。
