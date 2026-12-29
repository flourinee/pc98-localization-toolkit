# 16 位 CPU 离线探针

`x86_probe.py` 按显式计划和输入 SHA-256 装载隔离的 COM、DOS MZ 或 Windows NE 代码。仅执行可信的本地样本。开发环境使用 `requirements-dev.lock` 中的 Unicorn 2.1.4。普通安装若只做静态预检，可不安装 Unicorn。

```sh
python scripts/x86_probe.py --input sample.com --plan test.json --output preflight.json --check
python scripts/x86_probe.py --input sample.com --plan test.json --output trace.json
python scripts/compare_event_traces.py before.json trace.json
```

以下为合成 COM 样本 `b8 01 00 f4` 的最小计划。指令把 AX 设为 1，然后停止。每次执行都核对文件摘要，报告中包含计划和文件的摘要。可通过 `--config` 使用项目开关。`allow_runtime_checks=false` 时仅能执行 `--check`。

```json
{
  "format": "pc98-x86-probe-v1",
  "kind": "com",
  "source_sha256": "8444bbe422825c21d9ce10eab4338a1eca675b98ea3856597d67979fbbd21735",
  "registers": {"bx": 4},
  "watch": {"0x10103": "draw"},
  "expect": {"ax": 1},
  "max_steps": 100,
  "timeout_ms": 1000
}
```

## 地址与装载

事件统一记录触发指令的 `runtime_cs`、`runtime_ip` 和线性地址 `runtime_address`，包括 INT 指令本身。NE 的 CS 是选择子。默认比较忽略这三个字段，`--compare-addresses` 可启用核对。最多 254 个 NE 段，另预留完整的栈段与桩段。

- COM 使用实模式 `1000:0100` 入口。MZ 在 PSP 后的 `1010:0000` 装载，依据 MZ 头应用相对段重定位，恢复 CS:IP 和 SS:SP。PSP 仅含 INT 20h 退出桩。可以用 `entry: [段, 偏移]` 指定已确认的直达入口。
- NE 使用 16 位保护模式描述符。段 n 的基址为 n × 65536，选择子为 n × 8，`entry` 的第一项是 NE 段号。未声明初始 SS 时使用单独的合成栈。只接收通过重定位审计的普通段和非加性选择子、16 位偏移、16:16 指针。导入桩仅支持远调用的序号导入。以 `"imports":{"USER#37":[12,0]}` 表示该桩将 AX 设为 12，远返回时额外弹出 0 字节。缺少桩时拒绝装载。
- `registers` 和 `expect` 接收小写的 AX、BX、CX、DX、SI、DI、BP、SP 及无符号 16 位值。`memory` 把线性地址映射到十六进制字节串，只能初始化尚未被装载器占用的区域。`watch` 把线性执行地址映射到项目定义的检查点名称，记录执行该指令前的寄存器。
- `interrupts` 用十进制中断号字符串映射到 AX 返回值，如 `{"16":42}`。除 DOS 的 INT 20h 和 INT 21h AH=4Ch 退出之外，未声明的中断均停止探针并报告失败。

## 端口、模拟时钟与音量审计

只有 `ports` 声明的端口和对应位宽才允许访问。端口键为十进制或 `0x` 十六进制字符串。`bits` 为 8 或 16，`reads` 是按顺序消耗的无符号输入列表，也可以写成 `"clock"`，返回按输入位宽取模的模拟时钟。未声明输入或读取次数超出列表就停止。对索引式外设，数据端口的 `selector` 写地址端口的十进制数值。每次写入数据均关联最近一次选中的寄存器。

```json
{
  "clock": {"start": 100, "step": 5, "hz": 1000},
  "ports": {
    "0x88": {"bits": 8},
    "0x8a": {"bits": 8, "selector": 136},
    "128": {"bits": 8, "reads": [19]},
    "130": {"bits": 16, "reads": "clock"},
    "132": {"bits": 16}
  },
  "watch": {"0x10100": "volume", "0x10108": "after"},
  "volume_windows": [
    {"start": "volume", "end": "after", "channel": "four", "kind": "ssg", "software_envelope": false, "level": 11, "port": 138, "register": 8}
  ]
}
```

上面是可合并到探针计划的字段，适配合成 COM 样本 `b008 e688 b012 e68a e480 e582 e784 f4`。第 1 条指令处的时钟为 `start`，以后每条指令增加 `step` 个 tick，每秒 `hz` 个 tick。该模型用于重复实验，未模拟硬件周期与中断调度。端口事件的 `parameters` 保留端口、位宽、输入输出值与选中寄存器。

每个音量窗口使用两个已知的检查点名称。采集器只汇总从起点到终点之前的匹配寄存器写入，并按开始时刻排序。窗口未命中、嵌套或未闭合会报错。声部、逻辑音量与包络标记来自项目确认的驱动行为，避免把后续包络更新算作即时写入。导出的 `volume_events` 可直接作为 [音乐审计计划](../../rebuild-pc98-music/references/audio-contract.md) 中对应曲目的同名字段。`volume_issues` 非空时校验失败。记录原始轨迹及其哈希。使用该轨迹作为结束证据之前，需另外证明程序停止位置对应自然曲末或完整循环。

## 判定

只有明确到达 HLT 或 DOS 退出且所有寄存器断言均匹配时，执行报告才为成功。步数上限为 1,000,000，超时上限为 30 秒，最多记录 4096 个事件。未设置的通用寄存器、内存和未实现的硬件状态不代表原生环境。此工具只核验目标指令路径和显式桩服务，不能据此判断图形、声音、Windows 加载器、驱动、设备 I/O 或自然路线已通过实测。
