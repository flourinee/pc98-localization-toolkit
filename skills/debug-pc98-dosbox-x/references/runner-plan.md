# 隔离运行计划与工具边界

工具使用 Python 3.10+ 标准库。DOSBox-X 和字库由本机提供，不随技能分发。先准备完整、可运行的诊断副本；计划只复制列出的文件，不扫描或改写现有游戏目录。

## 计划结构

| 字段 | 含义 |
|---|---|
| `inputs` | 非空数组；每项含相对 `source`、可选相对 `target`、完整 `sha256` |
| `entry` | 已列入 inputs 的 DOS 启动文件，例如 `CINEMA.COM` |
| `args` | 可选 DOS 参数字符串数组；不允许命令重定向或串联 |
| `font.path` | 明确的字库路径；相对路径以计划文件目录为基准 |
| `font.sha256` | 预期字库哈希；不能省略以允许回退 |
| `font.mode` | `bmp` 或 `rom`，分别复制为 PROBEFNT.BMP 或 FONT.ROM |
| `outputs` | 非空数组；每项为相对 `path` 和精确 `bytes`，不得与输入重叠 |
| `timeout_seconds` | 默认 40，可设 1..600；超时留下报告并结束自有进程 |
| `cycles` | 默认固定 12000；原版和修改版使用相同、符合目标程序的设置 |
| `font_port_readback` | 默认 false；字库端口诊断可设 true，关闭 vsync 访问限制，并记录该诊断差异 |
| `font_log_marker` | 可选，适配经确认的其他 DOSBox-X 版本加载日志文字 |

输出文件长度达到预期并连续稳定三次，或进程退出时所有长度正确，才进入结果校验。更强的完成条件是让诊断脚本关闭取证文件后再写 `DONE.BIN`，将其也列入 outputs。单靠文件存在不能证明测试通过，需继续解释取证内容。

## 生成一个有真实哈希的计划

下面示例只适用于已整理好的、扁平且没有旧取证输出的 `staged-game` 目录。它并不创建直达 EXE；先完成游戏专用诊断修改。若游戏使用子目录，按发行清单枚举需要的相对路径。

```python
import hashlib, json
from pathlib import Path

game = Path('staged-game').resolve()
font = (game / 'FREECG98.CINEMA.BMP').resolve()
files = sorted(p for p in game.iterdir() if p.is_file())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
plan = {
    'entry': 'CINEMA.COM',
    'inputs': [{'source': p.name, 'sha256': sha(p)} for p in files],
    'font': {'path': str(font), 'mode': 'bmp', 'sha256': sha(font)},
    'outputs': [
        {'path': 'CGVRAM.BIN', 'bytes': 131072},
        {'path': 'CGPAL.BIN', 'bytes': 48},
    ],
    'timeout_seconds': 40,
    'cycles': 12000,
}
Path('probe-plan.json').write_text(json.dumps(plan, indent=2), encoding='utf-8')
```

`--check` 完成输入、字库、路径和哈希检查，不创建目录、不启动程序。真正运行要求输出目录尚不存在，避免上次生成的文件被误认作本次结果。

运行后检查 `run-report.json` 和 `emulator.log`。报告记录输入、字库、配置、模拟器和输出哈希、运行时长及退出原因。`ok=true` 仅表示运行器取得了合格取证文件并确认加载日志，不表示剧情条件或画面正确。`glyph_bytes_verified=false` 表示本工具没有替你比较字库端口回读。

## 内置字库项目

`font_deployment=embedded` 不会改变此运行器的计划格式。游戏自带点阵／索引与补丁程序列入 `inputs`；`font` 仍需一个显式、哈希匹配的普通环境字体。检验独立性时另用不同字形的诊断字体重复同场景，并证明该字体在未接入路径或端口回读中确实生效，再比较目标字形。此工具不接受 `font.mode=none`，也不证明自动字体搜索环境；这类项目实验使用已确认的独立执行器。完整覆盖与证据边界见[内置字库验收](../../build-pc98-fonts/references/embedded-fonts.md#验收与交付)。

## 对比工具

`compare_vram.py` 默认读取两个目录中的 `CGVRAM.BIN`、`CGPAL.BIN`；文件名可由 `--vram-name`、`--palette-name` 指定。仅接受已确认的标准四平面 640×400 无滚动布局。

- 返回 0：可见像素索引及调色板完全一致。
- 返回 2：比较有效，发现差异；不自动解释为汉化错误。
- 返回 1：格式、输入或输出路径错误，未得出对照结论。

读取 `comparison.json` 的 `visible_rgb_identical` 判断实际颜色是否一致；读取 `raw_vram_equal` 查看屏外存储也是否相同。输出 PNG 仅包含图形层，不能用于声称文字层或正确显示页已经验证。

## 本机定位

Windows 环境可先检查用户已配置的模拟器路径；通过项目配置或 `PC98_DOSBOX_X` 指定可执行文件。路径存在不等于版本或字库相同，运行器会记录实际 EXE 哈希。不要修改用户默认配置、强制重启其他模拟器，或按进程名称结束所有 DOSBox-X 窗口。

## 工具自检

`scripts/self_test.py --out-dir checks/new-run` 验证像素位序、调色板、差异范围、屏外数据、路径与输出复用边界。可另加 `--emulator` 和 `--font`，用现场生成的小型 DOS COM 检查真实文件输出、字体日志及超时清理；不加载原游戏。自检目录必须是新目录，证据保留供查看。
