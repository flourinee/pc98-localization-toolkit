# 从逆向 OP 规格构建静态解释器

## 先查哪些指令

有一份还没写完的 OP 规格时，先把已解包的脚本放在同一目录。在仓库根目录运行下面的命令。

```sh
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py triage --spec work/op-spec.json --input-dir work/scripts --glob "**/*.BIN" --prefix-bytes 1 --samples 3 --output work/triage.json
```

每个文件从头按规则读取，只记录第一处读不下去的位置。比如 20 个文件在 FF 开头的字节停下，就先看这组样本。按文件名和十六进制偏移回查原件，补完规则再运行。怀疑有多字节前缀时把长度改为 2。每组的 count 是遇到该问题的文件数。

未知指令、已匹配指令的参数错误和文件读取失败会分开列出。报告放在脚本目录外。退出码 1 表示存在待查项，2 表示参数或规格等输入有误。全部读完只说明逐条解码时没遇到这些问题，跳转、指令语义、游戏执行还需另查。


涉及有限取值域、跨页调用、只读表查询或分支见证时，另见[多路径状态探索](state-exploration.md)。

`scripts/static_interpreter.py` 将结构化的逆向结果构建为可调用的
`EngineAdapter` 与离线解释器。输入是 `pc98-static-op-spec-v1` JSON；
输出包括生成的 `adapter.py`、可直接交给 `audit_ops.py` 的
`op-profile.json` 和记录输入／输出哈希的 `build.json`。

逆向阶段负责确认匹配优先级、操作数和语义，再填写规格；工具不会从 OP 名称、
自然语言笔记或反编译文本猜测语义。可以先用 `semantics: null` 标出尚未恢复
的行为，完成解码和缺口定位，但这类模型不能通过生成适配器的 OP 验收。

## 多文件入口

