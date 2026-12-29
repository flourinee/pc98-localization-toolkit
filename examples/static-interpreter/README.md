# 静态解释器合成示例

本例是刻意构造的 26 字节脚本，用于演示“逆向 OP 结果 → 生成解释器 →
解码／控制流／状态与事件”。[证据说明](evidence.md)给出独立的预期行为；
[规格](op-spec.json)定义可执行的规则、操作数和状态。

在仓库根目录运行以下命令。重复构建会更新同一目录中的生成文件。

```sh
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py build --spec examples/static-interpreter/op-spec.json --out-dir .artifacts/static-interpreter/generated
python .artifacts/static-interpreter/generated/adapter.py decode --input examples/static-interpreter/SCENE.BIN --output .artifacts/static-interpreter/decoded.json
python .artifacts/static-interpreter/generated/adapter.py cfg --input examples/static-interpreter/SCENE.BIN --output .artifacts/static-interpreter/cfg.json
python .artifacts/static-interpreter/generated/adapter.py run --input examples/static-interpreter/SCENE.BIN --state examples/static-interpreter/true-state.json --output .artifacts/static-interpreter/true-trace.json
python .artifacts/static-interpreter/generated/adapter.py run --input examples/static-interpreter/SCENE.BIN --state examples/static-interpreter/false-state.json --output .artifacts/static-interpreter/false-trace.json
```

| 初始 choice | 文字 | counter | elapsed | 结果 |
| --- | --- | --- | --- | --- |
| true | YES | 6 | 2 | 调用、返回、等待后 halt |
| false | NO | 1 | 0 | 直接 halt |
| 未提供 | 无 | 1 | 0 | needs_input，退出码 1 |

生成入口直接提供 `create_adapter(profile, file_entry)`，可将解码结果和生成的
profile 接到原有主清单与 OP 审计：

```sh
python skills/build-pc98-text-toolchain/scripts/export_stream_records.py --input .artifacts/static-interpreter/decoded.json --source-root examples/static-interpreter --manifest .artifacts/static-interpreter/text-manifest.json --text-csv .artifacts/static-interpreter/text.csv --controls .artifacts/static-interpreter/controls.json
python skills/build-pc98-text-toolchain/scripts/audit_ops.py --manifest .artifacts/static-interpreter/text-manifest.json --source-root examples/static-interpreter --rebuilt-root examples/static-interpreter --profile .artifacts/static-interpreter/generated/op-profile.json --report .artifacts/static-interpreter/op-audit.json
```

这里以同一合成输入验证无编辑往返；真实重建必须提供最终消费者流。
完整参数、语义和限制见[静态解释器契约](../../skills/build-pc98-text-toolchain/references/static-interpreter.md)。
