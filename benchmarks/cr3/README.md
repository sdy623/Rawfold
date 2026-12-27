# Canon CR3 · earlier development codecs

[中文](#中文) · [Input manifest](../10/inputs.csv) · [Recording modes](../10/modes.csv) · [Packet format](../../FORMAT-LAB.md)

**Historical comparison.** For the released JPEG-assisted codec and the four HDR files, see [Build 18](../18/BENCHMARK.md). A new decoder is required to restore CRX packets. Do not discard an original on the strength of its JPEG preview.

## Storage

Both studies used every CR3 in the existing Canon set. The 27 files total **696,867,144 bytes**. The same 23 were accepted in each configuration. The two EOS R5 Mark II files and two EOS R8 files lacked a qualifying embedded JPEG; the encoder refused them, without writing archives. No downsampling or substitute JPEG. Each successful input is counted once, with the entire archive including its original camera JPEG and recovery metadata.

| Recording | Accepted / attempted | Original bytes | Build 17 | Standard | High | High saved |
|---|---:|---:|---:|---:|---:|---:|
| RAW | 13 / 15 | 410,291,263 | 408,147,121 | 382,214,529 | 369,477,701 | 9.95% |
| C-RAW | 10 / 12 | 161,217,189 | 158,484,301 | 152,563,066 | 148,257,142 | 8.04% |
| **Total** | **23 / 27** | **571,508,452** | **566,631,422** | **534,777,595** | **517,734,843** | **9.41%** |

![Whole-archive savings on the 23 accepted CR3s](savings.svg)

Counting the four untouched originals at full size gives **643,093,535 bytes** occupied with High, or **7.72%** saved across the whole list. Those four are not archives. No file was substituted. Results are not a forecast for other scenes, cameras, firmware or recording modes.

### What changed

- **RAW:** recover every signed sample in both CRX tracks, including coded margins. Interleave the four planes without clipping. Standard uses fitted linear predictors; High uses the integer neural predictor and binary rANS. The decoder recreates the exact original runs, Rice codes, edge padding and box layout.
- **C-RAW:** keep the camera's quantization and code the recorded wavelet coefficients, not an image after inverse wavelet synthesis. The first spatial model yielded 152,563,066 bytes for the ten accepted C-RAWs. Conditioning the detail bands on the corresponding plane-1 neighbourhood saved another **4,305,924 bytes** in High. RAW is never converted into C-RAW.
- **Remaining gap:** strict 20% would require at most 457,206,761 bytes for these 23 files. High still needs **60,528,082 more bytes** of reduction. The verbatim previews alone occupy 63,611,364 bytes and cannot be dropped. For the next iteration, measure whether camera-JPEG features can predict sensor residuals out of sample. That is a research question, not a claimed saving.

Format references: [Canon CR3 container notes](https://github.com/lclevy/canon_cr3) and [LibRaw's CRX decoder](https://github.com/LibRaw/LibRaw/blob/master/src/decoders/crx.cpp). Rawfold does not call either at runtime.

### Diagnostic experiments, not archive sizes

The [first ablation](cross.csv) tested sign context alone, collocated magnitude and five-point support. The [second](ratio.csv) added two relative-strength contexts. These are actual binary rANS block lengths **only** for detail bands of planes 0, 2 and 3 on both tracks. They exclude the reference plane, LL, directory, preview and shell. The 12 C-RAWs include the two without qualifying previews. Relative magnitude and polarity contexts reduced the 12-file subtotal from 99,964,302 to 94,964,240 bytes. On the ten archivable inputs the delta is 84,667,228 − 80,361,304 = 4,305,924 bytes, matching the change in the complete archives. This is tuning on the benchmark set, not a held-out accuracy claim.

On all 15 RAW main tracks, [60 plane histograms](stats.csv) gave a minimum empirical marginal entropy of 2.99697 bits for the bottom three sample bits. A simple histogram of those bits alone has little headroom. This does not measure conditional entropy with image context. The last diagnostic column is 6 minus the empirical entropy of the low six bits conditional on the high bits of the same sample, not a predicted compression gain.

## Protocol

Two alternating paired experiments, three rounds per input per variant. [First](first.csv): Build 17 High vs initial CRX High with independent wavelet planes. [Profiles](profiles.csv): final Standard vs final High with cross-plane modelling. The same executable runs both profiles. Compare times **within** a study: this was a shared Windows 11 x64 workstation (32 logical processors, VNNI, Zig 0.13.0, Python 3.12.10), not an idle timing rig.

The CLI reopens the staged archive and verifies before saving. The benchmark additionally starts a separate unpack process in an isolated working directory, compares the original and restored bytes and SHA-256, and checks creation time, modification time and supported attributes. Camera JPEG bytes must match their source segment. The digiKam 9.2 preview path is tested at requests 1280 and 16384 against the [frozen reference RGB digests](../10/preview.csv); the larger result must match the recorded full dimensions. Archive body and JPEG hashes must be stable across rounds. File access times can change on reads; whole-archive hashes need not be identical across repeats.

Times sum per-file medians and include process startup. Archive time includes the built-in check, not the separate benchmark unpack. MB/s uses decimal original bytes. Peak MiB is the largest **individual CLI process** peak working set, not the aggregate of the process tree. Throughput is not a guaranteed speed.

| Study / variant | Mean saved per file | Archive s | MB/s | Peak MiB | Restore s | MB/s | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| First · Build 17 | 1.06% | 23.93 | 23.88 | 161.2 | 4.13 | 138.23 | 122.9 |
| First · CRX before guidance | 7.98% | 55.07 | 10.38 | 404.8 | 24.21 | 23.61 | 380.0 |
| Profiles · Standard | 6.23% | 31.58 | 18.10 | 407.8 | 8.53 | 67.01 | 362.3 |
| Profiles · High | 9.16% | 60.25 | 9.49 | 403.1 | 25.20 | 22.68 | 362.1 |

The two studies produced 276 verified restores and 552 matching preview checks. The remaining 48 attempts were explicit refusals of the same four inputs. No refusal contributes to the timing or mean-savings rows. The two profiles use more memory and time than the old generic wrapper. For this batch Standard restored nearly three times as fast as High.

## Reproduce

Follow the [build instructions](../../docs/BUILD.md#canon-cr3). On Windows use fresh run directories, the unmodified public samples and matching digiKam. The examples assume the current machine supports VNNI. For the first comparison use the original Build 17 VNNI executable and the initial CRX implementation (checkpoint `ce00450`; the benchmark binary predates the extra write-budget check). The second comparison uses `0041ad4`.

```powershell
# Offline: validate recorded trials, not a fresh run
python -B tools/cr3_audit.py
# Live: audit all inputs before using them
python -B tools/cr3_bench.py --samples samples/canon10 --audit
$exe = 'build/cr3guided/windows-vnni/cr2c-lab.exe'
python -B tools/cr3_bench.py --samples samples/canon10 --baseline $exe --baseline-mode archive-balanced --exe $exe --mode archive --out runs/Cr3Profiles
# Replace OLD.exe with the reference executable
python -B tools/cr3_test.py --samples samples/canon10 --baseline OLD.exe --exe $exe --mode archive --craw --decoder build/cr3guided/windows/cr2c-lab.exe --out runs/Cr3Test
# Standalone C++ syntax and corruption checks
zig c++ -std=c++20 -O3 -Ilab/src tools/cr3_syntax.cpp -o build/cr3guided/syntax.exe
$files = Import-Csv benchmarks/10/inputs.csv | Where-Object name -like '*.CR3' | ForEach-Object { Join-Path 'samples/canon10' $_.name }
& build/cr3guided/syntax.exe @files
```

The standalone check also exercises the sensor streams of the four unsupported-preview files. This is **not** a successful archive for those files. The companion-file checks use private copies and two XMP naming conventions; they are not included in the size comparison.

### Additional checks

- 27 files, 54 tracks, 1,256 bands (1,008 wavelet details) replayed. Truncating each band by a byte and 810 header mutations were rejected. Another 2,500 synthetic rasters exercised flat runs, large coefficients, truncated input and output length limits.
- All four packet types passed isolated restore with two XMP sidecars, EXIF, creation/modification times and supported attributes. A damaged directory with a recomputed outer checksum was refused without output. An unknown CMP1 version fell back to generic storage. The Build 17 decoder refused the new packets; the new decoder restored Build 17 archives.
- VNNI High → portable decoder passed for EOS R RAW and C-RAW. The historical CR2 mode 7 test, the headless desktop self-test and English/Chinese CR3 queue checks passed. Separate NEF, ARW and RAF samples were cross-restored in both directions with Build 17; their compressed bodies were unchanged.

## 中文

**历史对照实验。** 已发布版本及四张 HDR 原片的新结果见 [Build 18](../18/BENCHMARK.md#中文)。 仍是原清单全部 27 张 CR3，合计 696,867,144 字节。两组实验都逐张交替配对三轮。EOS R5 Mark II、EOS R8 各两张因无合格机内 JPEG 被拒绝，没有缩小或另造预览，也没有替换样片。

- 23 张成功归档的原片合计 **571,508,452 字节**。Build 17 节省 0.85%，标准档节省 6.43%，高压缩档节省 **9.41%**。将 4 张不支持的原片按原大小保留，整批空间节省 **7.72%**。
- 两组实验共 276 次独立还原、552 次预览比对成功，另 48 次按预期拒绝。标准档归档 / 还原为 31.58 / 8.53 秒，高压缩档为 60.25 / 25.20 秒。在这台机器上，标准档更适合频繁还原的大批量任务。
- EOS R 系列单独统计：21/25 张成功，516,604,199 → 467,152,025 字节，高压缩档节省 **9.57%**。其中 RAW 节省 10.07%，C-RAW 节省 8.25%。EOS 90D 两张共节省 7.87%。
- RAW 保留两条轨道及暗边，重建相机原码流。C-RAW 直接处理相机已量化的小波系数，不做二次量化；跨平面预测比独立平面再省 4,305,924 字节。还原对象始终是相机写出的整个文件。
- 每次独立进程解包后逐字节比对，核对 SHA-256、创建时间、修改时间、支持的文件属性及机内 JPEG。digiKam 9.2 两档请求对照既有 RGB 摘要，较大一档核对全尺寸。表中时间为逐图三轮中位数之和；归档耗时含内置校验，峰值是单个 CLI 进程工作集，不含子进程合计。机器有其他负载，速度仅作本次参考。
- **未达到严格超过 20%**。按成功的 23 张计算还需减小 60,528,082 字节。下一步值得验证机内 JPEG 是否能辅助预测传感器残差，这不是已测收益。不要用 Build 17 还原新格式，不要仅凭预览可见就删除原片。
