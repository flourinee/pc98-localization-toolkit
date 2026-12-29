# 一次登记多个产物

从现有的 v2 项目清单开始。沿用旧版单项命令时，路径仍然相对于当前工作目录。批次 JSON 中的文件路径相对于批次文件本身。

```json
{
  "artifacts": [
    {"role":"page01", "path":"generated/P0001.MAP", "sources":["script"]},
    {"role":"script", "path":"original/ADISK.DAT"}
  ]
}
```

在源码根目录运行。示例中的清单和产物须由项目提供。

```sh
python skills/build-pc98-release/scripts/project_manifest.py add-artifacts --manifest work/project.json --batch work/batch.json
python skills/build-pc98-release/scripts/project_manifest.py verify --manifest work/project.json --report work/verification.json
```

- 每个角色在批次中只能出现一次。来源可以是已有角色，也可以在本次批次稍后声明。不同角色可复用同一文件，但各自保留来源关系。登记只增改产物，不删除角色、不代替阶段验收。
- 输入先组成候选图。依赖成环、来源不明、批次所依赖的旧输入失效、文件改变或清单并发更新都会阻止写入。未被本批依赖的失效记录保留原有标记逻辑。
- 批次内对同一解析路径复用文件摘要。写入前在清单锁内检查输入路径、文件身份、大小及时间戳；这项检查不能保证外部写入者不会在最后时刻改写。发布前应固定构建输入，另行执行完整 `verify --require-complete`。该命令重新读取实际文件，不继承登记时的摘要。OP 报告和消费者检测按原规则执行。
- 可选的 `--report` 仅写入新文件，避免覆盖现有清单和产物。检查通过但仍有未完成的阶段时，`ok` 与 `ready` 的含义不同。普通 `verify` 可用于检查进行中的工作。正式发行使用 `--require-complete`。
- Python 调用 `project_manifest.add_artifacts(data, manifest, records)` 在检查成功后才更新内存对象，记录中的路径相对于进程工作目录。写盘并发保护由 CLI 的清单版本比较和原子替换负责。
