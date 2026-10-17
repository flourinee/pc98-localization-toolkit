# Win16 消费者、编码与运行环境

## 从入口到显示

通过当前版本的导入名称/序号与调用点区分 `LoadString`、`FindResource`/`LoadResource`/`LockResource`、USER 菜单/对话框、GDI `TextOut`/`ExtTextOut`/`DrawText`，或自有脚本/位图字体。Win16 导入通常没有 Win32 的 A/W 后缀；不能因为 PE 中存在同名 API 就照抄调用约定或 ordinal。

检查 FAR PASCAL 参数、16 位句柄、near/far/huge 指针、DS 自动数据段、可动内存锁定和 `UnlockResource` 生命周期。针对远指针，分别记录 selector 和 offset 的来源；修复 near 字符串地址不代表同时修复了所有 far 引用。

Win16 `LOGFONT` 的五个整数通常为 16 位：`lfCharSet` 位于偏移 13，`lfFaceName` 位于 18；Win32 对应偏移不同。先证明实际结构/函数，再修改字符集、字重或字体名。SHIFTJIS_CHARSET=128、GB2312_CHARSET=134 只是参数值，不保证该 Windows 客体有对应字体或 DBCS 支持。

对于 FON/FNT，保留 FONTDIR 与字体资源关联、版本、位图偏移和字符宽度表。FNT v2/v3 的表项与偏移宽度不同；当前 NE 工具只导出，未实现字体重建。使用 Windows GDI 的游戏不能仅替换模拟器 FONT.ROM 后宣称中文支持已完成。

## 编码与文本预算

- NE 不携带可直接信任的正文代码页。依据目标 Windows 语言、实际解码路径与文本证据选择 CP932、CP936 或自定义码表；避免使用宿主 ACP。
- DBCS 前导字节检查、字符游标推进、`strlen` 字节计数、截断和固定缓冲区需要一起核验。只改 CreateFont 的 charset 不会修复错误的单字节扫描。
- STRINGTABLE 的长度前缀、LoadString 输出缓冲区容量和窗口显示宽度是三个不同预算。工具通过 255 字节上限不等于界面可读。
- 保留菜单 `&` 快捷键、`\t` 加速键展示、格式参数、换行、控制和脚本分支语义。窗口资源翻译和脚本翻译分别绑定实际消费者。

## 原生环境

优先复用已有的 PC-98 Windows 3.x/95 客体环境和用户提供的安装介质。记录 Windows 语言、版本、WIN.INI 字体设置、程序与依赖 DLL 哈希。PC-98 DOSBox-X/NP2 的 DOS 支持不自动证明所需的 Windows 驱动、保护模式或图形环境可用。

64 位现代 Windows 通常不能直接运行 Win16；32 位宿主、兼容层或 WineVDM 的运行成功也不代替目标 PC-98 Windows 的验证。不得因文件名为 EXE 就用宿主 CreateProcess 试跑，也不自动下载/安装系统镜像或修改用户现有虚拟机。

只在本次允许的运行范围内验证加载、资源路径、字体选择、重绘、快捷键、长行、分支、保存/读取、退出与安装恢复。关闭动态检查时，离线格式/像素/编码校验照常执行，并分别列出未验证项目。
