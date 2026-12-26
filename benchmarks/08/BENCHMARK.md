# CR2C Studio 08 · Camera RAW archive benchmark

**Windows x64 · local test build · 26 December 2026**

[English](#english) · [中文](#中文)

## English

**Already compressed in camera:** total storage fell by **21.96% on Sony**, **22.13% on Nikon**, and **7.75% on Fujifilm** with the default profile. The slower RAF experiment reached **8.13%**, still far short of the strict >20% target. These are totals on locked fixtures, not guarantees for every photo, body, ISO, or recording mode.

### What was measured

| In-camera compressed | Files | Original bytes | 07 general | 08 Balanced | 08 Refine bytes | 08 Refine saved | Mean per file | Files >20% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sony ARW2 | 6 | 159,271,168 | 3.17% | 21.96% | 124,292,888 | **21.9615%** | 20.7576% | 3/6 |
| Nikon NEF | 7 | 232,200,622 | 1.70% | 18.87% | 180,823,395 | **22.1262%** | 22.0295% | 4/7 |
| Fujifilm RAF | 6 | 165,610,240 | 0.83% | 1.41% | 152,773,693 | **7.7511%** | 7.7458% | 0/6 |
| Combined | 19 | 557,082,030 | 1.86% | 14.56% | 457,889,976 | **17.8056%** | 17.1172% | 7/19 |

| Refine · separate strata | Uncompressed files | Uncompressed source → archive B | Uncompressed saved | All files | All source → archive B | All saved |
|---|---:|---:|---:|---:|---:|---:|
| Sony | 6 | 310,391,296 → 143,571,052 | 53.7451% | 12 | 469,662,464 → 267,863,940 | 42.9667% |
| Nikon | 6 | 357,450,688 → 162,485,040 | 54.5434% | 13 | 589,651,310 → 343,308,435 | 41.7777% |
| Fujifilm | 6 | 322,494,400 → 153,486,163 | 52.4066% | 12 | 488,104,640 → 306,259,856 | 37.2553% |
| Combined | 18 | 990,336,384 → 459,542,255 | 53.5974% | 37 | 1,547,418,414 → 917,432,231 | 40.7121% |

The 37-file total is **not** the score on compressed RAWs. Uncompressed 14-bit samples in 16-bit words are much easier to compress. The older 07 mix is a different test.

### Cost, whole archives and checks

| In-camera compressed · Refine | Archive s | Restore s | Archive / restore MB/s | Peak MiB, archive / restore |
|---|---:|---:|---:|---:|
| Sony | 3.365 | 1.045 | 47.335 / 152.406 | 336.926 / 119.051 |
| Nikon | 17.840 | 7.145 | 13.016 / 32.500 | 416.695 / 183.633 |
| Fujifilm | 17.457 | 6.701 | 9.487 / 24.714 | 227.203 / 193.633 |

All 37 files took 81.689 / 32.219 s by the same aggregation. Balanced took 29.988 / 10.182 s at 38.1762% saved. [Full timing and size matrix](./summary.csv) · [Per-run receipts](./runs.csv) · [Direct preview checks](./preview.csv) · [Environment](./environment.json).

- Locked [SHA-256 manifest and public download links](./inputs.csv) from [raw.pixls.us](https://raw.pixls.us/), CC0. Six same-model compressed/uncompressed pairs per brand, plus the earlier D750. Not necessarily the same exposure. Six Sony bodies (7 II, 7R II, 9, 7 III, 7C, 7S III), seven Nikons (D700, D4, D500, D800, D810, D850, D750), six Fujifilm bodies (X-T2, X-Pro2, X-T3, X-T30, X-H1, X-T4). Small engineering set, not population sampling or a blind test.
- Three paired rounds per file, rotating order of 07, Balanced and Refine. No sidecars in this size test. Sum full on-disk file lengths once, including JPEG, sensor packet, metadata, filename, FILETIME and integrity records. Savings = 100 × (1 − Σ archive / Σ source); strict target 5 × Σ archive < 4 × Σ source. No external dictionary. Already lossy camera formats such as ARW2 are recovered as **the original camera file**, not as measurements the camera never saved.
- Windows 11 build 26300, 32 logical CPUs, 24-worker limit, VNNI CLI. Each time is the sum of per-file median wall times over three rounds. Throughput uses original decimal MB for either direction. Archive time includes the built-in independent restoration and checks. Restore is a second standalone invocation, not the gallery loader. Peak = maximum measured CLI process working set, not simultaneous process-tree RSS. A development host with overlapping work, not a dedicated timing rig. Primary matrix measured sensor milestone 6667a6f vs Studio 07, not PyInstaller UI latency. Encoder identities in JSON.
- All **333** outputs independently unpacked, compared byte by byte and by SHA-256 and checked for creation/write times and supported flags. All **666** digiKam 9.2 preview comparisons matched (requests 1280 and 5760; x64 Qt 6.11 PreviewLoadThread, no catalog write). Reference: original JPEG range verified against LibRaw's extracted image, then compared at both requests via digiKam dimensions and RGB hashes. Full camera JPEG, **not** a demosaiced sensor render: observed 5760-request outputs range from 1440×1080 to 8256×5504. No camera preview was downsampled for storage. The probe emitted JasPer memory-limit warnings; decoded RGB checks, not silence, determine pass.
- Final 08 core, [separate conformance run](./conformance.csv): 37 matched RAWs, **49 generated XMP sidecars** using both naming forms, 74 matching previews. Source RAW plus XMP = 1,547,423,012 B, complete archives = 917,441,084 B. Every JPEG+payload body matches all three Refine trials, excluding the variable file record only for the identity check, **not** for size. [Time, collision, corruption and companion tests](./xmp-final.log) · [Publication and interruption tests](./races.log). These check content and selected Windows metadata, not ACLs, alternate streams, volatile access times, or an entire filesystem.

### What changed, and what still costs space

- **Sony:** retain the original ARW2 block extrema, their positions and the encoded difference indices. Predict the packed fields from nearby blocks before entropy coding. Do not decode to rendered values and quantize back. [ARW2 layout reference](https://raw.githubusercontent.com/darktable-org/rawspeed/develop/src/librawspeed/decompressors/SonyArw2Decompressor.cpp).
- **Nikon:** reconstruct the 14-bit lossless Huffman categories and CFA deltas, then recode the integer samples. Replay the original bitstream including padding. [Nikon coding reference](https://raw.githubusercontent.com/darktable-org/rawspeed/develop/src/librawspeed/decompressors/NikonDecompressor.cpp).
- **Fujifilm:** recoding adaptive Rice residuals alone saved 1.41%. Reconstructing X-Trans samples and regenerating the exact IS strips after integer-network prediction saved 7.75%. [Fuji coding reference](https://raw.githubusercontent.com/LibRaw/LibRaw/master/src/decoders/fuji_compressed.cpp). Ordinary Bayer and unpacked X-Trans have their own paths. Unrecognized layouts can fall back to a general wrapper or be rejected. All 37 test inputs used dedicated paths.
- **RAF follow-up:** all six compressed RAFs, three further matched rounds, Refine vs Deep (`archive-max`). Six longer CFA-aligned bands with online binary probability calibration gave **152,144,115 B (8.1312%)**, 629,578 B less. Archive time rose from 16.845 to 35.886 s, restore from 6.497 to 16.582 s. 36 independent restores and 72 preview checks. [Summary](./fuji/summary.csv) · [Runs](./fuji/runs.csv) · [Previews](./fuji/preview.csv). Combined intervention, not separate causal estimates. It stays optional.
- Deep's 152,144,115 B consist of 138,771,377 B of coded sensor payload, 13,349,980 B of unchanged camera JPEG and 22,758 B of everything else. To pass would require another **19,655,924 B** saved. Even eliminating all non-sensor bytes would not suffice. A [JPEG guidance diagnostic](./guidance.csv) on all six files tested a simpler causal predictor, **not** the production network. 36 phase-specific linear regressions, held-out 256 px checkerboard tiles, 431,052 measured samples. Mean absolute error in sensor codes: 61.31 from earlier samples, 62.38 with a mirrored JPEG control, 60.72 with the camera JPEG aligned on training tiles. Four improved, two regressed. This is **not a compression ratio or an archive candidate**. The next question is whether a gated feature on detail regions saves bits after mapping and model overhead.

### Locked regression sets

[Final CLI summary](./regression/summary.csv) · [Runs](./regression/runs.csv) · [Previews](./regression/preview.csv) · [Prior baseline](../../benchmarks/07/BENCHMARK.md). Same ten EOS 5D Mark III files, three rounds, no replacements: 307,496,437 B → **242,609,688 B (21.101626%)** Refine or **245,061,505 B (20.304278%)** Balanced. Mean per image: 21.378038% / 20.615509%. The pre-existing mixed eight: **7/8 accepted** (144,713,271 / 161,795,129 B, 10.557708% saved on successes vs 3.0881% in 07). Leica M9 DNG lacks a suitable preview; all three attempts rejected with no output. This set overlaps the new samples: do not pool totals. Regression seconds in that CSV are **per-image means** of medians.

### Reproduce

With Python 3.12 from the checkout or the bundled `Bench` directory, audit the evidence without downloading photographs:

```powershell
python -B tools/brand_benchmark.py --step audit --out benchmarks/08
python -B tools/brand_benchmark.py --step audit --fuji --out benchmarks/08/fuji
python -B tools/brand_benchmark.py --step conformance --out benchmarks/08
python -B tools/release_benchmark.py --step audit --out benchmarks/08/regression
```

For fresh measurements use a new runs directory, Windows x64, the tested CLI builds and a supported CPU. Set paths in $new / $old to the 08 and 07 CLI. Fetch requires network access. Preview requires rawpy, Pillow and the matching Windows digiKam 9.2 / Qt 6.11 MSVC ABI. Do not run the ABI-specific probe on incompatible builds. The package does not include a RAW corpus or the old engine.

```powershell
python tools/cameras08.py fetch
$env:CR2C_THREADS='24'
python tools/brand_benchmark.py --step run --exe $new --old $old --out runs/brands
python tools/brand_benchmark.py --step preview --out runs/brands
python tools/brand_benchmark.py --step summary --out runs/brands
# Repeat the three commands with --fuji and runs/fuji for the RAF ablation.
python tools/release08_check.py --exe $new --out runs/sidecars
```

## 中文

**分别看机内压缩原片，不用未压缩样本冲高结果。** 默认精调：Sony 6 张 21.9615%，Nikon 7 张 22.1262%，Fuji 6 张 7.7511%。19 张合计 17.8056%，不是每张都过线。另 18 张未压缩样本合计节省 53.5974%。37 张三个品牌合计 40.7121%，混合口径不能代替机内压缩组。

- 清单、机型、耗时、逐张平均与完整字节数见上表及 CSV。清单在跑分前锁定。每个样本三轮轮换顺序对照旧封装、均衡、精调；333 次独立解压逐字节与 SHA-256 一致，666 次 digiKam 预览的尺寸与 RGB 摘要匹配。保留相机实际嵌入的全尺寸 JPEG，不承诺等同于传感器分辨率。计时为开发机实测，含归档时的独立回验；峰值是单个 CLI 进程的工作集，非整机。
- Sony 直接预测 ARW2 码块，Nikon 重建 NEF 的无损 Huffman 差分，Fuji 精确重建 X-Trans 条带。深度模式追加三轮，机内压缩 RAF 达到 8.1312%，比精调少 629,578 B，但归档和还原明显更慢，距严格超过 20% 还差 19,655,924 B。瓶颈在传感器残差，不是文件记录。
- 最终核心另用 37 张样本和 49 份测试边车逐组核对 RAW、XMP、创建时间、修改时间及受支持属性，并核对 74 次直接预览。固定 5D3 十张三轮仍为 21.101626%，均衡为 20.304278%。旧跨品牌八张只接受七张，无合格预览的 DNG 未算成功。
- 另做机内 JPEG 辅助预测诊断：431,052 个留出采样点，因果线性预测误差 61.31，镜像对照 62.38，配准 JPEG 60.72（传感器码值单位）。四张改善、两张变差。不是归档压缩率，未接入默认编解码器。
- 以上是固定样本的工程测试，不是全部相机、拍摄场景或 ISO 的承诺。归档不能代替独立备份。不得将修改过的 JPEG 预览当作可恢复的原始归档。
