# C++26 反射引擎边界

仅 main 的严格反射构建提供以下只读接口。用 `-DPC98_REQUIRE_REFLECTION=ON` 配置并确认安装清单中 `reflection` 为真。调用方明确选择输入格式，无文件扫描、自动猜测、文本写回或模拟执行。所有字节偏移均相对传入缓冲区。

```python
import os
os.environ["PC98_BACKEND"] = "native"
from pc98_toolkit import native

skills = native.PACKAGE.parents[1]
catalog = native.resolve("engine_catalog", skills)
parse = native.resolve("engine_boundaries", skills)
print(catalog())
print(parse("adviz3", b"\x58A\x00\xff"))
```

上例返回一段 3 字节的 text 记录与一段 1 字节的 end 记录。编译器通过 `std::meta::nonstatic_data_members_of` 从 Profile 和 Boundary 提取字段名和值。每段都有 `offset`、`length`、`kind`、`opcode` 和 `target`。后两项可为 None。校验失败抛出 ValueError，位置为读取游标。单次调用最多返回 262144 项。普通 C++26 回退构建不提供这两项能力。

| ID | 可接受的输入和验证范围 | 证据 |
|---|---|---|
| adviz3 | GEO SLAVE 的 ADVIZ 3 脚本。按参数个数读取表达式、文本、分支和列表，遇到需要运行时求值的列表终点拒绝继续。target 只报告分支原值 | CS:22B9、2415 和 2314 分派表 |
| adv98v | DoBrain 的 ADV98V MES。区分假名字节、双字节候选、四组特殊控制、21h 字面块、引号、选择器及表达式边界。未知单字节标为 unknown。sjis_pair 仅表示结构合法，字形与码页仍需确认 | adv98v-mes-text-v2 |
| cinema | CINEMA 的 ST 脚本。16 字节头、8 个字符串、跳过区、角色、两类表、命令 0–4。拒绝未知命令或末尾多余数据 | sub_11D51 |
| nsg | Night Slave 的 CMF 对白槽。传完整 CMF 和 `offset`，核验 003A/004F、绝对文本地址、0003 跳转和双零结尾。仅返回指定槽，不判断可达性或文本编码 | NSG 事件分派及 CMF 消费者 |
| adl98 | ZR 的已解码 EDT 主脚本。校验大端代码基址、相对入口和目标范围。代码区作为整体保留，入口是否落在指令边界仍需验证 | sub_15791、sub_14BDB |
| yj | 妖兽战记 TXB。区分 actor、mode、保留位和小端长度，核验 512 字节上限和终止符。opcode 返回 mode，结束记录为 FF | 读取器 0x1D421 |
| pssr | PSSR 的 SEL 图像。检查列式 RLE 和跨平面引用，只返回头及 1、3 或 4 个平面边界 | POSINT.COM 的 SEL 读取路径 |
| ayayo1 | 初代的行长式 BASIC。检查行号递增、行长、行尾零及 1A 后的零填充。opcode 字段为行号 | BASIC 行目录与 OBJ 文件偏移 0307 的 KAN 路径 |
| ayayo2 | 二代 MES。检查下一条绝对偏移、姓名、菜单、分支与末尾记录。target 是下一条偏移 | AYA2 解包模块 0BE5 |
| ayayo3 | 三代 MES。另检验动画表内的绝对引用，允许复用前一指令的动画数据 | AYA3 解包模块 2304 |
| ayayo4 | A4E 块和指令。检查块大小、定长及变长操作数、字符串分隔、选项数和目标边界。块的 target 指向块尾，跳转的 target 指向目标指令 | A4.EXE 文件偏移 09DF、1D60、2183、2B26 |
| ayayo5 | TDH。检查头长、符号表、前序树、消息位索引、11 位解码字节数及填充 | VSPK.EXE 文件偏移 3DCD、5790、57EE |
| cinema-list | STORY、SCENARIO 的零终止字符串列表与独立 1A 文件尾 | parse_string_list |
| cinema-htext | 依次拼接 HTEXT.TBL 和 HTEXT.DAT，校验树、位索引与变宽符号边界 | HTextArchive |
| nsg-init | 完整 CMF。解析头指针及初始化指令，结束后保留 non_init 区间 | 初始化 VM 00–25 |
| nsg-roots | 完整 CMF 加指定表的 offset。按含自身的字数校验根表并报告各事件偏移 | 初始化指令 1C |
| nsg-event | 完整 CMF 加已确认指令的 offset。只读一条，返回分支或派生事件目标。不会把跳过的内嵌数据顺序当作指令 | 事件 VM 00–7E，含 5B 及 69 |
| nsg-mdr | MDR 顺序脚本，文件名用 ASCII，文本的双零终止字按操作数起点对齐 | NSG 的 MDR 读取器 |
| pssr-msd | MSD 连续字节区段、0D 行尾、F0–F5 控制。先确定双字节边界再读下一条控制 | POS.EXE 文本读取器 |
| pssr-staff | 原版 STAFF.TXT 的 143 个 CRLF 间隔、53 个非空行和最终 1A | POSE 片尾时序 |
| yj-sc | AnmScenario V1.0 的 64 字节头、AA 记录、资源键及 FF 补齐的文字区 | 30AD5、30EAC、31CAA、31D05 |
| yj-ins | EasyInstall V1.0 的记录标记、长度与 24、29、2F 文字区 | 13547、1389D、15C7E |
| adl98-op | 已解码 EDT 主脚本，分离入口、定长及变长指令、文本控制流和 unknown，解析跳转和调用的入口目标 | 15891–159C4 |

