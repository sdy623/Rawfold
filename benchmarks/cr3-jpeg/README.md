# CR3 · in-camera preview prediction

[中文](#中文) · [Format](../../FORMAT-LAB.md) · [Fixed input hashes](../10/inputs.csv) · [Previous CRX study](../cr3/README.md)

**Build 18 ships the phase guide in Maximum mode.** The paired measurements below are from the development engines, not a new timing of the installer. The same 27 CR3s include both RAW and C-RAW. The four HDR files are part of the total. Sizes include the camera preview, model choices, recovery payload and file-information trailer. No external dictionary or sidecar is required. No RAW was converted to C-RAW.

| High · bytes on disk | Previous CRX | JPEG cell guide | JPEG phase guide |
|---|---:|---:|---:|
| JPEG + RAW (13) | 369,477,701 | 367,741,773 | 367,741,773 |
| JPEG + C-RAW (10) | 148,257,142 | 145,228,707 | 143,948,557 |
| JPEG total (23) | 517,734,843 | 512,970,480 | 511,690,330 |
| HDR (4) | 125,358,692¹ | 114,992,044 | 114,992,044 |
| **All 27 · 696,867,144 input bytes** | **643,093,535** | **627,962,524** | **626,682,374** |
| **Total saved** | **7.71648%** | **9.88777%** | **10.07147%** |

¹ The previous codec rejected the HDR files. Its storage total counts those **originals**, not imaginary archives. The matched JPEG-only comparison is 9.40907% → 10.46671% of 571,508,452 bytes. For all 27, strictly more than 20% requires at most 557,493,715 bytes; the gap is **69,188,659 bytes**.

### What actually helped

- **Bayer:** decode the existing JPEG into a deterministic [integer luminance plane](idct.csv). Verify the active rectangle against Canon SensorInfo. Fit four spatial detail taps per phase and luminance group on the encoder only. Try both representations per band; charge 515 bytes for the filters and mask. Nine of thirteen JPEG RAWs used ID 24. Four retained ID 23. Net gain: **1,735,928 bytes**. The JPEG itself is not changed.
- **C-RAW:** use the registered luma pyramid to model the probability of the camera's quantized coefficient length and sign. Keep the original context on unprofitable bands. The first shared guide saved **3,028,435 bytes** over the previous cross-plane model; centring the filter on each of the four sensor phases saved **another 1,280,150 bytes** on the ten complete files.
- **Diagnostics only:** [wavelet.csv](wavelet.csv) separates polarity and magnitude. [phase-ablation.csv](phase-ablation.csv) compares 2×2 pooling, point sampling, a 3×3 binomial kernel and a transposed-phase control. Band −1 is the total; do not sum it again. The main-track entropy totals before band selection are 110,450,674 (old), 107,430,083 (cell), 106,443,886 (point), 106,149,638 (binomial) and 108,044,035 (transposed). [bayer-sample.csv](bayer-sample.csv) uses eight of 24 main-track bands, without model overhead. A second [four-band probe](online-sample.csv) found no net advantage to adapting ten filter weights online: 51,466,216 vs 51,464,465 bytes for the fitted high-pass filter. These are not paired archive results or held-out predictions.

The [separate auxiliary-track probe](auxiliary.csv) used all 24 bands on the smaller track of all 13 JPEG-bearing RAWs. It registered downsampled JPEG luma to same-phase gradients, then tried the high-pass predictor and a four-phase 17-node tone curve. The baseline payload of 19,087,870 bytes became 19,008,632 (only six files improved) or 21,405,901 (none improved). These figures include pose and model bytes but exclude the common four-byte framing length. All samples decoded exactly in memory. Neither experiment is in the archive codec.

### Where the four previews were

| Camera | File | Original B | Archive B | Preview | HEVC sample B |
|---|---|---:|---:|---|---:|
| EOS R5 Mark II | RPU7881 · RAW | 54,439,072 | 50,124,844 | 8192 × 5464 | 10,547,414 |
| EOS R5 Mark II | RPU7882 · C-RAW | 27,527,840 | 25,968,539 | 8192 × 5464 | 10,569,786 |
| EOS R8 | RPU6585 · RAW | 28,784,786 | 25,596,615 | 6000 × 4000 | 6,802,319 |
| EOS R8 | RPU6587 · C-RAW | 14,606,994 | 13,302,046 | 6000 × 4000 | 6,058,716 |

Full-resolution **CRAW type 4**, not a JPEG, PRVW or THMB. The 10-bit 4:2:2 BT.2020/PQ HEVC grids are 4 columns × 6 rows of 2048 × 960 tiles on the R5 II, 3 × 4 of 2048 × 1024 on the R8. Rawfold builds a HEIF grid around the original sample, including Canon's length words. Prefix overhead: 1,541 or 1,014 bytes per file respectively. The [track checksums and pixel controls](heic.csv) are independent of the encoder. FFmpeg decoded all 72 tiles identically before and after remuxing. digiKam decoded the complete archives at their full dimensions. A 1280 request can return a full HEIC frame; this is not a claim that the viewer downsampled it.

The [tile evidence](tiles.json) records 10-bit YUV frame digests. Its `heic` field identifies the remux test file with a synthetic suffix, **not** an archive digest. The paired runs below record the actual archive hashes. These files use IDs 23/9 without the JPEG predictor. Windows Studio uses WIC for display, not recovery. An 8-bit display buffer is not an HDR mastering monitor. Do not rewrite a preview in a photo editor; the recovery data would be at risk.

### Where the bytes remain

The final CLI re-encoded and verified all 27 inputs. Its [archive bodies](parts.csv) match the phase run byte for byte by SHA-256 (the file-time trailer is compared separately). The part lengths include framing and model data. Of 312 JPEG Bayer bands, 197 selected the new filter; of 560 JPEG C-RAW bands, 488 selected the new probability model. The two HDR pairs have no eligible JPEG reference.

| Component | Bytes |
|---|---:|
| Main CRX track | 486,158,092 |
| Gallery-visible preview prefix | 97,594,709 |
| Auxiliary CRX track | 29,699,418 |
| Compressed shell including padding and metadata | 13,215,706 |
| Packet header + directory | 10,912 |
| RARC file records | 3,537 |
| **Total** | **626,682,374** |

The main track accounts for **77.58%** of the final bytes. Even in the impossible case of a zero-byte auxiliary track and shell, the gap would still be 26,273,535 bytes. If the other parts stay fixed, the main track alone would need another **14.23%** reduction. This is a requirement, not a forecast. The next useful experiment is to condition the main-track residual distribution on local exposure and sensor noise while holding the actual preview and low bits fixed.

## Reproduce

| Evidence | Complete pairs | Camera / mode | Storage, time and memory |
|---|---|---|---|
| Shared guide | [162 attempts](cell/runs.csv) | [Breakdown](cell/summary.csv) | [Storage](cell/storage.csv) · [Environment](cell/environment.json) |
| Phase guide | [162 attempts](phase/runs.csv) | [Breakdown](phase/summary.csv) | [Storage](phase/storage.csv) · [Environment](phase/environment.json) |

The studies partly overlapped on a busy Windows host. Use the sizes for the comparison, **not** the elapsed times as an isolated speed ranking. Times sum each file's median of three runs. Throughput is original MB/s (decimal). The Windows peak working set is for the individual CLI process, not combined peak RAM across a process tree. The pack timer includes the child restore and comparison; the unpack timer measures the separate explicit restore.

| Phase study | Pack + proof · s / MB/s / peak MiB | Restore · s / MB/s / peak MiB |
|---|---:|---:|
| Previous CRX · matched 23 | 106.21 / 5.38 / 401.83 | 45.08 / 12.68 / 356.25 |
| JPEG-assisted · matched 23 | 169.11 / 3.38 / 466.23 | 51.94 / 11.00 / 359.27 |
| Final model · all 27 | 190.04 / 3.67 / 466.23 | 60.04 / 11.61 / 397.75 |

High trades time for size: both representations are tried before selection. Standard does not run the JPEG search. This experiment shows no speedup.

Build Windows x64 VNNI engines in separate checkouts on suitable hardware. Previous CRX: `3f5ea09`; shared cell: `d3b2a42`; phase: `70a9825`. Run the following once per candidate with different fresh output directories. The later `7f7bd91` guard update rejects conflicting suffixes and unsupported HDR grids; it does not change the coding models.

```powershell
python -B tools/cr3_jpeg_bench.py --samples $samples --baseline $previous --exe $candidate --heic-ref benchmarks/cr3-jpeg/heic.csv --out runs/Cr3Phase
python -B tools/cr3_test.py --samples $samples --baseline $build17 --exe $candidate --decoder $portable --mode archive --craw --prior $previous --prior-jpeg $cell --out runs/Cr3WaveGuard
python -B tools/cr3_test.py --samples $samples --baseline $build17 --exe $latest --decoder $latestPortable --mode archive --heic --gui --out runs/Cr3HdrGuard
python -B tools/cr3_parts.py --samples $samples --exe $latest --decoder $latestPortable --reference benchmarks/cr3-jpeg/phase/runs.csv --out runs/Cr3Parts
python -B tools/cr3_jpeg_audit.py
```

Use the [build guide](../../docs/BUILD.md) and [Canon input manifest](../10/inputs.csv). The live benchmark requires Windows, digiKam 9.2 and the verified RAWs; the last command checks saved tables only. The two runs alternate the order of each pair across three rounds. Each encode includes an independent restore proof. A fresh process unpacks into an empty directory for a second check against the original bytes, SHA-256, creation and modification times and supported attributes. Preview pixels are probed at 1280 and 16384 in round one for each new candidate. Later comparisons reuse identical body and prefix digests; the unchanged previous codec reuses previously measured preview controls. Use `--probe-all` for live decoding on every pass. Tests with both XMP naming conventions and intentionally corrupted records are separate from the size corpus: [RAW](guards/bayer2.json), [C-RAW](guards/wave2.json), [HDR RAW + Studio](guards/hdrGui.json), [HDR C-RAW](guards/hdr3.json).

## 中文

Build 18 的高压缩档采用相位对齐方案。下文为发布前的三轮配对实测，覆盖同一批 27 张，节省 **10.07147%**。前版拒绝的 4 张按原片全额计算；两版新算法均计入完整归档。按此前可归档的 23 张单独比较，节省率从 **9.40907% 提高到 10.46671%**。要严格超过 20%，整批还需再减 **69,188,659 字节**。

最终程序再次生成并验证了 27 份归档，主体摘要与相位对齐版逐张一致。[逐文件拆分](parts.csv)显示主轨占 486,158,092 字节，即 77.58%。若其余部分保持不变，主轨还要缩小约 14.23% 才能过线；这是目标差距，不是预计收益。

- 对 13 张带 JPEG 的 RAW，在四种 Bayer 采样位置分别拟合亮度细节，逐带择优。9 张启用，4 张保留原预测器。扣除权重与掩码后，共减少 1,735,928 字节。
- 对 10 张带 JPEG 的 C-RAW，利用亮度小波预测原机系数的幅值和符号概率。共用导引减少 3,028,435 字节，按采样相位对齐后再减 1,280,150 字节。不改变原机量化，也不把普通 RAW 转成 C-RAW。
- 辅助轨也做了实际编码和逐值反解。13 张 RAW 用对齐后的 JPEG 高通仅减少 79,238 字节，7 张反而增大；亮度曲线则全部变差。两项均未启用，也没有把这点收益算进整档。
- R5 Mark II、R8 的 4 张全尺寸预览是 10 位 HEVC 瓦片。直接封装为 HEIC，不重编码、不取缩略图、也不假装它们带有 JPEG。机内轨仅保存一次。Windows 缺少显示组件时仍能归档和还原。
- 统计以原清单、三轮配对、独立还原、二进制与 SHA-256 比对为准。第一轮实测每种新归档的两档 digiKam 预览；重复轮只在主体和前缀摘要均相同时复用预览证据。诊断实验的子带数字不是整档成绩，样本内调优也不能代表所有相机或拍摄条件。
- 两组测试在共享负载下部分重叠，时间取逐张三轮中位数再求和，不能视为空机速度排名。峰值为单个 CLI 进程的工作集，非整个进程树；归档计时含内置还原验证，解压计时为另一次独立还原。
- 最终模型整批归档及验证 190.04 秒，独立还原 60.04 秒。相同 23 张的归档时间由 106.21 秒增加到 169.11 秒。高压缩档为逐带择优多做一次试编码，实测没有加速；标准档不做 JPEG 辅助搜索。
