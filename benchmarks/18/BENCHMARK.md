# Rawfold v0.1.0 · Build 18

[中文](#中文) · [Inputs and SHA-256](../10/inputs.csv) · [Three paired rounds](../cr3-jpeg/phase/runs.csv) · [Reproduce](../cr3-jpeg/README.md#reproduce)

## Canon CR3 · Maximum

**27 of 27 files archived, 70,184,770 bytes saved.** Each number below counts a complete, independently restorable archive with a full-size camera preview and file information. The fixed corpus contains no XMP sidecars. Savings use total bytes, not the mean of file percentages.

| Camera and recording mode | Files | Original bytes | Archive bytes | Saved |
|---|---:|---:|---:|---:|
| EOS R series · RAW | 14 | 458,123,526 | 411,372,694 | 10.20% |
| EOS R series · C-RAW | 11 | 183,839,365 | 165,542,574 | 9.95% |
| EOS 90D · RAW | 1 | 35,391,595 | 32,090,538 | 9.33% |
| EOS 90D · C-RAW | 1 | 19,512,658 | 17,676,568 | 9.41% |
| **All CR3** | **27** | **696,867,144** | **626,682,374** | **10.07%** |

![Complete archive savings by model](../../docs/cr3-18.svg)

**Compare like with like.** On the same 23 JPEG-bearing files (571,508,452 bytes), [generic storage](../10/BENCHMARK.md) saved 0.85%, [earlier CRX](../cr3/README.md) saved 9.41% and the Build 18 model saved 10.47%. The four R5 Mark II and R8 HDR files previously rejected are now included: 125,358,692 → 114,992,044 bytes. Their full-resolution HEVC previews are wrapped in HEIC without transcoding. This is not a 20% result.

**Measurement.** The [phase study](../cr3-jpeg/README.md) tested the codec shipped in Build 18 before the final input guards. In three paired rounds, 81/81 candidate restores matched the originals byte for byte, SHA-256, timestamps and supported attributes. digiKam 9.2 decoded every candidate at two requested sizes in round one; the following rounds reused those results only on matching data. The four HDR previews decoded at 8192 × 5464 or 6000 × 4000. C-RAW is restored as recorded, not converted to or from RAW.

| Windows x64 · VNNI | Time | Original MB/s | Peak working set |
|---|---:|---:|---:|
| Archive including recovery proof | 190.04 s | 3.67 | 466.23 MiB |
| Separate restore | 60.04 s | 11.61 | 397.75 MiB |

Times sum per-file medians over three rounds. Memory is the peak for an individual CLI process, not the process tree. The [host](../cr3-jpeg/phase/environment.json) was shared. These are not independent speed rankings or fresh timings of each package. [Full summary](../cr3-jpeg/phase/summary.csv) · [Archive breakdown](../cr3-jpeg/parts.csv)

**Historical results** (different encoders and files; do not add the CR3 sets together): [Canon CR2 and generic CR3](../10/BENCHMARK.md) · [Sony, Nikon and Fujifilm](../08/BENCHMARK.md) · [5D Mark III](../08/regression/summary.csv). For offline checks, run `python -B tools/cr3_jpeg_audit.py` and `python -B tools/benchmark_figures.py` from the repository root or the portable package’s `Bench` directory. They read saved evidence; they do not process photos.

## 中文

**高压缩档：原清单 27 张全部归档，节省 70,184,770 字节（10.07%）。** EOS R 系列 25 张，90D 两张；15 张 RAW 和 12 张 C-RAW 分别节省 10.14% 和 9.90%。逐张计入原尺寸预览、还原数据和文件信息，按总字节数计算，不含另测的 XMP。未达到 20%。

![按机型和记录模式划分的完整归档节省率](../../docs/cr3-18-zh.svg)

在相同的 23 张带 JPEG 的样本上，通用封装、前一版 CRX 和 Build 18 的节省率分别为 0.85%、9.41% 和 10.47%。此前未能归档的 R5 Mark II、R8 共 4 张 HDR 也纳入总量，机内 HEVC 瓦片直接封装为 HEIC，不转码。不会把 RAW 转成 C-RAW。

[发布前的三轮配对](../cr3-jpeg/README.md#中文)中，候选编码器独立还原 81 次，逐字节、SHA-256、文件时间和支持的属性全部通过。首轮每张在 digiKam 实测两种请求尺寸，后两轮仅在数据摘要匹配时复用。归档含回读共 190.04 秒，另行还原 60.04 秒，按每张三轮耗时中位数相加；内存为单进程峰值。当时主机有并发负载，不能据此比较不同软件包的速度。旧版其他品牌及 CR2 数据见上方历史链接。
