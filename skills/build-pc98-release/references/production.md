# 通用构建与回归检查

下列示例中的 examples 目录位于工具链源码仓库。安装后改用各技能的实际目录。所有示例只读输入文件，输出到单独目录。

工具链 0.5.0 保留原有 production.py 命令。安装了共享运行库的用户也可运行 `python skills/pc98-runtime/plan_tools.py` 加相同的任务与参数。只有需要的处理器会被导入。参见[影响预览](build-impact.md)、[批量登记](batch-registration.md)和[分类日志](../../pc98-runtime/report-views.md)。

## 从同一译表构建两个目标

```sh
python skills/build-pc98-release/scripts/production.py build --plan examples/production/plan.json --out .artifacts/v04-targets
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input .artifacts/v04-targets/dos/stream.bin --file-name SCENE.BIN --plan examples/production/routes.json --output .artifacts/v04-routes.json
```

构建计划（plan.json）中的两个目标共享合成脚本。目标名仅用于演示。把二字节的 NO 改为四字节的 LONG，分支目标从 12 移到 14，调用目标从 23 移到 25。原始文件、每份规格的证据、容量及重建后的控制语义都须通过校验。输出包含每个目标的 stream.bin、relocation.json 和一份总表 targets.json。任一目标失败，整批不发布。

- 路径相对计划文件。translations 指向稳定文本 ID 到非空终稿的 JSON 对象。目标 ID 不同时，目标的 records 对象把译表 ID 映射到该目标的记录 ID，已选记录要求一对一。独占行可在另一目标用 `omit` 列明 ID 和排除原因，所有 ID 都必须有去向。每个目标独立提供 spec、stream、source、sha256 和 capacity（字节）。
- 可用 [图形编辑器](../../build-pc98-text-toolchain/references/layout-editor.md) 的 reviewed.json 作为输入。窗口配置、姓名及数字样本由项目提供。单段预览后再检查真实整屏轨迹。
- 单流也可用 static_interpreter.py relocate --spec SPEC --input ORIGINAL --edits EDITS --output DIRECTORY。EDITS 为含 source_sha256 和 translations 的对象，前者来自原始流。输出表给出每条记录的原起止位置和新起止位置，区间为左闭右开。
- 独立运行 audit_ops 时，把报告的 relocation 和 fixups 值写入生成的 op-profile.json 对应字段。多文件按文件名合并 fixups。保留生成器、规格和证据的路径及哈希。原有手工适配器仍然可以独立定义规则。
- 自动重定位只处理规格明确声明的直接整数引用，支持大小端、有符号、相对基址和 addend。同一记录可包含可变长文本和直接地址，按译后操作数位置回填。间接控制流、无证据的字内引用及未声明的记录拆并仍交由项目适配器处理。用 Pointer 和 migrate_table 可单独迁移带单位的外部表，缺失边界、重复写入、溢出均失败。

## 从主清单联合构建多页

For a single stream, run the two commands above. For linked scripts, keep the source filenames and the call graph consistent through decode, build and playback. Register the master, every rebuilt stream and the resulting `op-audit.json` with the project. Each target has its own evidence.

以下为 [JSON Schema](../assets/manifest-build.schema.json) 对应的项目计划示例。路径相对计划文件，页名相对原件目录。每个目标共用一份已验证的 OP 规格，允许各自指定字库码表和按顺序生效的覆盖层。

```json
{
  "manifest": "text.json",
  "source_root": "src",
  "overrides": ["review.json"],
  "targets": {
    "dos": {
      "spec": "op-spec.json",
      "font_map": "glyphs.json",
      "links": {"A:call:0": "disk/B"},
      "capacities": {"A": 8192, "disk/B": 16384, "UI": 1024}
    },
    "win": {
      "spec": "op-spec.json",
      "font_map": "glyphs.json",
      "overrides": ["win-review.json"],
      "links": {"A:call:0": "disk/B"},
      "capacities": {"A": 8192, "disk/B": 16384},
      "omit_files": {"UI": "DOS 独占菜单"}
    }
  }
}
```

