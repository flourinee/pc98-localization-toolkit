# OP 静态验收

本文描述当前通用工具的严格逐条对应路径。翻译前仍先分离正文与控制符、构建时合并；`allow_localized_adaptation=true` 不改变本工具的比较语义。项目若实际改变文本对应或控制结构，须由自己的适配器提供[调整映射、控制计划及对应验收接线](../../translate-pc98-text/references/translation-contract.md#localized-adaptation)。该扩展路径不是下面的通用报告格式已经支持的能力；不得伪造计数或通过标志。

已有结构化逆向 OP 规格时，可以先用[静态解释器生成器](static-interpreter.md)构建 `adapter.py` 和 `op-profile.json`，直接接入本文接口。生成适配器固定规格、证据与运行库哈希，拒绝未知语义和未经项目验证的地址重定位；生成报告、CFG 和单路径事件轨迹均不能代替本验收报告。

验收在进程内按唯一模块名加载项目适配器（`create_adapter(profile, file_entry)`），并在加载与校验完成后清理新增的本地辅助模块，避免不同项目的同名模块冲突。辅助文件列入 `profile.dependencies` 并绑定哈希。

本工具的以下两项都是固定要求，不能被 allow_runtime_checks=false、skip_second_pass_and_review=true 或最小 CSV 模式关闭：

1. 最终编码后的文本按真实解释器优先级重新解析，仍被完整消费为预期文字，不与 opcode、宏、表达式、终止符或转义控制碰撞，也不能被解释为另一种 OP。
2. 最终控制记录与源记录逐项一致：数量、顺序、身份、具体 OP／变体、操作数和语义目标均保持。不得丢失、增添或让文本吞并控制符。

字节扫描只是候选筛查。合法双字节字形的尾字节可能与 OP 字节相同；是否实际碰撞由解析优先级和上下文决定。空保留码表不构成通过；pc98_text_tool.py audit 明确不提供完整 OP 验收结论。

## 检查真实的最终字节

用 scripts/audit_ops.py 检查主清单中的每个源文件及其最终重建消费者字节流，不以孤立的 Unicode 译文或中间编码结果代替。压缩／封包项目先从最终产物重新解码出消费者流，按项目契约记录容器、解码器及读回证据；本工具验证给定的消费者流，不猜测私有压缩格式。

```sh
python scripts/audit_ops.py --manifest work/text-manifest.json --source-root original/streams --rebuilt-root work/rebuilt-streams --profile work/op-profile.json --report work/op-audit.json
```

配置化执行可追加 `--config`（可在文本技能 `context.op_profile` 提供默认 profile 路径，命令行 `--profile` 显式覆盖）。覆盖层按原顺序重复传 `--overrides`。报告路径不能覆盖任何输入文件。

profile 示例（哈希须替换为实际值）：

```json
{
  "format": "pc98-op-audit-profile-v1",
  "adapter_id": "game-engine-v1",
  "encoding": "shift_jis",
  "adapter": {"path": "../tools/game_adapter.py", "sha256": "实际 SHA-256"},
  "op_spec": {"path": "engine-spec.md", "sha256": "实际 SHA-256"},
  "font_map": {"path": "font-map.json", "sha256": "实际 SHA-256"},
  "dependencies": [],
  "fixups": {}
}
```

路径相对 profile；未使用自定义字形映射时省略 font_map。dependencies 列出适配器额外使用的辅助源码、表及配置，各项同样包含 path/sha256。encoding 必须与实际构建和统一翻译审计一致。可选 rebuilt_paths 将主清单文件名映射到重建根目录内的实际文件名，不能越出根目录或引用未知源文件。

## 项目适配器接口

模块导出 create_adapter(profile, file_entry)，返回 EngineAdapter 实例。profile 中的 _paths 提供已经核验的 adapter、op_spec、font_map 和 dependencies 的绝对路径。适配器只做离线解析、编码与重定位验证，不启动目标程序。

- decode_next 按原消费者优先级处理完整输入；Token 保留真实 kind、边界、raw、解码 text、OP 名称和参数。metadata.id 必须与主清单一致；name 区分具体 OP／变体，已知 opcode 可另放 metadata.opcode。
- encode_text 返回实际构建用字节，包括该文本记录必要的长度／封装字段；使用同一字库映射和编码，不能以替换字符吞掉无法编码的字。
- audit_rebuild 会根据原记录及实际编码器建立预期布局，再解析最终字节。相邻文字可由解析器拆分或合并，但不得跨越文字／控制边界；解码结果也必须与选择的文本相符。控制符总数恰好不变仍不足以通过。
- protected_text_controls 默认按顺序保留文本中的 C0／DEL 控制字符。项目若使用文本形式的内联宏或转义表示，覆盖此方法返回完整有序签名；翻译视图中的真正 OP 必须单独导出；旧主清单的受保护内联表示先由项目适配器分离，不能把控制语义藏成普通文字后忽略。
- references 返回稳定 record_id、field、target_id、target_part、unit、base。目标必须有已验证的记录身份；跨文件目标须通过 reference_target_ids 扩展并提供对应哈希绑定证据，不能使用 invalid／unknown 占位目标通过检查。

控制操作码、参数、顺序或未知记录不允许自由修改。仅对经证明的地址／长度／校验修正提供 StructuralFixup，包含 record_id、before_hex、after_hex、reason，并实现 validate_fixup 验证精确变更与目标。OP／变体和其他行为保持；声明“允许修改”不等于验证。未知记录始终逐字节保留。适配器自定义 verify_rebuild 只能增加检查，不能取消基类控制比较。

源主清单必须与适配器对原始文件的解析逐条吻合；否则不能用另一个分词结果去证明本批译文安全。无编辑往返也必须逐字节一致。

## 审计与发行门槛

报告分别给出 encoded_text、controls、no_edit_roundtrip，并绑定主清单源身份、实际有效终稿、覆盖层、字体映射、profile、OP 规格、适配器和全部输入／输出文件哈希。任何一项失败、覆盖不完整、缺少报告或输入过期，都不能算静态通过。

复验时会重新读取 profile，核对编码、适配器版本、依赖路径和哈希。完整的 v1 报告可继续使用。旧报告缺少必要字段、遗漏依赖或覆盖层序号不连续时，验收结果为 `unverified`。保留原报告，使用当前输入重新运行 `audit_ops.py`，将新报告写到独立路径，再更新项目登记。执行过审计且发现实际字节错误的报告仍显示 `failed`，并保留逐文件诊断。

翻译统一入口传 --op-report work/op-audit.json；其 ok 和 static_checks_complete 都要求有效 OP 报告。可以在重建前先查看术语或审校子结果，但不能把此时未完成的整体验收说成通过。正常更新初翻／二次翻译而终稿字节不变不自动使 OP 结论失效；有效终稿、码表、控制源或解析器等改变则重新验收。

总控登记 text_manifest、op_static_report 及报告覆盖的每个重建消费者流产物。汉化项目缺少有效 OP 证据时，parser_verify／op_verify／release 不能完成，整个项目不能 ready。自定义阶段图也不能绕过此门槛；音乐、纯图像、磁盘等独立工作流按自身验证范围执行。旧清单可迁移并保留历史记录，但重新完成当前汉化验收仍需此报告。

这些检查不替代全游戏原文提取证明、双语审校或原生运行验证。静态验收通过后仍按所选任务范围验证实际容器、字库加载和游戏行为。
