# 用 GARbro 读封包和图片

遇到工具链暂时不认识的单文件封包，先列目录，再挑几项导出。手里已有 ALD 时，也可以用两套读取器核对同一份文件。

## 安装器自动准备 DLL

Windows 安装含图像技能的工具集时，默认启用 `--garbro auto`。请先准备 MSBuild 和 .NET Framework 4.7 至 4.8.1 目标包。这个分支还会用 pip 将锁定版本的 pythonnet 和依赖安装在技能私有目录里，不改当前 Python 环境。

安装器优先使用 `components/garbro` 中固定的 Git 提交。未初始化子模块时从 GitHub 取回相同源码，按需从 NuGet 取依赖，核对哈希后才在临时目录编译。源码和子模块均保持原样。再次安装时，若构建配置和已安装文件一致，直接复用。

安装结果的 `garbro.status` 中，`built` 表示编译并自检通过，`reused` 表示已复用，`unavailable` 会附上失败原因。需要 GARbro 必须可用时选 `--garbro required`。选 `--garbro off` 可完全跳过联网和构建，更新时也会移除托管 DLL。预览 `--dry-run` 不下载、不编译。

本次编译 GameRes、Net20、ArcFormats 和 ArcLegacy，以 GameRes 的 NAudio 1.10.0 统一版本。固定提交缺少 Legacy 工程列出的 Nanami/ArcBMM.cs，构建时只在临时工程里去掉这项。没有编译 GUI 或 Experimental 插件。

## 需要手动指定时

命令行 `--garbro-dir` 优先于配置 `garbro_directory`，两者均未提供时使用安装目录中的 `rebuild-pc98-images/garbro`。直接运行仓库源码时，使用 `--garbro-dir` 指向已构建的 DLL 目录或[上游便携版](https://github.com/morkt/GARbro/releases/tag/v1.5.44)的解压目录。只加载可信插件。独立进程用于隔离文件，不是安全沙箱。

## 读取

下面以默认安装位置为例。若设置了 CODEX_HOME 或使用了 --target，请替换路径。每次选择一个新输出目录。

```powershell
$skills = Join-Path $HOME '.codex/skills'
$tool = Join-Path $skills 'rebuild-pc98-images/scripts/garbro.py'
python $tool list game/GA.ALD --out-dir work/list
python $tool extract game/GA.ALD --index 0 --index 3 --out-dir work/files
python $tool extract game/GA.ALD --index 0 --png --out-dir work/preview
python $tool image work/files/000000.bin --out-dir work/image
python $tool verify-ald game/GA.ALD --disk 1 --out-dir work/check
```

- 打开 list 的 `manifest.json`，查看 entries 里的 index、name、type、offset 和 size。编号从 0 开始，遵循 GARbro 返回顺序。名称仅供查看，重名和路径名都不会拿来创建文件。
- extract 可重复传 `--index`，也可明确选 `--all`。输出如 `000003.bin`。它是插件打开条目后返回的内容，可能已解压。保留原封包及清单便于复核。
- `--png` 调用插件解码选中的图片，单独的图片文件用 image。混合封包里先挑图片编号。任一项失败都不会发布本批结果。PNG 用于查看，原始调色板、透明度和编码仍需按游戏格式核查。RGB565 转 8 位通道时，取整方式可能导致个别通道相差 1 级。
- verify-ald 按物理顺序比较名称、偏移、长度与每项内容的 SHA-256。逻辑编号仅由[现有 ALD 解析器](alicesoft-formats.md)依据盘号计算，两个读取器没有互验逻辑编号。它也不检查剧本指令、翻译覆盖或运行效果。
- 可将 `garbro_directory` 写入本技能配置的 options，再传 `--config`。配置中的相对路径从配置文件所在目录算起，命令行指定的目录优先。

## 限制与排查

工具把 Python 读取程序、所选目录根部的 DLL 和输入文件复制到临时目录。预留相应磁盘空间。读取结束会清理临时文件，并在输出清单中记录原件、桥接源码、DLL 和导出文件的哈希。原件发生变化时不会发布结果。

默认读取超时 180 秒，核对或导出的累计字节上限为 512 MiB，可通过 `--timeout` 和 `--max-bytes` 调整。每包最多 100,000 项，每图最多 16,777,216 像素。这些限制不约束插件内部的内存消耗。

当前只处理独立输入，不加载额外的 GameData、Formats.dat、关联分卷或交互式配置。缺少插件、需要外部资源、格式不匹配时先确认原件版本和格式。命令不会启动 GARbro GUI，也不提供封包写回。修改已支持的 AliceSoft 资源仍用 `alicesoft_tool.py`。

## 本地自检

```powershell
python scripts/check_garbro.py --skills-dir $skills
```

自检在临时目录生成含重名条目、目录形文件名和透明 QNT 的小封包，检查列表、按编号导出、图像像素、ALD 对照和超限时整批停止。在仓库根目录执行，`$skills` 指向待测安装目录。常规测试无需安装 GARbro。

上游 [GameRes 读取接口](https://github.com/morkt/GARbro/blob/b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0/GameRes/ArcFile.cs) 和 [MIT 许可](https://github.com/morkt/GARbro/blob/b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0/LICENSE) 可在原仓库查阅。
