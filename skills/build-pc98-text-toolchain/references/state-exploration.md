# 多路径状态探索

`static_interpreter.py explore` 枚举初态组合，对每条路径执行同一套已验证的 OP 语义，再按指令身份、执行前的变量快照和跨页返回栈合并重复状态。单路径 `run` 保持原有行为。

```sh
python scripts/static_interpreter.py explore --spec work/op-spec.json --input original/SCENE.BIN --plan work/plan.json --output work/routes.json
```

以下合成计划会走四条路径。未指定初值和取值域的布尔变量会尝试 false 和 true。其他未知值继续保留未知状态。可用 `pages` 将流名称映射到相对于计划文件的脚本路径，`links` 将调用或跳转记录的完整 ID 映射到目标流名。目的偏移继续由指令语义提供。

```json
{
  "domains": {"counter": [1, 2], "choice": [true, false]},
  "entry": 0,
  "max_paths": 4,
  "max_steps": 200
}
```

- `variable_access` 给出每条已执行指令实际读写过的变量名集合。路径的指令事件另有按真实访问顺序记录的 `reads`、`writes`。赋回相同值也计为写入，短路未求值的操作数不计入读取。
- `observed_graph.nodes` 的数组下标是节点编号，每项含代表路径、步数和访问次数。按指令事件的 `step` 找到该路径上的变量快照、`return_stack` 和节点号。合并时保留每条路径的事件和证据。相同子程序的两个不同返回地址不会被误并。边只登记实际观察到的相邻指令，`route` 指向首次见证路径。
- `observed_order` 按本次枚举里首次到达的最少执行步数排序，同步数按路径序号和记录 ID 排序。它不是任意两条记录之间的先后保证。某条记录的 `witnesses` 给出最短见证的初态、路径、步数和进入该指令前的分支约束数。取该路径 `constraints` 的前 `constraint_count` 项即可复核分支结果、条件表达式和求值时的状态。`taken: null` 表示未能决定方向。
- 缺少输入、非法目标、求值失败和达到指令上限均不通过该路径。所有路径的指令事件合计上限为 1,000,000。将未发现证据的记录列入 `unobserved`，不能据此删除记录或断定它无法执行。

## 有界表查询

OP 的表达式可以用只读常量表按索引取值，例如 `{"table":[2,5,11],"index":{"var":"rank"}}`。常量表长度 1 至 4096，元素必须同为整数、字符串或布尔值。索引复用已验证的表达式与嵌套深度限制。只允许从零开始的整数索引，负值、布尔索引及越界访问均报错。未知索引返回未知值。表内不能嵌套表达式，也不能读文件、访问原生内存或执行代码。

## 选择轨迹正文

`run` 和 `explore` 都接受 `--text-mode original|placeholder|address`。探索计划也可填写
`text_mode`，显式 CLI 优先。默认 `original` 保留原有结构，可用于后续的整屏排版与审读。
`placeholder` 将文本事件的正文替换成 `display_text: "<text>"`。`address` 的
`display_text` 为流名与十六进制字节偏移，如 `SCENE.BIN@0xC`。两种精简视图都保留
记录 ID、偏移、状态变化和分支结果，字符串参数、变量值及条件公式以占位符代替，省略
可复原文字的字形列表和单字节文本操作码。输出顶部有明确的 `text_mode` 标记。

```sh
python scripts/static_interpreter.py explore --spec work/op-spec.json --input original/SCENE.BIN --plan work/plan.json --text-mode address --output work/route-addresses.json
```

运行时和探索计划中的布局检查始终使用真实正文。精简视图只作为定位线索，不能交给
独立的屏幕检查或据此宣称已完成审读。需要布局细节时，用原规格、原输入、同一初态
重新生成 `original` 轨迹。路径、流名、指令名和记录 ID 仍可见。精简视图不用于匿名化。

## 单次探索复用

`explore` 在本次运行内对每个流各解析一次。两个不同的流即使字节相同，仍按各自的
流名解析，以保留不同的记录 ID。每个初态均独立执行，状态、返回栈、变量访问和
事件按初态隔离。进程中下一次调用会重新解析输入，修改规格、页面或链接无需手动清缓存。

合成例中设置 `{"domains":{"choice":[true,false],"counter":[0,1]}}` 可运行 4 组状态。
测试中的 256 组输入仍执行了全部 1,792 次指令访问，合并图不影响路径探索。
可用 `python -m unittest discover -s tests -p test_vm_reuse.py` 检查解码次数与旧版报告摘要。