1. 给 `decode --input src/A --plan pages.json` 提供额外页面和跨页转移。例如 `{"pages":{"disk/B":"src/disk/B","UI":"src/UI"},"links":{"A:call:0":"disk/B"}}`。使用 `export_stream_records.py` 将解码结果导出为 v2 主清单和 CSV。入口落在连续文本中时，必须在解码前提供链接，避免丢失入口边界。
2. 用 `plan_tools.py build --plan plan.json --out build-01` 联合回填。每页要么给出字节上限，要么说明排除原因。外部地址只按目标页的记录身份重算。缺页、地址落入字节中间、映射冲突、容量溢出或任一 OP 审计失败都会阻止发布。单页模式无法从数字地址推断外链。
3. 在每个目标目录中读取 `streams/<原文件名>`、`maps/<原文件名>.json`、`interpreter/linked-profile.json` 和 `op-audit.json`。完整目标登记原始主清单和覆盖层。裁剪目标使用目录内的 `text.json`，只证明所选页面。项目还要登记全部已重建流。报告绑定实际路径，移动项目后要重跑审计。
4. 在 `run`、`cfg`、`explore` 中把所有流换为构建产物，保留页名与链接，指定同一 `--font-map`。用 `impact --baseline build-01` 查看变化页。联合目标每次完整重审，旧目录保持只读。修改后指定新目录，重复执行相同内容可复用同名文件。

`roles` 和 `voices` 可用 `manifest`、`overrides` 代替 `lines`，只读取可编辑记录。语音候选采用实际生效文本，空终稿回退原文。配置了发布技能时可用 `--config` 绑定 `context.production_plan`，显式 `--plan` 优先。

## 排版、事件和攻略

探索计划（routes.json） 的 domains 是输入变量到有限值列表的映射，未初始化布尔量默认尝试两值。max_paths 和 max_steps 限制组合数和单次执行。pages 是附加流名到文件路径，links 指定调用或跳转记录 ID 对应的目标流名。各流使用同一规格。返回时恢复调用者的流名和偏移。未观察到的指令不代表不可达。离线探查和模拟器实测分开记录。

production.py 的所有命令都接收 --plan 和 --out。计划是 JSON 文件，输入示例如下。

| 命令 | 计划字段 | 结果 |
|---|---|---|
| screen | trace 指向完整单次轨迹，profile 指向窗口配置 | 每个样本的绘字位置与越框记录 |
| wrap | text、window、可选 widths 和 values | 中文断行候选，保留变量及硬换行 |
| guide | routes 指向探索报告，goals 为检查点列表，save 可选 | 可离线打开的 HTML，含路径选择、条件、状态及相关跳转 |
| roles | lines 指向对照记录，rules 指定称谓条件 | 角色、对话对象及场景相关的待审项 |
| voices | lines、clips，可选 bindings、events 和音频目录 root | 跨版本候选、审核结果、语音窗口、播放动作与 WAV 回读 |
| windows | windows 指向旧窗口数组，maps 指向各页位置表的文件名映射 | 重新定位后的窗口 |
| cues | events 和 confirmed 数组 | 原曲回退、替代、停乐或明确静音 |

窗口配置使用像素。initial 选择 windows 下的默认窗口。cell、line、inset 和 indent 表示全角步进、行高、左内边距和续行缩进。widths 可以按字覆盖步进。samples 为占位符提供有限值列表。controls 以事件名为键，支持 text、cursor、window:窗口名、newline、wait-line、wait、clear、page、noop。只有项目已经确认不改变布局的操作才可选择 noop。默认半角步进为全角的一半。脚本无法表达的字距、图层重叠和实际像素仍需原生比较。

每个攻略目标有 id、title 和可选 related 数组。progress 可指定多项存档整数等值条件，例如 [{"field":{"offset":8,"width":2},"equals":1}]。仅从指定的本地文件读值。角色规则示例为 {"when":{"speaker":"A","addressee":"B"},"source":"君","allow":["你"],"avoid":["您"]}。使用原文和终稿列 original_text、translation_final。

## 已审核语音与配乐

核听默认由人完成。Agent 只领取和交接元数据，不调用模型听音。用[人工审核台账](../../rebuild-pc98-music/references/human-listening.md)导出 bindings.json 供已批准的语音使用。已有项目仍可直接提供经人工审核的绑定表。

lines 和 clips 都是带有 id、speaker、scene、text 的 JSON 数组，可提供 previous、next 及相同模型的 embedding 数组，录音侧可附 asr。归一化文本、相邻句、外部转写和说话人向量作为分列证据。工具不下载或训练识别模型，候选不会自动加入正式播放表。

bindings 每项提供 line、page、start、stop、clips（一至两项）、whole、evidence、sources，最后一项以片号为键列出对应录音的 sha256。片号使用字符串。提供 root 时按 clips 的相对 file 和 sha256 验证每份未裁剪的 WAV，回读完整 PCM。事件 kind 支持 position（page、offset）、finished（clip）、skip、mute（enabled）。播放动作供运行时适配器消费。配乐 events 由 stream、offset 和 track 定位，confirmed 要求同位置的 original、replacement 和 evidence。明确停乐使用 null，未确认的曲目保留原曲。参考[音序及包络工具](../../rebuild-pc98-music/references/sequence-audio.md)。

