# NE 模块运行选项

复用 [项目配置](../../pc98-runtime/USAGE.md) 中已选动作和运行开关。只有本次实际要用且会影响结果的未明确选择才集中澄清；平台、签名、对齐等技术事实从输入恢复并记录证据，不当作用户偏好反复询问。

| 配置键 | 默认 | 用途 |
|---|---|---|
| actions | inspect | inspect / extract-resources / export-strings / rebuild-strings / scan-native-strings / audit-relocations / audit-patch |
| allow_runtime_checks | true | 继承公共开关；本工具全部命令都只离线处理文件 |
| enable_project_vcs | false | 继承工程 Git／SVN 版本策略；启用后不创建旧文件备份 |
| max_file_bytes | 67108864 | 每个输入文件读取上限；audit-patch 包含原文件、修改文件和清单 |
| source_encoding | null | 导出字符串前按实际源确定，例如 cp932；null 不猜测 |
| target_encoding | null | null 沿用清单源编码；例如 cp936 仍需目标 Windows/字体/DBCS 消费者支持 |
| allocation_policy | in-place | in-place 使用已证明容量；append 显式选择追加资源 |
| scan_min_chars | 2 | scan-native-strings 候选最少 Unicode 字符数，范围 1..4096；被过滤项仍记录 |
| scan_max_candidates | 100000 | scan-native-strings 候选数上限，范围 1..1000000；受限时报告未处理范围并返回非零 |

本模块不新增全局运行开关。`context` 留空；源文件和清单使用自身 SHA-256 绑定，不能拿同名旧清单回插另一版本。

编码选项用于本次 STRINGTABLE 导出/重建，或 `scan-native-strings` 的候选视图。同一文件其他菜单、对话框、硬编码消息和游戏画布可有不同编码，由项目适配器逐条绑定消费者；不新增一个全 EXE 转码开关。扫描要求显式选择与 ASCII 兼容、单字节 NUL 终止的无状态编码。DOS／NE 共用资源的版本关系、字形码表和各显示路径属于项目规格，不由这里的默认值推断。

新增三个动作只写离线报告，`allow_runtime_checks=false` 时仍可使用。源/修改文件、补丁清单与输出路径仍由 CLI 显式提供，清单自身绑定输入哈希，不新增全局运行器配置。返回码和清单格式见 [代码补丁审计](ne-code-patch-audit.md)。旧四个命令和默认 `actions=["inspect"]` 保持不变。

旧配置可以省略新增扫描选项并沿用默认值。确认记录仍绑定选项目录版本；目录升级后旧记录可能失效，应依据已有用户选择生成匹配记录，不能假称旧指纹仍有效，也不重复询问已经明确的授权。

使用模板 [defaults.json](../config/defaults.json) 与参数表 [options.json](../config/options.json)。`show` 查看实际参数，确认记录沿用本次真实会话选择。脚本追加 `--config FILE --confirmation FILE`；`--show-options` 只预览，不生成业务输出。

NE 参数不决定翻译代理、复译或本地模型选择；这些继续继承翻译模块。正文忠实性和内容复核遵循 [翻译技能](../../translate-pc98-text/SKILL.md)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
