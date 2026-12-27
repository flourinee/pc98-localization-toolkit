# 使用上游 IDA-MCP

工具包保留 `ida-mcp-reverse` 技能和地址转换工具。IDA-MCP 由 [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) 上游维护，采用其[独立许可](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/LICENSE)。普通构建、测试、安装和源码发行均可在子模块未初始化时完成。

## 获取固定版本

两个分支在 `components/ida-mcp` 记录相同的 Git 子模块引用。本次核对的版本为 [v5.2.0，c532f26](https://github.com/Captain-AI-Hub/IDA-MCP/commit/c532f26f9d2fa2fc386ba0d746f73bfb5ab04c94)。在工具包 Git 工作树根目录执行以下命令即可按记录的提交检出。

```sh
git submodule update --init -- components/ida-mcp
git submodule status -- components/ida-mcp
```

独立源码 ZIP 只包含工具包文件和子模块配置。使用归档时，可从上方链接取得对应的上游版本。技能安装器只管理技能与共享运行库。本机的 IDA、插件和客户端配置独立维护。

## 配置与多实例

按[上游说明](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/README.md)配置能够加载 idalib 的 Python 环境。连接已打开的 IDA GUI 数据库时，另按上游指引配置 GUI 桥。已有 `idamcp-hub` 命令时，在 MCP 客户端选择 stdio 传输，程序为 `idamcp-hub`，参数为 `stdio`。使用子模块源码和 uv 时，可从仓库根目录启动固定版本。

```sh
uv run --project components/ida-mcp idamcp-hub stdio
```

旧版 HTTP 网关配置迁移到上述 stdio 启动命令。工具包的 `config.local.json` 中，`ida.cli` 指向本机 CLI，`scripts/doctor.py` 检查路径。MCP 客户端单独配置启动命令。

- 使用 `list_databases` 或 `idamcp-hub instances list --json` 查看活动实例。
- 根据输入文件、数据库路径和原件哈希确认目标。调用特定数据库的工具时显式传入 `instance_id`，CLI 对应命令使用 `--id`。
- 多实例并行时分别保存各自的 ID。重连后重新列出数据库，按[会话记录](../skills/ida-mcp-reverse/references/ida-session-contract.md)复核身份。

## 更新引用

维护者在核对上游变更后更新子模块指针。首次获取使用上面的初始化命令。日常使用按父仓库提交复现，以下命令仅用于推进到上游主线。

```sh
git submodule update --remote -- components/ida-mcp
git diff --submodule=log -- components/ida-mcp
```

检查 [API 说明](https://github.com/Captain-AI-Hub/IDA-MCP/blob/v5.2.0/API.md)、技能指引和兼容性后，将新的子模块提交号与相应文档一起提交到父仓库。上游源码、依赖和测试留在子模块中。
