# 查看改稿影响与增量构建

0.4.0 的 `build` 计划和默认产物保持可用。仅显式提供 `--baseline` 时才会读取旧版产物。以下命令在源码仓库根目录执行，输入来自仓库自带的合成项目。使用空的示例输出目录。

```sh
python skills/build-pc98-release/scripts/production.py build --plan examples/production/plan.json --out .artifacts/impact-demo/before
python skills/build-pc98-release/scripts/production.py impact --plan examples/production/plan.json --baseline .artifacts/impact-demo/before --out .artifacts/impact-demo/preview.json
python skills/build-pc98-release/scripts/production.py build --plan examples/production/plan.json --baseline .artifacts/impact-demo/before --out .artifacts/impact-demo/after
```

`--baseline` 指向含 `targets.json`、各目标 `stream.bin` 和 `relocation.json` 的上一轮输出目录。预览必须写入基线之外的新文件。增量输出和基线目录不得相同或互相包含。正式构建会独立检查当前输入和旧产物，不把预览结果当成批准。省略 `--baseline` 可直接回到全量构建。

## 读取预览

- `reuse` 列出当前适配器按实际字节核对过的可复用目标。完整回读同时检查目标身份、地址、结构修正、文本编码、未编辑往返以及容量。复用时不调用变长重建器。该结论只针对脚本流和位置表，游戏运行、字形与语音仍需相应证据。
- `rebuild` 列出必须重建的目标。旧文件缺失、内容损坏、输入指纹或适配器变化、未知计划字段以及不可验证映射均退回完整重建。新输入自身无效则中止。
- 目标下的 `changed` 是内容变化的记录 ID，`moved` 是预计起点或终点移动的记录 ID。总长相同时也要检查内部边界。没有可靠基线时只给出全量重建建议，不猜测记录归属。
- `checks` 给出需核对的下游项。正文改动应复核角色、语义、字形和同屏布局。地址变化还需核对语音窗口、配乐指令、存档返回点及攻略坐标。未知的项目专用引用交给适配器。预览不证明新译文可通过最终 OP 审计，已知容量超限会单独报错。
- `removed_targets` 列出旧摘要中已不在当前计划内的目标。不会删除旧目录。使用独立空目录生成发行候选。

## 显式绑定外部证据

若脚本依赖额外资料，在对应目标的 `dependencies` 中提供名称和相对计划文件的路径。例如下面是单个目标的可选字段。

```json
{
  "dependencies": {
    "window-rules": "rules/windows.json",
    "speaker-decisions": "review/characters.csv"
  }
}
```

显式指定 `records` 的目标另存映射摘要。即使不同角色说了同一句话，交换两个 ID 时也会重新构建。构建时记录每份资料的 SHA-256。增、删或改变这些依赖时对应目标退回重建。不同目标可分别绑定自己的资料。未声明的外部依赖无法被预测，不能用预览替代项目级失效检查。

## Python 接口

共享库 `pc98_toolkit.targets` 提供 `preview_impact(plan, baseline)`，仅在内存返回报告；`save_impact(plan, baseline, output)` 将报告写入独立文件；`build_targets(plan, output, baseline=baseline)` 在新目录构建。参数使用 `pathlib.Path`。真实项目首次接入时先对比增量与全量的完整文件树。如有差异，停用基线复用并核对来源。
