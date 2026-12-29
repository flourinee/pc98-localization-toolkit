# Python 工作流与可选 C++26 计算核心

Python 负责命令行、配置、文件和项目适配器。可选扩展在自动模式选择 LZSS 压缩、平面解码、索引图比较、PCM 统计、MODE1/2352、QNT、四平面 VSP 和 PMS16。PMS8 保持显式启用。详见[复测记录](performance-b8-b15.md)。LZSS 解压、位图校验、批量重定位与差异区间比较可在 `native` 模式使用。

## API 2 的二进制处理

批量重定位在绑定中检查整数与布尔类型，C++ 核心再检查范围和重叠。遇到错误时，Python 按原有顺序重验，以保持调用方看到的异常类型和位置。缺少 STRICT_FIELDS 标记的旧 API 2 扩展仍执行 Python 预检。差异扫描按 4096 字节跳过相同页，跨页连续差异仍合为同一区间。

在下文安装目标上运行完整基准可复测这两项。

~~~sh
python scripts/benchmark_native.py --skills-dir .artifacts/accelerated --compare --case diff-sparse --case diff --case diff-dense --case relocate
~~~

下表为 Windows x64、CPython 3.11.6、GNU 14.2.0、pybind11 3.0.1 的一次本地开发构建。各组使用相同输入并检查输出摘要，预热 3 次，公共入口取 11 次中位数，进程时间取前 5 次中位数。单位均为毫秒。

| 样本 | Python 公共入口 | native 公共入口 | Python 进程 | native 进程 |
| --- | ---: | ---: | ---: | ---: |
| 1 MiB 每 64 KiB 改一字节 | 6.044 | 0.326 | 310.983 | 355.424 |
| 1 MiB 每 4 KiB 改一字节 | 69.356 | 1.648 | 338.652 | 256.499 |
| 1 MiB 每 64 字节改一字节 | 76.371 | 12.526 | 462.667 | 420.588 |
| 32768 个双字节重定位字段 | 40.468 | 5.423 | 667.135 | 506.084 |

稀疏样本的进程总耗时仍有回退，启动成本和机器负载都会影响结果。这两项在 auto 模式继续使用 Python。

## 构建、安装与恢复

使用标准的 64 位 CPython 3.11 或 3.13、CMake 3.25+、Ninja、支持 C++26 模式的 GCC，以及与解释器匹配的开发头文件。Windows 先在当前终端启用 MinGW-w64，确保 `g++` 指向目标编译器。更换编译器或 Python ABI 时给 `build_native.py` 指定新的 `--out` 目录。CI 和本地都在构建时单独探测反射。

