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

[合成差分向量](../tests/reflection_vectors.py)用独立构造的记录长度、字段和目标对照反射接口。严格反射 CTest 和隔离安装的差分测试都会运行该组向量。未执行游戏原生行为或汉化写回验证。