## 存档和发行

migrate 的计划绑定 relocation 文件、map_sha256、saves 路径列表及 profile。profile 含 size、十六进制 header、原版与新版脚本的 source_sha256 和 output_sha256、fields 及可选 new_header 和 crc32_tail。每个 field 提供 pointer，含 offset、width 及可选 base、unit、signed、big、addend。return_after 为真时匹配指令末端。调用栈用单字节 count_offset、max_count 和 stride 描述，destination 可改地址基准和字节序。动态内存快照或不兼容存档布局需要项目适配器。

多剧本存档把顶层 `relocation`、`map_sha256` 和 profile 中的两个脚本摘要改为顶层 `pages`。键是存档使用的十进制脚本 ID，值逐页绑定文件名、重定位报告及原版与新版剧本的 SHA-256。每页都须提供与报告相符的 `file`，跨页引用所需的目标页也须列全。迁移结果在 `page_map_sha256` 中记录各页报告摘要。

```json
{
  "saves": ["slot.sav"],
  "pages": {
    "1": {"file":"A", "relocation":"A.json", "map_sha256":"<A 报告摘要>", "source_sha256":"<A 原版摘要>", "output_sha256":"<A 新版摘要>"},
    "2": {"file":"B", "relocation":"B.json", "map_sha256":"<B 报告摘要>", "source_sha256":"<B 原版摘要>", "output_sha256":"<B 新版摘要>"}
  },
  "profile": {
    "header":"41", "size":13,
    "fields":[
      {"pointer":{"offset":3,"width":2}, "page_pointer":{"offset":2,"width":1},
       "count_offset":1, "max_count":3, "stride":3, "sentinels":[65535]},
      {"pointer":{"offset":11,"width":2}, "page":1, "return_after":true}
    ]
  }
}
```

示例在偏移 1 读取有效栈深，每帧是一个页号和两字节地址。多页模式下每个字段二选一，固定页用整数 `page`，随帧变化的页号用 `page_pointer`，格式同 `pointer`。`page_stride` 默认与地址步长相同，设为 0 可共用同一页号。仅在确认空槽编码后填写 `sentinels`，以无符号原始值匹配，跳过空槽时保留页号和地址。有效地址若迁移后撞上哨兵则整批拒绝。

`profile.checksum` 可选 `sum8`、`sum16le`、`sum16be` 或 `crc32le`，与旧 `crc32_tail` 互斥。校验值存放在文件尾，计入 size。先验证原始文件，再对更新后的文件重算。累加方式按去掉尾部校验值后的所有字节求和，保留低 8 或 16 位。其他算法或覆盖范围需要项目适配器。

| 命令 | 计划字段 | 操作 |
|---|---|---|
| patch | original、target 目录与 files 相对路径白名单 | 按 16 KiB 原文件字典生成差分并回读 |
| install / restore | original 目录与 package 文件 | 校验后安装到独立输出树，或按原件还原列明的文件 |
| iso | root、files（ISO 目标名到源相对路径）、可选 volume | 构建大写 8.3、双字节序路径表的 ISO 9660 数据盘并回读 |
| extract | image、可选 encoding | 提取 2048 字节扇区数据盘 |
| inspect | image、sheet、可选 sub | 检查单文件 CCD/CUE 的原始 2352 字节 Mode 1 扇区、音轨分界和子通道长度 |

仅选择需发布的静态文件。安装和还原都会保留未列文件，遇到内容与原件和补丁均不符的已修改目标会拒绝替换。文件提交失败会回滚已替换的文件。中断后可用同一计划重新执行。哈希用于核对内容一致性，发布来源应由分发者另行确认。

图形和容器 API 见 [AliceSoft 格式](../../rebuild-pc98-images/references/alicesoft-formats.md)。Win16 字体构建使用 build-pc98-fonts/scripts/build_win16_ttf.py --manifest glyphs.json --masks glyphs.bin --family MyFont --out font.ttf，和 DOS 使用同一份 v2 字模交换文件。仅支持 BMP 平面双 cmap，检查每个字形的指纹。NE 代码扩展见[段扩展说明](../../build-pc98-ne-toolchain/references/extend.md)，原生执行见[离线探针](../../debug-pc98-dosbox-x/references/x86-probe.md)。
