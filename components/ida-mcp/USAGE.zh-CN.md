# IDA-MCP 简明调用说明

## 连接

- IDA 可执行文件及其 IDAPython 解释器从本项目配置取得；启动工作目录使用对应 IDA 安装目录，以兼容相对 Python DLL 路径。
- 在 IDA 中打开目标程序，等待自动分析和 MCP 插件启动。
- Codex 的 `ida` 服务地址：[http://127.0.0.1:11338/mcp](http://127.0.0.1:11338/mcp)。旧地址 `13337` 属于另一套插件。
- 修改连接配置后，重新连接 MCP；若仍显示旧工具，重启 Codex 并重新获取工具列表。
- 技能：工具集中的 ida-mcp-reverse；先安装技能，再通过 $ida-mcp-reverse 使用。

可直接对 Codex 说：

> 使用 $ida-mcp-reverse，列出当前 IDA 实例，确认目标文件后，只读查看入口函数、反编译和调用关系。

## 常用工具

先调用 `check_connection {}` 和 `list_instances {}`。核对返回的 `input_file`、`idb`、`pid`，选择 `ready=true` 且 `effective_state="ready"` 的实例。

以下 `10001` 和地址只是示例，必须替换为当前实例端口和 `list_functions` 返回的实际地址：

| 用途 | 工具 | 参数 |
| --- | --- | --- |
| 核对目标 | `get_metadata` | `{"port":10001}` |
| 函数列表 | `list_functions` | `{"port":10001,"offset":0,"count":10}` |
| 反编译 | `decompile` | `{"port":10001,"addr":"0x140001000"}` |
| 少量汇编 | `linear_disasm` | `{"port":10001,"start_address":"0x140001000","count":8}` |
| 读取字节 | `get_bytes` | `{"port":10001,"addr":"0x140001000","size":16}` |
| 调用者 | `get_callers` | `{"port":10001,"addr":"0x140001000"}` |
| 被调用函数 | `get_callees` | `{"port":10001,"addr":"0x140001000"}` |
| 字符串 | `list_strings` | `{"port":10001,"offset":0,"count":20}` |

持续传入 `port`，避免多实例时查错数据库。`decompile` 返回 C 文本；其他工具通常返回一个包含 JSON 的文本块。没有 `main` 符号时使用实际地址。

## PowerShell 备用调用

```powershell
$python = '<本机 IDAPython 解释器路径>'
$cli = '<本机插件目录>/ida_mcp/command.py'
& $python $cli gateway status --json
& $python $cli ida list --json
# 用上一步确认的端口替换 10001
& $python $cli tool call get_metadata --port 10001 --params '{}'
& $python $cli tool call list_functions --port 10001 --params '{"offset":0,"count":10}'
& $python $cli resource read 'ida://idb/metadata' --port 10001 --json
```

网关未运行时，可执行 `& $python $cli gateway start --timeout 30`；这只启动网关，不会打开 IDA。网关有响应但实例列表为空时，应先在 IDA 中打开目标文件。

## 注意

- 当前 `enable_unsafe=false`，不提供 Python 执行、补丁和调试工具，但仍有重命名、注释等修改操作；修改数据库前需明确授权。
- 不要混用旧插件参数：新的 `get_bytes` 使用 `addr`、`size`，不是 `regions`。
- `ida://` 资源通过实例直连或上述 CLI 读取，网关 MCP 本身只公开工具。
- 真实令牌、本机配置、IDB 和运行日志不属于此源码组件，不应上传或提交。

## 多实例调用

- 每个工具请求都传入已核对的 `port`；`select_instance` 修改的是网关共享默认值，多个客户端并发时应使用显式端口。
- 一个实例的请求会排队执行，不同实例可以并发查询。
- 实例关闭或重开后，重新调用 `list_instances`，核对 PID、文件和端口。端口可能被新进程复用。
- 收到 `instance_changed` 或 `instance_identity_mismatch` 时，重新确认目标后再调用；不要自动重试修改数据库的请求。
