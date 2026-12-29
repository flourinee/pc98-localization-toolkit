# B8–B15 合成基准与后端选择

本轮对照使用 Windows x64、CPython 3.11.6、GCC 16.2、pybind11 3.0.1 和 Release 单线程内核。只生成合成数据，种子为 98。以下数字仅描述样本。跨提交的时间受后台负载影响，优先看同一次交替测量的结果。

## 如何复测

从干净的代码检出目录执行。Python 分支可以省略两条基准命令中的 `--manifest` 和其参数，跳过原生构建和安装检查。

```sh
python scripts/build_native.py
python scripts/check_native.py
python scripts/benchmark_workflows.py pages binary disc qnt vsp pms8 pms16 --manifest .artifacts/native/package/native-manifest.json --out .artifacts/whole.json
python scripts/benchmark_entries.py fields-16 fields-256 fields-4096 fields-32768 disc-512-64 disc-512-256 disc-512-1024 disc-4096-256 qnt-640-alpha-decode qnt-640-alpha-encode vsp-640-random-decode vsp-640-random-encode pms8-640-random-decode pms16-640-random-encode lzss-4 lzss-32 lzss-1024 --manifest .artifacts/native/package/native-manifest.json --out .artifacts/entries.json
python scripts/benchmark_entries.py terms-512-4096 guide-32-1024-64 guide-256-128-256 fat-12 fat-16 encoding-4096 vm-1000 vm-10000 glyph-64 glyph-1024 archive-1-single archive-1-batch archive-8-single archive-8-batch archive-32-single archive-32-batch --out .artifacts/python-candidates.json
```

`--quick` 只检查一轮。正式报告预热 3 次，公共入口运行 11 次，完整命令各运行 5 次。每轮交替后端次序，样本预先生成。每次命令启动独立解释器，计入读取、发布、报告和退出。核对退出码、标准输出、各文件内容和实际调用的能力。公共入口另测 Python 自耗时。完整命令报告逐次耗时、吞吐量和进程峰值内存。原有 `benchmark_native.py` 的 worker 口径保留。

## 结果

公共入口以 Python 与强制原生各组中位数之和计算倍数。完整命令耗时下降按同一方法汇总。准入门槛为公共入口至少 5 倍、完整命令至少下降 15%，其他代表场景的耗时及峰值内存增长均不超过 10%。保留 Python 路径和旧 API 2 缺少新能力时的自动回退。强制原生缺少能力会报错。

| 场景 | 公共入口倍数 | 完整命令耗时下降 | 自动选择 |
|---|---:|---|---|
| MODE1/2352 | 256 扇区块约 37 倍 | 6 组 inspect 合计 67.8% | 原生 |
| QNT | 解码 77.1，编码 13.6 | 导出 50.9%，无编辑 66.2%，回插 73.7% | 原生 |
| 四平面 VSP | 解码 61.6，编码 507.5 | 导出 31.7%，无编辑 50.8%，回插 61.9% | 原生 |
| PMS16 | 解码 195.7，编码 94.8 | 导出 38.9%，无编辑 57.6%，回插 78.0% | 原生，包含可选 alpha |
| PMS8 | 解码 200.5，编码 97.2 | 导出三轮 6.3%、7.0%、11.3%。首轮完整回插下降 51.6% | Python。回插含两次解码，尚无独立编码选路结论 |
| 重定位 | 9.8 | 联合构建增加 0.5%，存档迁移下降 4.6% | Python |
| 普通差分 | 沿用 API 2 | 三轮下降 13.0%、10.1%、9.1% | Python |
| LZSS 解压 | 逐件 74.8 | 未建立新批量命令 | Python |

- 采样修订为 `af1e76d`、`58e70f2`、`6718eb1`、`e594e65`。主样本有 512 和 4096 扇区、首轨与非零起点次轨、两种 LBN 原点。图像为 320×200、640×400，QNT 覆盖 RGB 与 alpha，VSP 和 PMS 覆盖平色、条纹及随机图。通过自动选择的图像和数据轨组中，最大进程峰值内存增幅小于 5%。C++26 另用严格反射构建复测代表样本。
- B9 对同一页的绑定去重，复用独立读取候选文件时得到的词元。8 页、每页 1024 条记录的四组构建在原 Python 版本为 7.13–12.39 秒，优化后为 1.07–1.67 秒。NE 完全相等时继续校验重定位，不再扫描差异，其他情况保留总数和前 100 段。
- B11 通过 `Archive.rebuild_checked` 合并同包的物理索引，单次回读核对所有条目。合成 DRI 的 1、8、32 项逐件处理分别为 0.089、0.741、2.968 毫秒，整批为 0.088、0.104、0.102 毫秒。
- B12 对术语和别名按字面量进行 Aho–Corasick 匹配，保留重叠词、原序、作用域、例外和独立的说话人规则。正则表达式的模式和词边界语义不适用于这里，未引入 std::regex 或第三方正则依赖。指南按目标首次访问保存决策前缀。4096 行与 512 条术语的筛查中，报告摘要一致，优化后公共入口约 20 毫秒。
- B13 在 4 MiB 合成输入上另做临时单线程原型。4、32、1024 流逐件原生分别为 11.40、13.55、12.66 毫秒，整批为 12.30、12.88、11.78 毫秒。没有稳定的额外收益，未发布批接口。FAT 统计改为单次扫描。
- B14 字形按行比较，编码只在单次调用内缓存最多 256 个成功结果，OP 按首字节筛选并保持原始优先级。保留 Python 解释器和完整事件追踪。位图校验仍需显式选择原生。

## 验收与回退

按分支及修订独立运行[完整检查](development.md)，原生分支同时检查 CTest、安装自检、差分、二进制漂移、事务回退和卸载。报告里的 `used` 应与所测能力一致。设置 `PC98_BACKEND=python` 并启动新进程可恢复已有工作流。按 Git 提交单独撤回选路或内核时，需为对应提交重新构建。
