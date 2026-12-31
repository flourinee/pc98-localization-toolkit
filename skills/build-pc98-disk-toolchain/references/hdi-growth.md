# HDI 动态分配与按需扩容

## 启用方式

allocation_policy=resize-chain 允许增减文件簇；capacity_policy=grow-hdi 在现有容量不足时扩大 HDI。两个选择分别控制文件分配和镜像容量，旧的 preserve-chain / fixed 默认行为保留。用户已选择自动分配并按需扩容时直接复用选择。

以下命令在技能目录执行；配置化调用可追加 `--config`：

```sh
python scripts/pc98_disk.py extract --image original.hdi --partition-index 0 --partition-end-mode cylinder-exclusive --out-dir work/disk
python scripts/pc98_disk.py pack --image original.hdi --partition-index 0 --partition-end-mode cylinder-exclusive --workspace work/disk --allocation-policy resize-chain --capacity-policy grow-hdi --max-image-bytes 536870912 --out-dir work/grown
python scripts/pc98_disk.py verify --image work/grown/rebuilt.hdi --partition-index 0 --partition-end-mode cylinder-exclusive
```

分区槽和结束模式必须匹配输入事实；示例的 cylinder-exclusive 不是所有游戏通用的约定。工作区须属于同一输入与卷选择。新增、删除和 mkdir 继续使用 changes.json 与 allow_structure_changes，不从宿主目录自动猜测。

在 build-pc98-disk-toolchain.json 的 options 中设置：

```json
{
  "allocation_policy": "resize-chain",
  "capacity_policy": "grow-hdi",
  "max_image_bytes": 536870912
}
```

发行总控保留 run_options.build_hdi_image=true，并传入这份磁盘模块配置。HDI 构建开关本身不替代容量策略；translation_options 与磁盘容量无关。

## 计算与保留

先统计整个计划：删除／缩短释放的簇、替换与新增文件、目录条目和子目录扩展。先释放显式删除和缩短的空间，再分配增长部分，避免文件处理顺序导致不必要的扩盘。

容量不足时按柱面对齐输出，受 max_image_bytes 限制；在原 FAT 类型上限内，将可用对齐空间纳入新簇。必要时扩大 FAT 表和固定根目录，更新 BPB 总扇区数、每份 FAT 长度、根目录条目数及 HDI 声明长度、柱面数、目标 IPL1 结束 CHS。

物理扇区、FAT 逻辑扇区、每簇扇区数和 FAT12/16 类型保持。旧数据区整体搬移至新数据起点，原簇号及链关系、文件、孤立／坏簇、未使用簇内容和元数据随原簇保留。新增可分配簇初始化为零。根目录只将新暴露的目录槽清零，保留原条目及 LFN。

卷内末尾不足一簇的数据及 BPB 卷之后的原尾部随布局搬移；HDI 容器的不透明 trailer 原样保留在新 payload 之后。其他分区和磁盘引导前缀保持原位置；所选 IPL1 项只改变结束 CHS。引导代码保持，只有报告列明的 BPB 字段改变。需要 32 位总扇区数而老引导跳转表明该字段已属于代码时拒绝，交项目适配器处理。

## 支持边界

- 支持线性 HDI 的无分区 FAT12/16，或位于磁盘末尾且边界到达 HDI 末端的 IPL1 卷。
- auto 仅在原结束 CHS 的有效解释唯一时支持扩容；否则明确指定有证据支持的结束模式。
- 不移动其他分区，不扩充中间卷，不修改未知分区表；显式 offset/size 的私有卷由项目适配器处理。
- 不自动把 FAT12 转为 FAT16，不改簇大小或转换 FAT32。触及原 FAT 类型可用簇号上限时，使用更大且已验证的模板按文件迁移。
- FDI、纯 split/join 和未知文件系统没有此扩容路径。固定扇区加载器、保护区及硬编码引导偏移仍须项目分析和修正。

失败不发布新输出；输入镜像不覆盖。输出仍是完整线性 HDI，不依赖宿主稀疏文件格式。

## 报告与验收

report.json 包含 capacity_policy、growth、原／新容量、FAT 表长度、根目录容量、BPB／分区字段位置及原区域的 source_offset、target_offset、bytes、sha256。搬移验证先证明原区域完整，再执行声明的文件修改。preservation_mode=declared-layout-relocations 表示按映射保留，不表示所有原文件偏移未变。

`growth.physical_addresses_changed` 表示扩容时至少一个非空保留区域的物理地址发生变化，`moved_regions` 列出这些区域。单独查看 `cluster_data_moved` 可判断原数据簇是否整体搬移。仅扩大容量时可能没有区域搬移，也可能仅卷尾搬移。未扩容时两个标记均为 false，列表为空。

`growth.relocations` 各项的 `source_lba`、`target_lba` 从磁盘数据起点按零基物理扇区计数，不含 HDI 头。字节偏移等于 LBA 乘以 `growth.physical_sector_bytes` 加上对应的 `source_in_sector` 或 `target_in_sector`。例如原簇 2 从 LBA 213 移到 215 时，簇号仍是 2，读取旧 LBA 的加载器需要单独核验。这些标记只描述扩容布局，文件增删、簇链调整和硬编码地址引用仍须按实际消费者验证。

工具重新解析容器与 FAT，比较目标文件集合、内容、目录、簇链及未声明写入区域。仓库 tests/test_hdi_growth.py 使用独立 PyFat 读取器只读验证完整文件，覆盖 FAT12/FAT16、三种 IPL1 结束模式、不同物理／逻辑扇区、每簇多扇区、16/32 位总扇区字段、根目录与子目录扩展、上限拒绝和确定性输出。开发测试依赖在 requirements-dev.txt，运行工具仍只需标准库。

证明特定游戏正常启动和运行，需要最终 `rebuilt.hdi` 在匹配的 NP2/DOSBox-X 与 DOS/Windows 客体中的引导、文件访问及正常路线证据，并记录镜像哈希。