在已提交的工具链源码根目录、已安装普通依赖的虚拟环境中执行以下命令。示例使用仓库内忽略的本地目标，便于验证。

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --target .artifacts/accelerated --native-manifest .artifacts/native/package/native-manifest.json
python scripts/install.py verify --target .artifacts/accelerated
python scripts/benchmark_native.py --skills-dir .artifacts/accelerated --compare --quick
```

- 运行安装目标内的命令才能使用该扩展。源码树的 Skill 继续使用纯 Python。空目录、空格和中文路径都支持。只信任自己构建或已单独核验的本地二进制，清单内的哈希用于验证一致性。构建输出仅限当前平台和 Python ABI。
- `PC98_BACKEND=auto` 是默认值。用新进程设置 `PC98_BACKEND=python` 即可临时关闭加速，`native` 用于强制验证所请求的能力，缺少所需模块会报错。卸载某个扩展前先退出已加载它的进程，使用相同安装范围重跑安装命令并省略 `--native-manifest`。可先加 `--dry-run` 查看 `remove_native`。
- 安装时检查工具链提交和所选 Skill 的文件清单。Git 跟踪的更改未提交、清单与源码版本不一致或出现未跟踪的安装输入时，先核对源码再重新构建。无 Git 元数据的发布源码需要与之配套、可验证的 `SOURCE_MANIFEST.json`。普通安装方式不受影响。

## 0.4.0 静态反射实验

此分支在 CMake 探针通过后，将 GCC 的 `-freflection` 用于绑定模块。编译期枚举
`Lzss` 和 `Field` 的非静态成员，生成 Python 元组解码与字段名元数据。
`LZSS_FIELDS` 和 `RELOCATION_FIELDS` 由差分测试对照 Python 期望顺序。缺少
`<meta>` 时继续使用显式解析器，此时构建清单的 `reflection` 为 false。
核查反射路径时应确认 `reflection=true` 后再运行差分测试，Clang 覆盖报告
只能证明实际编译的路径。已用 GCC 16.2 和 CPython 3.13 验证静态反射构建。

### 独立核验反射与条件覆盖

反射验收使用全新构建目录，避免编译器探针和上次运行的计数器混用。需要与 GCC
同一版本的 gcov，以及 Ninja、CMake、CPython 开发头文件和本组件锁定的 pybind11。
以下命令在源码根目录、Linux x64、GCC 16.2、CPython 3.13 上验证。

~~~sh
mkdir -p .artifacts
build=$(mktemp -d "$PWD/.artifacts/reflection.XXXXXXXX")
CXX=g++-16 cmake -S components/pc98-native -B "$build" -G Ninja \
    -DPC98_REQUIRE_REFLECTION=ON -DCMAKE_BUILD_TYPE=Debug \
    -DPython_EXECUTABLE="$(command -v python3)" \
    -Dpybind11_DIR="$(python3 -m pybind11 --cmakedir)" \
    -DCMAKE_CXX_FLAGS="--coverage -fcondition-coverage"
cmake --build "$build" --parallel 4
ctest --test-dir "$build" --no-tests=error --output-on-failure
(cd "$build" && gcov-16 -b -c --conditions CMakeFiles/_pc98_native.dir/bindings.cpp.gcno)
grep -E 'condition outcomes|branch.*taken 0' "$build/reflected.hpp.gcov"
~~~

启用 PC98_REQUIRE_REFLECTION 后，缺少反射或禁用 Python 扩展会导致配置失败。
CTest 必须列出 core 和 reflected_parameters 两项。后者加载刚编译的扩展，
对照两个结构体的字段名和顺序，分别调用正常、缺一项、多一项的参数元组，
再逐个替换 9 个 LZSS 和 5 个重定位字段的类型，检查错误传播。

在上述环境中，反射头的行计数包括两次模板实例化，18/18 行执行，两个参数长度判断
各覆盖真、假两种结果（gcov 条件 4/4）。gcov 的控制流图另报告 64 条边，其中
48 条实际走到，16 条未走到的边在报告中标记为 (throw)。复核时保留全部边，
条件覆盖与异常边覆盖分开记录。该头的条件覆盖不能代表整个扩展达到所有异常边覆盖。

另用 Debian Clang 23.1.8、libstdc++ 16 分别检查默认、-freflection 和
-Xclang -freflection 的 C++26 探针，均不能编译所需的反射表达式。运行
python3 scripts/coverage_native.py --suffix=-23 时，JSON 的 pc98_build 记录
实际编译器、是否走反射路径和必测单元。所有头文件均传入 LLVM。启用反射时还强制
核对 reflected.hpp 存在覆盖记录。回退模式验证八个 .cpp，Clang 实测 545/545 行、
256/256 源码分支。该结果仅适用于显式元组解析路径。七组差分测试另按上面的发布
构建步骤检查。

## 0.4.0 批量写入与差异审计

扩展 API 升为 2。使用旧二进制时请重新构建、安装并校验。Python 调用者通过
`pc98_toolkit.native.relocate_fields(data, fields)` 一次写入已计算的地址。
字段按偏移升序给出 `(offset, width, value, signed, big_endian)`；宽度是 1、2 或 4 字节。
拒绝重叠、截断、负偏移与越界值。地址意义和跳转目标验证仍由引擎适配器负责。
`pc98_toolkit.binary.difference_runs` 可批量查找连续差异并保留跨页、尾部长短变化和基址。
使用 `--case relocate --case diff` 可单独比较两项基准，默认仍使用 Python。

在 Linux 使用带有开发头文件的 CPython、pybind11、CMake、Ninja、Clang 和同版本
LLVM 工具。执行 `python scripts/coverage_native.py --suffix=-19`（无版本后缀时省略该参数）。
命令在临时目录重新编译，合并 CTest、强制原生差分测试的 LLVM 插桩结果，并在
`.artifacts/native/llvm-coverage.json` 保存行和分支详情。任一 C++ 编译单元缺失、
覆盖项为空、行或分支漏测均失败。安装及回滚另跑 `scripts/check_native.py`。

## 0.3.0 性能与选择

Windows x64、CPython 3.11.6、MinGW-w64 GCC 14.2.0 Release、pybind11 3.0.1。下表为提交 `764bfb2` 的合成基准，启动两种后端交替测量，丢弃前三轮。取 11 次内核调用及前 5 次有效进程耗时的中位数。进程耗时包括解释器、输入准备、模块加载、结果摘要及退出。

| 样本 | Python 调用 ms | C++26 调用 ms | 进程总耗时下降 |
|---|---:|---:|---:|
| LZSS 压缩 128 KiB | 110.42 | 0.93 | 47.5% |
| LZSS 解压 128 KiB | 27.19 | 0.43 | 19.0% |
| 四平面解码 32 次 | 268.04 | 1.50 | 64.7% |
| 索引图比较 32 次 | 4189.11 | 12.33 | 96.4% |
| 双声道 PCM16，180 秒 | 6590.40 | 68.53 | 96.4% |
| 1024 字槽模板校验 | 3.59 | 1.91 | −12.0% |

六项结果摘要一致。提交 `8eab181`、`5bc3679` 和 `764bfb2` 的 LZSS 解压进程耗时分别下降 9.0%、14.4% 和 19.0%，中位数低于 15%。位图校验采用逐行掩码及 `int.bit_count()` 后，三轮原生内核加速均低于 5 倍。自动模式对这两项使用 Python。执行 `python scripts/check_native.py --benchmark .artifacts/native/benchmark.json` 复测。

部署验收和 `install.py verify` 核对扩展哈希、实际能力及已知答案。普通进程首次加载检查平台、ABI、模块位置和公开 API 版本。安装回执记录提交及文件哈希。

B7 通过 `python scripts/profile_candidates.py` 测得以下合成样本。耗时为独立计时中位数，占比为 cProfile 函数自身时间占比。扫描和执行使用仓库合成夹具，结论仅适用于该负载。

| 候选 | 单次耗时 | 主要观察和下一步 |
|---|---:|---|
| 静态 VM | 0.081 ms | `execute` 自身约 20%，包括事件记录。先用长轨迹区分调度与报告开销，保留动态 JSON 规则 |
| NE | 0.085 ms | `_suffix` 约 6%，保留 Python 严格解码 |
| FAT16 | 9.71 ms | 簇链低于 1%，`get_fat` 约 27%。可先合并空闲和孤立簇统计的重复扫描 |
| 二进制差分 | 85.35 ms | 1 MiB 每 4096 字节变化一处，`difference_runs` 自身约 75%。0.3.0 已按 4 KiB 分块跳过相同页 |

## 1. 设计目标与原定批次

Python 继续作为工具链入口。14 个 Skill 共享一个可选的 C++26 计算核心，每项算法保留可独立运行的 Python 实现，作为兼容路径和差分测试基准。

| 层次 | 职责 |
|---|---|
| Python Skill 与 CLI | 读取配置和文件、加载游戏适配器、编排工作流、执行审计和发布，维护现有命令与报告格式 |
| Python 共享运行库 | 按算法选择后端，保持现有函数签名和异常语义 |
| 私有 pybind11 扩展 | 按文件、帧或数据块传递缓冲区，处理生命周期、GIL 和异常转换 |
| C++26 静态库 | 在内存中执行压缩、显存解码、像素比较、PCM 统计和字库校验。核心独立于 Python API 和游戏项目路径 |

先用 LZSS 验证双后端，再迁移显存和图像比较。音频与字库按实测收益分别放行。每批单独提交和验收，任何一批都可以停在 Python 版本。保留 14 个 Skill、平面安装目录、现有 Python 导入路径、CLI、配置、报告和游戏文件格式。

| 批次 | 可独立验收的交付物 | 依赖 | 预计工程人日 |
|---|---|---|---:|
| B0 | 固定样本、参考结果、性能基线 | 无 | 2–3 |
| B1 | C++26 核心构建、绑定、后端选择、测试部署 | B0 | 3–5 |
| B2 | LZSS 解压与压缩，分两次提交 | B1 | 4–6 |
| B3 | 可选二进制安装、验证、卸载、回滚 | B2 | 3–5 |
| B4 | 四平面解码、索引及可见颜色比较 | B3 | 3–5 |
| B5 | 分块 PCM 统计 | B3，基线达标 | 2–3 |
| B6 | 1bpp 字库验证，按需增加批量写入 | B3，基线达标 | 3–5 |
| B7 | VM、NE、磁盘等剩余模块的性能评估 | B4–B6 各有结论 | 1–2 |

按一名开发者估算，首个可安装试点 B0–B3 约 12–19 人日，全部候选进入实施时共 21–34 人日。估算含测试和文档，未计入等待真实游戏样本、外部评审或 B7 后续开发。B4–B6 共用基础设施，彼此不依赖。

## 2. B0 基准设计与扩展验证范围

`scripts/benchmark_native.py` 以独立进程选择后端。默认使用固定种子 98 生成合成输入。记录 Git 提交与脏状态、系统、CPU、Python、编译器、构建类型、实际后端、输入哈希、原始计时、输出摘要和峰值内存。结果存放在 `.artifacts/native/`，小型固定向量和预期结果进入 Git。禁止把项目游戏原始文件放入测试包。下表是后续验证矩阵，当前自动化覆盖上文列出的主样本和快速模式。

| 对照组 | 输入与测量边界 |
|---|---|
| LZSS | 4 KiB、128 KiB、1 MiB 的随机、全零、周期和混合流。压缩和解压分开测，另测 CLI 读写 |
| 图像 | 640×400 单帧和 32 帧批处理。分别测解码、整帧比较及带预览和关闭预览的完整命令 |
| PCM | 1 秒和 180 秒的 44.1 kHz 双声道 PCM16。分开记录采样统计、WAV 扫描和含外部解码的总耗时 |
| 字库 | 固定字体夹具，分别选 64、1024 个有效字槽和全部可用槽。分开测字模处理、模板保护检查和完整构建 |

同机同输入比较 Release 构建与 Python。内核预热 3 次，交替测量两端各 11 次，计入绑定及数据转换。完整命令使用新进程各跑 5 次，包含启动和 I/O。报告中位数、最慢值及峰值内存，内核另报吞吐量。计时前核对结果，计时区间排除样本生成。固定主测机为 Windows x64、CPython 3.11，其他 CI 主机只做正确性和性能趋势记录。

**建议的放行条件**（待 B0 固定后沿用）

- B2 用作试点。其余候选先测热点占比，代表性批处理低于 20% 时暂缓，记录占比和瓶颈。先测可复用的现有库或 Python 优化，把最快的等价实现作为基线。
- 按内核单独放行。主样本分别取 128 KiB 混合流、32 帧混合变化、180 秒 WAV 和 1024 槽模板校验。中位加速至少 5 倍，对应完整批处理总耗时下降至少 15%，其他代表性任务耗时和峰值内存各不得增加超过 10%。接近阈值时完整重跑两轮，三轮取中位数。
- 任何结果偏差、崩溃或越界都阻止启用。仅性能未达标时保留 Python 默认路径，记录结果，停止扩大迁移范围。若 B2 两个内核均未达标，先在 B1 测试部署上试验 B4 解码，至少一个内核达标后再投入 B3。

## 3. B1–B3 打通首个可安装版本

### B1 共享计算库

1. 新建 `components/pc98-native/`，按现有 `source_components` 契约登记在 `toolkit.json`，附项目自研来源说明 `UPSTREAM.json` 和 GPL-2.0-only 的 `LICENSE`。CMake 构建 C++26 静态库，CTest 直接测试核心，pybind11 将其链接到私有扩展 `_pc98_native`。构建依赖单独锁定，普通安装不需要编译器。产物只写入构建目录。
2. 新增 `pc98_toolkit.native` 负责选择后端。按部署目录加载同包扩展并核对 API 版本，能力清单由安装和巡检核对。保留各脚本现有公开函数及纯 Python 参考实现。独立 codec 仅在同级 runtime 存在时接入，禁止误用其他部署的扩展。未安装 runtime 仍可独立运行 Python 自检。
3. 新增进程级 `PC98_BACKEND=python|native|auto`。默认 auto 在没有兼容扩展或对应能力时使用 Python，仅选择已放行能力。python 完全跳过扩展加载。native 强制已接入的调用使用扩展，缺失即报错，用于差分测试。未知值报错。损坏、依赖加载失败和计算异常一律显式失败，禁止静默重试。诊断与基准单独记录实际后端，保持业务 JSON 原样。
4. 绑定接收连续只读字节，C++ 以有界视图读取并返回拥有独立生命周期的结果。对可变缓冲区先做快照再释放 GIL。校验长度、整数范围与乘法溢出，禁止异常跨越绑定边界。参数和输入错误映射回现有 Python 异常，内部错误保留失败信息。首版不引入 SIMD、线程池或独立常驻服务。
5. 将 Python 源和扩展组合到临时平面部署，用独立解释器验证导入位置、缺失能力、错误版本、损坏文件和强制模式。此阶段只测接口握手与加载，B2 接入第一个业务函数。禁止向源码 skills 目录复制二进制。

**构建边界**。默认分支 `cpp20` 仅要求 C++20；试验分支 `main` 为核心、绑定和原生测试目标要求 C++26，禁止自动降级。原生构建在配置阶段试编译实际使用的语言和标准库特性，失败时报告工具链版本与缺失特性。纯 Python 安装和测试不触发 CMake。`main` 上的静态反射单独探测，B1–B6 可在缺少反射的 C++26 工具链上构建。

### B2 LZSS 试点

- **B2a 解压**。保持 `decompress(src, size, p)`。复用 `Params` 和预设，覆盖三种位置模式、两种标志位序、两种长度半字节布局、偏移、窗口初值和填充值。逐字节处理重叠复制与回绕。到达目标长度立即停止，输入不足保持现有错误。不得仅凭声明长度预分配任意大小内存。
- **B2b 压缩**。保持 `compress(data, p)`。对齐哈希前缀、最近 64 个候选的逆序搜索、等长匹配取舍、环形窗口更新和最后一组标志位。首版冻结输出字节，压缩率改进另行评审。
- **验收**。在现有 selftest、`tests/test_artifact_boundaries.py` 基础上补固定向量和确定性随机差分。覆盖空流、尾组不足 8 个 token、截断、连续重复、跨窗口、最终匹配超出目标长度和非法参数。比较两端压缩字节并完成 Python/C++ 四种编解码组合。原有 Python 实现若暴露缺陷，先单独修复并重新冻结参考结果。

### B3 安装与分发

- 首发支持现有 CI 的 Windows、Linux x64 与标准 CPython 3.11、3.13 四个组合，按解释器 ABI 分包。每个包只含扩展与清单，记录源码提交、工具链、平台、ABI、接口版本、能力、文件名和 SHA-256。每个安装目录对应一个目标 ABI，其他解释器使用 Python。保留纯源码发行和现有 Python 支持范围。
- 给 `scripts/install.py` 增加可选 `--native-manifest FILE`。只接收本地可信构建或已核对发布校验值的包。校验清单与干净源码提交、当前解释器、平台和文件哈希匹配，拒绝越界路径、链接和额外载荷。无法证明源码版本一致时拒绝原生安装，普通源码安装不受影响。独装 codec 且显式指定扩展时一并选入 runtime。
- 在计算 `updated_components` **之前**合并预期文件清单。把扩展与元数据置于暂存区的 `pc98-runtime/pc98_toolkit/`，子进程执行加载与已启用内核的已知答案测试，进程退出后再替换。沿用 receipt v2 的源码提交与逐文件哈希、漂移检查及事务回滚。相同输入二次安装应无更新，dry-run 显示是否移除扩展。
- 不带参数重新安装同一组 Skill 时恢复纯 Python。若 runtime 仅因独装 codec 的扩展而存在，保留受管的纯 Python runtime 目录至卸载，遵守现有禁止更新时移除资源的规则。Windows 文件占用时停止并回滚，提示退出占用进程。验证篡改、断点失败、路径含空格和中文、升级、降级、卸载及收据恢复。
- 更新源码收集与验证规则，覆盖 C++ 文本、CMake 文件、来源和许可，排除原生构建产物。验证源码包可独立重建，发布二进制时提供匹配的源码提交、构建说明、依赖与许可。仅在发行或发行工具验证时生成源码 ZIP。

## 4. B4–B7 按工作负载扩展

### B4 图像与显存

1. 将 `compare_vram.decode` 的四平面转换迁入内核。输入严格为 4 × 0x8000 字节，行跨度 80，每字节高位先行，按平面编号组成颜色索引，输出 256000 字节。测试四角、跨字节、单平面及仅尾部填充变化。
2. 在 `indexed_compare.compare_frames` 接入一次遍历，同时比较索引和经调色板、透明索引映射的 RGBA，避免构建两份整帧元组列表。保持通用 `pixel_difference` 的 Python 调用兼容。两个入口共享结果，PNG、哈希、原始调色板和文件比较继续由 Python 负责。
3. 验证相同画面、全帧变化、单像素、索引不同但同色、仅未使用色变化、透明色变化和尺寸错误。逐项对齐差异数、闭区间边框、空边框、原始 VRAM 与可见画面判定。分别验收解码和比较。

### B5 音频

保留 `scan_wav` 的 wave 读取、帧完整性检查、FFmpeg 调度和报告。C++ 每块返回样本数、非零数、满幅数、峰值和精确平方和。8 位无符号减 128，其余按小端有符号解析，24 位正确扩符号。32 位最小值先扩宽再取绝对值。平方和用高低两个 64 位部分累加，绑定合并为 Python 整数，跨块求和及最终 RMS 保留原公式。

验收 8/16/24/32 位、单双声道、静音、极值、截断及空文件。用 1、65536、1048576 帧分块验证结果完全一致。用四个连续的 32 位最小样本验证平方和恰为 `2^64`，覆盖低位进位。另测长时间满幅输入，禁止整数溢出或一次性加载整轨。此内核无需引入 Boost。

### B6 字库

`verify_bmp` 的两种实现都按逻辑墨色比较，反色调色板先统一极性，忽略末字节未用位。Python 解析 BMP、布局和字槽，C++ 接收位图、方向、行跨度、黑色位值与矩形列表，用位掩码表示允许修改的并集。按输入顺序返回空字形位置、总变化数和越界变化数。无模板时跳过差分。字符映射、字体来源、字形渲染和写盘继续交给现有代码。

验证正负高度、反色、行填充、非字节对齐、重叠字槽、空字形以及边界外一位变化。使用现有 WQY 和 BoutiqueBitmap9x9 夹具核对报告。只有批量写入单独满足 B0 条件才接入写路径，要求成品 BMP 逐字节相同。画布复用前先验证独立 Skill 部署。

### B7 决定停止点

分别测量静态 VM 指令分派、NE 字符串扫描、FAT 簇遍历和二进制差分，记录总耗时、热点占比、可替代方案和结论。达到 B0 条件才另开独立提案。翻译策略、项目适配器、磁盘写入策略、发布审计和模拟器控制继续使用现有实现。

VM 评估保留运行时加载 JSON 规则和 `create_adapter(profile, file_entry)` 的能力。新增游戏或修改规则无需重编译。若后续立项，C++26 静态反射仅作为独立实验，用于编译期已知的指令字段描述、编解码和调试信息。先验证反射与字段遍历能否编译，再对照 Python 检查规则匹配顺序、原始字节回写、`UNKNOWN` 传播和事件顺序。执行语义仍由已验证的游戏规则提供。

## 5. 每批合并、发布与回退

- **Python 流水线**。统一发现 `tests/` 中的测试，要求执行数大于零且零失败、零跳过。原生检查由独立作业执行。

  ```sh
  python scripts/check_quality.py
  python scripts/check.py --coverage --report .artifacts/checks/report.json
  python -m pip check
  python scripts/run_example.py --out .artifacts/example
  ```

- **新增流水线**。四个目标组合运行 Release 构建、CTest、强制双后端差分、自动选择及临时部署冒烟测试。Linux 另跑带 ASan/UBSan 的 C++ 边界测试。每个被测能力都要证明实际执行过 C++。在 B3 之后额外执行安装与卸载回归。保存差分失败种子与性能报告。
- **放行记录**。按批次保存提交、环境、样本、差分结果、内核加速、进程耗时、内存变化与自动启用清单。先在强制模式验证，再按门槛调整自动选择。
- **回退演练**。先用新进程设置 `PC98_BACKEND=python` 重跑同一输入并确认恢复。停止分发问题构建，撤回该能力的 auto 放行提交，按原安装范围重装并验证 receipt。隔离受影响的派生产物，从不可变原件重新生成和校验。源码通过 Git 回退，禁止长期备份或直接修改安装副本。
