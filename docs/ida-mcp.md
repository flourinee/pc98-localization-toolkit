# 本仓库的自建 IDA-MCP

源码位于 [components/ida-mcp](../components/ida-mcp/README.md)，基于上游 IDA-MCP 0.8.1，并包含本机维护的实例路由、参数校验、Python 执行、主线程取消和启动处理等修改。上游提交、原本的修改文件和新增测试记录在 [UPSTREAM.json](../components/ida-mcp/UPSTREAM.json)，具体变更见 [LOCAL_CHANGES.md](../components/ida-mcp/LOCAL_CHANGES.md)。它以普通文件纳入本 Git 仓库，克隆不需要另外初始化子模块。

该目录是独立的 GPL-3.0-only 程序，保留原作者和许可证；工具集其余原创代码继续按根目录的 GPL-2.0-only 声明分发。两者通过独立进程和 MCP 接口配合使用，不能把组件代码当作已经改授 GPLv2。

## 安装这一版插件

IDA 本体及其 IDAPython 解释器由用户提供。普通 scripts/install.py 只部署技能，不安装或重启 IDA 插件，也不改现有网关。需要使用本仓库的定制版时，在 components/ida-mcp 目录操作：

```sh
python scripts/package_hcli.py --output dist/main.zip
python scripts/hcli_install.py dist/main.zip --ida "<本机 IDA 可执行文件>"
```

HCLI 包含定制版源码、原许可证、来源与修改说明。不要用上游 latest 下载 URL 代替本地包，否则得到的将是上游版本。HCLI／IDA 安装参数、令牌生成及手动安装方式见组件的 [README](../components/ida-mcp/README.md)；本机连接与查询例子见 [中文说明](../components/ida-mcp/USAGE.zh-CN.md)。

安装时使用对应 IDA 的 Python，按项目决定是否自动启动和启用写操作。现有 IDA 会话继续使用其已加载版本；插件更新后的原生加载验证应在明确选择的环境进行，不把源码或离线测试成功当作已经更新现有 IDA。

仓库根 config.local.json 的 ida.executable、ida.python、ida.cli 指向实际安装。ida.cli 可以指向本组件的 ida_mcp/command.py 或安装后的同名脚本；路径相对配置文件。实际实例仍通过 list_instances、端口、PID、输入文件与 IDB 身份核对。技能入口继续是 ida-mcp-reverse，不增加新的技能入口。

## 独立测试环境

插件依赖与汉化工具依赖分开安装。在仓库根执行：

```powershell
python -m venv .venv-ida-mcp
.\.venv-ida-mcp\Scripts\python.exe -m pip install -r components/ida-mcp/requirements.txt
.\.venv-ida-mcp\Scripts\python.exe -X utf8 -B components/ida-mcp/run_offline_tests.py --report .artifacts/ida-mcp-check/report.json
```

Linux 使用 .venv-ida-mcp/bin/python。离线入口按 offline-tests.json 的明确列表运行，在临时副本使用模拟的 IDA 模块和后端；不连接正在运行的网关，不安装插件，也不读取、关闭或修改用户的 IDB。返回报告记录测试数、失败／跳过数、依赖版本和验证范围；任何被选测试失败或跳过都会失败。

2026-10-22 的本机离线验证覆盖 Windows、Python 3.11.6、FastMCP 4.1.3、MCP SDK 2.3.0、Starlette 1.9.0、pytest 9.1.1，共 251 项通过、零跳过。该记录不是其他环境或真实 IDA 插件加载的验证结果；CI 另外配置了 Windows/Linux、Python 3.11/3.13 矩阵。

完整 test/ 还保留需要真实 IDA 的集成测试，不应直接对个人活动会话运行全部 pytest。test/samples 中保留 C 源码和编译参数，生成的 EXE 未入库；按需自行编译，并使用单独测试数据库。实际反汇编、插件加载及游戏原生行为仍需项目验证。

## 后续维护

以后在 components/ida-mcp 修改并提交源码。UPSTREAM.json 记录初次合入的基线，后续修订由 Git 追踪；更新上游时更新来源记录和本地修改说明。真实令牌、本机配置、数据库、测试日志、虚拟环境和编译样例不加入源码。源码发行包会包含本组件及各自许可，技能部署目录仍只包含技能和公共技能运行库。