### 返回值与实档核验

共 23 个格式入口。同一引擎的不同文件或读取路径可以有多个入口。除三个 CMF 局部入口 `nsg`、`nsg-roots`、`nsg-event` 外都从零开始。TDH 与 HTEXT 中 `message_index` 行的 `offset` 和 `length` 对应索引表本身的字节位置，`target` 是相对于 `bitstream` 起点的**位偏移**。解析器逐符号验证字节数，不在结果中返回原文。其他返回地址仍按各格式的字节定义。

本地对照在严格反射构建中执行。七个五作脚本文件包括一个仅有程序结构的启动文件。其余六个脚本分别比较原件、等宽修改、增长和缩短后的记录边界，TDH 核对 1,790 条位地址。对照还覆盖 58 份 ADVIZ3、138 份 ST、CINEMA 的两份字符串表与 HTEXT、23 份 MDR、18 份 CMF 的初始化和根表、37,313 条已解析的 CMF 事件指令、39 份 MSD、STAFF、69 份 TXB、40 份 SC、2 份 INS 和 47 份已解码 EDT 主脚本。

CMF 有 14 个未能确认为代码的根入口。28 份 EDT 的孤立尾字节 FF 保留为 unknown。82 份 ADV98V MES 和 473 份 SEL 做了结构复核，MES 中的 3,481 条 unknown 仍需另外确认。以上结果不证明脚本可达性、完整语义、显示效果或所有其他版本均兼容。

## 版本依据

下列 SHA-256 绑定工程中的解析器或逆向笔记。它们用于标识本次查阅的证据版本。游戏资源、译文、二进制及 IDA 数据库均未纳入仓库。调用方仍需核对具体项目版本和样本身份。

| ID | 相对证据路径 | SHA-256 |
|---|---|---|
| adviz3 | GEOS/tools/geos_script.py | d24bc3c6110a40f25b22a99a384a2c3e557fb05c7f7e2ee3f95017dff6d278fe |
| adv98v | dobrain/tools/adv98_mes_tool.py | 19e602c3932ee3a266eb4b67aed1dcc592945028fb38f081b58c757b28cc3146 |
| cinema | CINEMA/tools/cinema_dat_tool.py | 6f66185de5b3019bd60f4f6110138e54688e944a42a5a8ba998d56443279d6f8 |
| nsg | NS/README.cmf.md | 0a8e776219f0bd643ceea4ecf9373b5e482e2568669909cecf46ae2c105fc6a0 |
| adl98 | ZR/EDT_FORMAT.md | 14e4801cf6c63b4d879a2e050b90a153b297c703e87a95e3e040c8f89ac5397b |
| yj | GAME_YJ/localization/ENGINE_SPEC.md | c80fea4a2c55ebbb8641f2b6495af52dbc571f9a46f3a88de7073686a13df84f |
| pssr | PSSR/tools/sel_tool.py | c29a8c6c6fa1c6e7c6957a83d3669937ca91d798647ac078db52aa77b73cc92b |
| ayayo1–5 | HARD/tools/ayayo_text.py | 948903eb60f5d832ce957f2c34514b6e3628d96f021fab6129a1c559bad1b496 |
| nsg-init、nsg-roots、nsg-event | NS/tools/ns_cmf_script.py | e874d91860074809c1276ecf440677acf16969d1dcf71a1c6f2c92f534a96e4f |
| nsg-mdr | NS/tools/ns_mdr_text.py | 28bc95349448c3128c2165133f33d2189a83375cc7f64c33c021699808af1759 |
| pssr-msd、pssr-staff | PSSR/tools/pssr_tool.py | aaa111bce8c8b3d6227c5b743b9cc4520cde398fe007f66055f3980a524e23b6 |
| yj-sc、yj-ins | GAME_YJ/localization/yj_formats.py | a5961ab6cd632228cd8dde16fb3aedcdee15f7d302ac90c2435fb8bc11398fba |
| adl98-op | ZR/ADV98/edt.py | ea3b12234112d59eacdeb1ca14568772c90d0ddab49fb0d077aaaf2e0ce907df |

[合成差分向量](../tests/reflection_vectors.py)用独立构造的记录长度、字段和目标对照反射接口。严格反射 CTest 和隔离安装的差分测试都会运行该组向量。游戏原生组件验证与汉化写回由项目适配器另外执行。