`decode`、`cfg` 和 `run` 可提供 `--plan`，其中 `pages` 从计划文件所在目录读取附加页面，`links` 将转移记录 ID 绑定到目标页。相同偏移在不同页面上代表不同指令。跨页 CFG 的入口和可达地址包含流名，返回边保守列出可能的调用者。用 `run` 核对实际栈行为。参见[主清单联合构建](../../build-pc98-release/references/production.md#从主清单联合构建多页)。

## 命令

命令在包含本技能的目录运行；仓库使用 `skills/build-pc98-text-toolchain/`
前缀，安装后使用实际技能目录。下面路径是项目输入／输出示例：

```sh
python scripts/static_interpreter.py build --spec work/op-spec.json --out-dir work/interpreter
python work/interpreter/adapter.py decode --input original/SCENE.BIN --output work/decoded.json
python work/interpreter/adapter.py cfg --input original/SCENE.BIN --entry 0 --output work/cfg.json
python work/interpreter/adapter.py run --input original/SCENE.BIN --state work/initial-state.json --max-steps 10000 --output work/events.json
```

也可直接用技能脚本执行 `decode/cfg/run` 并传入 `--spec`。生成入口核对公开规格版本和构建时的 `op_spec` 哈希，加载器按规格验证证据。规格或证据变更后重新构建。兼容版本的运行库可直接更新。生成目录可复用，暂存后替换同名派生文件，目录须与规格和证据分开。

四个子命令都可通过 `--config` 读取 `context.op_spec`，显式的 `--spec` 优先。
`allow_runtime_checks=false` 时仍可解码、构图和离线运行。

`--file-name` 设置消费者流在源根目录内的相对路径，默认取输入文件名。包含
子目录时必须使用同一相对名称，以便解码导出和 OP 审计复用相同记录 ID。
`--entry` 是流内字节偏移，接受十进制和 `0x` 表示法。
`--state` 是包含已声明变量的 JSON 对象；省略它使用规格中的初始值。

## 最小规格

下面的证据哈希需替换为实际文件 SHA-256；`location` 记录真实函数、地址空间、
反汇编范围或分析记录位置。路径相对规格文件。每条规则至少关联一项证据。
真实项目应同时绑定引擎／解包层版本和解释语义的分析记录，不用示例代替原生证据。

```json
{
  "format": "pc98-static-op-spec-v1",
  "adapter_id": "game-engine-v1",
  "encoding": "shift_jis",
  "evidence": [
    {
      "id": "dispatcher",
      "path": "engine-analysis.md",
      "sha256": "替换为实际 SHA-256",
      "location": "版本绑定的解释器与 handler 地址"
    }
  ],
  "state": {
    "elapsed": {"type": "int", "bits": 16, "signed": false, "initial": 0}
  },
  "rules": [
    {
      "name": "halt",
      "kind": "control",
      "match": {"hex": "00"},
      "operands": [],
      "semantics": {"effects": [], "flow": {"type": "halt"}},
      "evidence": ["dispatcher"]
    },
    {
      "name": "wait",
      "kind": "control",
      "match": {"hex": "f0"},
      "operands": [{"name": "frames", "type": "u8"}],
      "semantics": {
        "effects": [
          {"type": "set", "var": "elapsed",
           "value": {"op": "add", "args": [{"var": "elapsed"}, {"param": "frames"}]}},
          {"type": "emit", "kind": "wait", "name": "wait_frames",
           "parameters": {"frames": {"param": "frames"}}}
        ],
        "flow": {"type": "next"}
      },
      "evidence": ["dispatcher"]
    },
    {
      "name": "ascii",
      "kind": "text",
      "match": {"ranges": [[32, 126]]},
      "operands": [],
      "text": {"length": 1, "encoding": "ascii"},
      "semantics": {"effects": [], "flow": {"type": "next"}},
      "evidence": ["dispatcher"]
    }
  ]
}
```

字段名、操作名、重复 JSON 键和参数引用均严格校验。所有 hex 字段必须是无空格、
非空、偶数长度的十六进制字符串。

## 解码契约

`rules` 是原引擎优先级顺序，先匹配者消费整个记录，包括它的操作数。不会自动
改成最长匹配或按数值排序。`match` 选择精确 `hex` 前缀或首字节 `ranges`；
重叠匹配按顺序处理。已选规则缺参数、字符串截断、字形尾字节或编码非法会报错，
不会退回另一规则。完全不匹配的字节按单字节 `unknown` 显式保留，解码退出码为 1。
这是未解码区域的字节覆盖，不是确认了这些字节的原生指令边界。

`kind` 支持 `text/control/expression/literal`。`text` 才是可翻译文字；
资源名等字符串参数应保留在非文字规则中。`unknown` 是保留名称。

| 操作数 type | 格式 |
| --- | --- |
| `u8/i8` | 无符号／有符号单字节 |
| `u16le/i16le/u16be/i16be` | 明确符号与字节序的 16 位整数 |
| `u32le/i32le/u32be/i32be` | 明确符号与字节序的 32 位整数 |
| `bytes` | `length` 指定长度，结果以 hex 保留 |
| `string` | `length` 指定长度，严格按 `encoding` 解码 |
| `cstring` | 由 `terminator_hex` 结束的字节串，严格解码内容 |

`length` 是非负整数字节数或 `{"param":"先前的整数参数"}`。字符串的
`encoding` 可覆盖顶层编码。CP932 与 Shift-JIS 的终止符只从字符起点匹配。
例如终止符为 `5c` 时，`81 5c 5c` 的前两个字节组成一个字形，最后一个字节结束字符串。
其余编码按字节查找。带转义、压缩或状态相关的字符串读取器需要项目适配器。

文字有两种声明：

- 字形单元：`text: {"length":2,"encoding":"cp932","trail_ranges":[[64,126],[128,252]]}`。
  `length` 为 1–4 字节且包含匹配前缀。规则无其他操作数，尾字节范围可省略。
  结合首字节范围才能描述真正的双字节解析优先级。
- 带封装文字：先在 `operands` 中声明字符串，再设
  `text: {"operand":"message"}`。长度前缀作为先前的独立整数参数。

解码结果可交给现有 `export_stream_records.py`，生成主清单、CSV 和控制表。
同一流的记录 ID 按“文件名／规则名／出现序号”产生，控制身份不依赖文本字节长度。
将流覆盖结果汇入项目的完整提取清单。

### 合并裸文本和使用译文字库

在可连续消费的字形规则中显式添加同名 `text.run`。例如下列两个 `text` 对象分别供
双字节和单字节规则使用。两个规则都要用对应的 `match` 限定首字节，优先处理保留 OP。

```json
[
  {"length": 2, "encoding": "cp932", "trail_ranges": [[64,126],[128,252]], "run": "line"},
  {"length": 1, "encoding": "cp932", "run": "line"}
]
```

同组必须使用相同编码，采用无副作用的 `next`，组名不能与已有规则重名。未声明组名
时保留逐字记录。每页的连续同组文字生成如 `SCENE.BIN:line:0` 的稳定 ID。控制指令、
其他组、本页已知目标和其他页的入口会切断合并。单独解析页面时可用
`SpecAdapter(..., protected_offsets=[...])` 传入已确认的入口偏移。
计算型跳转无法静态推断全部入口，请保留逐字规则。

原文提取使用原编码，省略 `--font-map`。对汉化文件运行 `decode` 或对原件运行
`relocate` 时传入 `--font-map work/font-map.json`。独立审计还需在 OP 配置中绑定
`font_map` 的 `path` 和 `sha256`。码表可写成 `{"简":"f040"}`，每个槽位须为合法
Shift-JIS 双字节，且脚本的首尾字节规则和实际字库均须覆盖它。沿用字库审核的
`cjk` 策略，译文中的汉字都须入表。原件和无改动回写按原编码解析，译文只在可译
文字中优先读取码表。若未改原文仍使用已挪用的码位，最终审计会报告解码不一致。

## 状态、表达式与控制流

`state` 声明标量 `int/bool/str`。整数须给出 `bits:8|16|32|64` 和
`signed:true|false`。状态赋值按位宽回绕；传入的初始值必须处于范围内。
省略 `initial` 的变量为未知，报告用 `null` 和 `unknown_state` 明示，绝不默认零。

表达式使用整数、布尔、字符串常量，`{"param":"name"}`、`{"var":"name"}`，
或 `{"op":"add","args":[表达式,表达式]}`。支持：

- `add/sub/mul/div/mod/neg`，除法向零截断，余数与被除数同号；
- `bit_and/bit_or/bit_xor/bit_not/shl/shr`，右移保留整数符号，移位量 0–63；
- `eq/ne/lt/le/gt/ge/and/or/not`，逻辑运算短路，条件只接受整数／布尔值。

整数中间值上限 128 位，表达式嵌套上限 32 层；运算错误作为失败诊断。
未确认的状态值传播为未知。字符串不做算术或隐式类型转换。

`effects` 按顺序执行 `set` 状态赋值和 `emit` 语义事件。
`flow` 在效果之后执行：

| type | 附加字段与行为 |
| --- | --- |
| `next` | 下一条记录 |
| `halt` | 明确终止 |
| `jump` | `target` 跳转 |
| `branch` | `condition` 为真时去 `target`，否则顺序执行 |
| `call` | 保存下一条地址并进入 `target` |
| `return` | 弹出调用栈；空栈报错 |
| `unresolved` | 提供 `reason`，停止执行并报告未恢复语义 |

直接目标用操作数字段 `target: {"base":"file|instruction|next","addend":0}`
声明，流的 `target` 填该参数名。目标 = 对应基址 + 参数值 + addend。
单位是字节，`next` 指整条指令结束处。目标必须是已解码的记录起点，不能只
检查它在文件范围内。登记的非跳转地址参数也会参与引用验证。

流的 `target` 也可用表达式，结果解释为绝对流偏移。CFG 解析可由参数／常量
确定的目标；依赖变量的目标保留为未决边。执行时可用具体状态求值。
文字规则只能使用 `next`；有控制流的文本消费者应在项目模型中明确分离。

CFG 包含两条条件分支、调用及可能的返回边，是保守近似。不会凭一次执行删除
未走分支；有未决目标时，`unreached_offsets` 不能当作不可达证明。
执行器按当前状态走一条路径；不知道条件或目的地址时返回 `needs_input`。
循环受 `--max-steps` 限制，递归受 `--max-call-depth` 限制，耗尽限制均不算成功。
默认分别为 10000 和 128，最大分别为 1000000 和 4096。

## 输出和现有验收

- `decode`：逐字节原始记录、参数、文字和未知偏移；可导入文本工具链。
- `cfg`：节点、边、保守可达范围和未决／非法目标。
- `run`：兼容 `pc98-engine-event-trace-v1` 的事件、状态前后值、调用栈和停止原因。
  `ok/complete` 表示给定状态下的路径正常 halt。
- 各报告记录消费者流、规格、证据及实际传入的初始状态文件哈希。
  正常成功返回 0，未知／未完成分析返回 1，非法规格或输入返回 2。

生成的 `op-profile.json` 接入[现有 OP 静态验收](op-static-audit.md)；
构建清单、CFG 和执行轨迹不能代替该验收报告。生成适配器支持无编辑字节一致、
控制比较、直接目标身份和文本编码边界检查。长度前缀字符串可更新自身长度，
定长字符串必须保持长度，终止符不得出现在新内容中。

## 显式重定位与多路径执行

```sh
python scripts/static_interpreter.py relocate --spec work/op-spec.json --input original/SCENE.BIN --edits work/edits.json --output work/rebuilt
python scripts/static_interpreter.py explore --spec work/op-spec.json --input original/SCENE.BIN --plan work/routes.json --output work/routes-report.json
```

`edits.json` 包含原始数据的 `source_sha256` 和以记录 ID 为键的 `translations` 对象。
通过 `relocate` 输出 `stream.bin` 和 `relocation.json`，后者包含每个记录前后位置、
结构修正及审计结果。将 `relocation` 及各个文件的 `fixups` 合并入生成的 OP 配置以执行独立验收。
默认适配器继续拒绝未经证明的变长地址流。自动重定位仅支持声明目标的直接整数操作数，
按文件头、指令起点或指令末尾计算，保留原有字节序、有符号性及偏移修正。
同一 `next` 指令允许有带 `target` 的地址和一个 `text.operand`。编码只替换正文和
独占的长度字段，随后按新布局修正地址，其他操作数逐字节保留。记录意外拆并、间接
跳转、共享长度字段、未知语义及溢出均需项目适配。

`routes.json` 可用 `{"domains":{"choice":[true,false]},"max_paths":16,"max_steps":1000}`。
附加页用 `pages` 给出流名与相对计划的路径，`links` 按调用、跳转或分支记录 ID 选择目标流。
`layout` 可嵌入窗口配置，按事件名称映射控件语义。未观察到的路径仅列作待查。
转义文字、复杂私有操作数及原生副作用仍由项目适配器处理。
项目路径布局变化时检查相对引用，按需重新生成。

用调试模块的 `compare_event_traces.py` 比较事件轨迹，并关联对应环境的运行记录。
