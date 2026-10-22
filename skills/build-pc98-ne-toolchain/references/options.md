# NE 模块运行选项

复用 [项目配置](../../pc98-runtime/USAGE.md) 中已选动作和运行开关。只有本次实际要用且会影响结果的未明确选择才集中澄清；平台、签名、对齐等技术事实从输入恢复并记录证据，不当作用户偏好反复询问。

| 配置键 | 默认 | 用途 |
|---|---|---|
| actions | inspect | inspect / extract-resources / export-strings / rebuild-strings |
| allow_runtime_checks | true | 继承公共开关；本工具全部命令都只离线处理文件 |
| enable_project_vcs | false | 继承工程 Git／SVN 版本策略；启用后不创建旧文件备份 |
| max_file_bytes | 67108864 | 输入文件内存读取上限 |
| source_encoding | null | 导出字符串前按实际源确定，例如 cp932；null 不猜测 |
| target_encoding | null | null 沿用清单源编码；例如 cp936 仍需目标 Windows/字体/DBCS 消费者支持 |
| allocation_policy | in-place | in-place 使用已证明容量；append 显式选择追加资源 |

本模块不新增全局运行开关。`context` 留空；源文件和清单使用自身 SHA-256 绑定，不能拿同名旧清单回插另一版本。

编码选项只用于本次 `export-strings` / `rebuild-strings` 的 STRINGTABLE。同一文件其他菜单、对话框、硬编码消息和游戏画布可有不同编码，由项目适配器逐条绑定消费者；不新增一个全 EXE 转码开关。DOS／NE 共用资源的版本关系、字形码表和各显示路径属于项目规格，不由这里的默认值推断。

使用模板 [defaults.json](../config/defaults.json) 与参数表 [options.json](../config/options.json)。`show` 查看实际参数，确认记录沿用本次真实会话选择。脚本追加 `--config FILE --confirmation FILE`；`--show-options` 只预览，不生成业务输出。

NE 参数不决定翻译代理、复译或本地模型选择；这些继续继承翻译模块。正文忠实性和内容复核遵循 [翻译技能](../../translate-pc98-text/SKILL.md)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
